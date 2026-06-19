"""
Servidor de VISUALIZAÇÃO (MJPEG) COMBINADO — rostos + objetos no MESMO frame.

Junta o stream.py (DeepFace anotando rostos) com o stream_deteccao.py
(YOLOX + ByteTrack anotando objetos). Mesma arquitetura de vídeo fluido:
  - Thread CAPTURA: frame mais recente do PREVIEW no Redis (1 só leitura).
  - Thread ROSTOS: DeepFace no frame reduzido -> caixas de rosto (cache).
  - Thread OBJETOS: YOLOX no frame -> caixas de objeto rastreado (cache).
  - Gerador MJPEG: a ~15 fps desenha AS DUAS camadas sobre o frame atual.

Cada motor roda no seu próprio ritmo; o gerador só sobrepõe o último resultado
conhecido de cada um. Mais pesado que os streams isolados (DeepFace + YOLOX
juntos na CPU). Porta 18092. Independente do ponto facial e dos workers.
"""
import logging
import threading
import time

import cv2
import numpy as np
import redis
from flask import Flask, Response

from config import settings
from deteccao.motor import MotorDeteccao
from deteccao.rotulador import RotuladorObjetos
from reconhecimento.motor import MotorReconhecimento

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [stream-2em1] %(levelname)s %(message)s")
log = logging.getLogger(__name__)

DISPLAY_FPS = 15
DETECT_WIDTH = 640        # downscale p/ a detecção de ROSTOS (acelera)
VERDE = (0, 200, 0)
VERMELHO = (0, 0, 220)

GENERO = {"Man": "Homem", "Woman": "Mulher"}
EMOCAO = {"angry": "raiva", "disgust": "nojo", "fear": "medo", "happy": "feliz",
          "sad": "triste", "surprise": "surpresa", "neutral": "neutro"}
RACA = {"asian": "asiatico", "white": "branco", "black": "negro",
        "latino hispanic": "latino", "middle eastern": "oriente medio",
        "indian": "indiano"}

# Cores por classe de objeto (BGR), determinísticas.
_rng = np.random.default_rng(42)
_CORES = _rng.integers(60, 255, size=(80, 3)).tolist()

app = Flask(__name__)

_frame_lock = threading.Lock()
_faces_lock = threading.Lock()
_dets_lock = threading.Lock()
_frame_atual: np.ndarray | None = None
_faces_cache: list[dict] = []
_dets_cache: list = []

log.info("Carregando motores (DeepFace + YOLOX)...")
_motor_face = MotorReconhecimento()
_motor_face.atualizar_encodings(forcar=True)
_motor_obj = MotorDeteccao()
_rotulador = RotuladorObjetos()   # descreve objetos desconhecidos via IA (VLM)
_r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)


# --------------------------------------------------------------------------- #
# Thread 1: frame mais recente do PREVIEW no Redis.
# --------------------------------------------------------------------------- #
def _loop_captura():
    global _frame_atual
    intervalo = 1.0 / 20
    while True:
        try:
            msgs = _r.xrevrange(settings.PREVIEW_QUEUE, count=1)
        except redis.exceptions.RedisError as e:
            log.warning("Redis indisponível: %s", e)
            time.sleep(1)
            continue
        if msgs:
            jpg = msgs[0][1].get(b"jpg")
            if jpg:
                frame = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                if frame is not None:
                    with _frame_lock:
                        _frame_atual = frame
        time.sleep(intervalo)


# --------------------------------------------------------------------------- #
# Thread 2: reconhecimento de ROSTOS (DeepFace no frame reduzido).
# --------------------------------------------------------------------------- #
def _aplicar_atributos(img, faces):
    res = _motor_face._DeepFace.analyze(
        img_path=img, actions=("age", "gender", "race", "emotion"),
        detector_backend=_motor_face.detector, enforce_detection=False, silent=True,
    )
    if isinstance(res, dict):
        res = [res]
    for r in res:
        if not r.get("face_confidence"):
            continue
        reg = r.get("region", {}) or {}
        cx = reg.get("x", 0) + reg.get("w", 0) / 2
        cy = reg.get("y", 0) + reg.get("h", 0) / 2
        alvo, melhor = None, float("inf")
        for f in faces:
            a = f["area"]
            fx = a.get("x", 0) + a.get("w", 0) / 2
            fy = a.get("y", 0) + a.get("h", 0) / 2
            d = (fx - cx) ** 2 + (fy - cy) ** 2
            if d < melhor:
                melhor, alvo = d, f
        attrs = {
            "idade": int(r.get("age", 0)),
            "genero": GENERO.get(r.get("dominant_gender"), r.get("dominant_gender")),
            "emocao": EMOCAO.get(r.get("dominant_emotion"), r.get("dominant_emotion")),
            "raca": RACA.get(r.get("dominant_race"), r.get("dominant_race")),
        }
        if alvo is not None:
            alvo["attrs"] = attrs
        else:
            faces.append({
                "area": {k: reg.get(k, 0) for k in ("x", "y", "w", "h")},
                "status": "desconhecido", "funcionario_id": None,
                "nome": None, "confianca": None, "attrs": attrs,
            })


def _loop_reconhecimento():
    global _faces_cache
    while True:
        with _frame_lock:
            frame = None if _frame_atual is None else _frame_atual.copy()
        if frame is None:
            time.sleep(0.05)
            continue
        h, w = frame.shape[:2]
        escala = DETECT_WIDTH / w if w > DETECT_WIDTH else 1.0
        pequeno = cv2.resize(frame, (int(w * escala), int(h * escala))) if escala < 1.0 else frame
        try:
            faces = _motor_face.analisar_frame(pequeno)
        except Exception as e:  # noqa: BLE001
            log.warning("Falha na análise de rostos: %s", e)
            faces = []
        if settings.STREAM_ANALISE_ATRIBUTOS:
            try:
                _aplicar_atributos(pequeno, faces)
            except Exception as e:  # noqa: BLE001
                log.warning("Falha nos atributos: %s", e)
        inv = 1.0 / escala
        for f in faces:
            a = f["area"]
            f["area"] = {k: int(a.get(k, 0) * inv) for k in ("x", "y", "w", "h")}
        with _faces_lock:
            _faces_cache = faces
        time.sleep(0.01)


# --------------------------------------------------------------------------- #
# Thread 3: detecção de OBJETOS (YOLOX + ByteTrack).
# --------------------------------------------------------------------------- #
def _loop_deteccao():
    global _dets_cache
    while True:
        with _frame_lock:
            frame = None if _frame_atual is None else _frame_atual.copy()
        if frame is None:
            time.sleep(0.05)
            continue
        try:
            dets = _motor_obj.detectar_img(frame)
            _rotulador.atualizar(dets, frame)  # enfileira desconhecidos p/ a IA
        except Exception as e:  # noqa: BLE001
            log.warning("Falha na detecção de objetos: %s", e)
            dets = []
        with _dets_lock:
            _dets_cache = dets
        time.sleep(0.01)


# --------------------------------------------------------------------------- #
# Desenho das DUAS camadas + gerador MJPEG
# --------------------------------------------------------------------------- #
def _anotar_objs(img, dets):
    for d in dets:
        x1, y1, x2, y2 = d.caixa
        cor = _CORES[d.classe_id % 80]
        cv2.rectangle(img, (x1, y1), (x2, y2), cor, 2)
        rotulo = f"{_rotulador.rotulo(d)} #{d.tracker_id} {d.confianca*100:.0f}%"
        cv2.rectangle(img, (x1, y1 - 22), (x1 + max(x2 - x1, 140), y1), cor, -1)
        cv2.putText(img, rotulo, (x1 + 4, y1 - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)


def _anotar_faces(img, faces):
    for f in faces:
        a = f["area"]
        x, y, w, h = a["x"], a["y"], a["w"], a["h"]
        ident = f["status"] == "identificado"
        cor = VERDE if ident else VERMELHO
        if ident:
            label = f"{f['nome'] or ('func ' + str(f['funcionario_id']))} {f['confianca']*100:.0f}%"
        else:
            c = f["confianca"]
            label = "desconhecido" + (f" ({c*100:.0f}%)" if c is not None else "")
        cv2.rectangle(img, (x, y), (x + w, y + h), cor, 2)
        cv2.rectangle(img, (x, y - 22), (x + max(w, 120), y), cor, -1)
        cv2.putText(img, label, (x + 4, y - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        attrs = f.get("attrs")
        if attrs:
            linhas = [f"{attrs['genero']}, {attrs['idade']} anos",
                      f"emocao: {attrs['emocao']}", f"etnia: {attrs['raca']}"]
            yy = y + h + 18
            for ln in linhas:
                cv2.putText(img, ln, (x, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                            (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(img, ln, (x, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                            (255, 255, 255), 1, cv2.LINE_AA)
                yy += 18


def _gerar():
    intervalo = 1.0 / DISPLAY_FPS
    while True:
        t0 = time.time()
        with _frame_lock:
            frame = None if _frame_atual is None else _frame_atual.copy()
        if frame is None:
            time.sleep(0.1)
            continue
        with _dets_lock:
            dets = list(_dets_cache)
        with _faces_lock:
            faces = list(_faces_cache)
        # Objetos primeiro (camada de fundo), rostos por cima (foco do sistema).
        _anotar_objs(frame, dets)
        _anotar_faces(frame, faces)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                   + buf.tobytes() + b"\r\n")
        dt = time.time() - t0
        if dt < intervalo:
            time.sleep(intervalo - dt)


@app.route("/stream")
def stream():
    return Response(_gerar(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/")
def index():
    return ('<html><body style="margin:0;background:#000">'
            '<img src="/stream" style="width:100%"></body></html>')


@app.route("/health")
def health():
    return {"status": "ok"}


threading.Thread(target=_loop_captura, name="cam", daemon=True).start()
threading.Thread(target=_loop_reconhecimento, name="reco", daemon=True).start()
threading.Thread(target=_loop_deteccao, name="det", daemon=True).start()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=18092, threaded=True)
