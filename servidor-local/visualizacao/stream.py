"""
Servidor de VISUALIZAÇÃO (MJPEG) — câmera ao vivo com DeepFace anotando rostos.

Arquitetura (vídeo fluido sem GPU):
  - Thread CAPTURA: lê a câmera direto (alta taxa) e mantém o frame mais recente.
    Desacoplado da amostragem do Redis (que é baixa, ~1,3 fps, p/ o ponto).
  - Thread RECONHECIMENTO: pega o frame atual, REDUZ para ~640px (detecção
    muito mais rápida), roda o DeepFace e guarda as caixas em CACHE (já
    remapeadas para a resolução cheia). Roda o quão rápido a CPU permitir.
  - Gerador MJPEG: a ~15 fps, desenha as ÚLTIMAS caixas conhecidas sobre o
    frame atual e transmite. Vídeo suave; as caixas atualizam ~1-2x/s.

LGPD: imagem efêmera, nunca gravada. Endpoint sem auth (cabe num <img>),
exposto apenas no tailnet. Em produção, proteger com proxy autenticado.
"""
import logging
import threading
import time

import cv2
import numpy as np
import redis
from flask import Flask, Response

from config import settings
from reconhecimento.motor import MotorReconhecimento

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [stream] %(levelname)s %(message)s")
log = logging.getLogger(__name__)

DISPLAY_FPS = 15          # ritmo de exibição do MJPEG
DETECT_WIDTH = 640        # largura usada na detecção (downscale acelera muito)
VERDE = (0, 200, 0)
VERMELHO = (0, 0, 220)

# Traduções para exibição amigável dos atributos do DeepFace.analyze.
GENERO = {"Man": "Homem", "Woman": "Mulher"}
EMOCAO = {"angry": "raiva", "disgust": "nojo", "fear": "medo", "happy": "feliz",
          "sad": "triste", "surprise": "surpresa", "neutral": "neutro"}
RACA = {"asian": "asiatico", "white": "branco", "black": "negro",
        "latino hispanic": "latino", "middle eastern": "oriente medio",
        "indian": "indiano"}

app = Flask(__name__)

# Estado compartilhado entre as threads.
_frame_lock = threading.Lock()
_faces_lock = threading.Lock()
_frame_atual: np.ndarray | None = None   # último frame cru (resolução cheia)
_faces_cache: list[dict] = []            # caixas (em coords da resolução cheia)

log.info("Carregando motor de reconhecimento...")
_motor = MotorReconhecimento()
_motor.atualizar_encodings(forcar=True)

_r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)


# --------------------------------------------------------------------------- #
# Thread 1: lê o frame mais recente do stream de PREVIEW no Redis.
# NÃO abre conexão própria com a câmera — só a captura lê a câmera (1 conexão),
# evitando sobrecarregar o IP Webcam.
# --------------------------------------------------------------------------- #
def _loop_captura():
    global _frame_atual
    intervalo = 1.0 / 20  # checa o Redis ~20x/s (mais que o preview produz)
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


def _aplicar_atributos(img, faces):
    """
    Roda DeepFace.analyze (idade/gênero/raça/emoção) e anexa os atributos ao
    rosto de reconhecimento mais próximo (mesma imagem 'pequeno'). Se a análise
    achar um rosto que o reconhecimento não pegou, cria uma entrada só com os
    atributos.
    """
    res = _motor._DeepFace.analyze(
        img_path=img, actions=("age", "gender", "race", "emotion"),
        detector_backend=_motor.detector, enforce_detection=False, silent=True,
    )
    if isinstance(res, dict):
        res = [res]

    for r in res:
        if not r.get("face_confidence"):
            continue  # frame inteiro sem rosto real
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


# --------------------------------------------------------------------------- #
# Thread 2: reconhecimento em segundo plano (DeepFace no frame reduzido)
# --------------------------------------------------------------------------- #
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
        if escala < 1.0:
            pequeno = cv2.resize(frame, (int(w * escala), int(h * escala)))
        else:
            pequeno = frame

        try:
            faces = _motor.analisar_frame(pequeno)
        except Exception as e:  # noqa: BLE001
            log.warning("Falha na análise: %s", e)
            faces = []

        # Atributos (idade/gênero/raça/emoção) — opcional e pesado.
        if settings.STREAM_ANALISE_ATRIBUTOS:
            try:
                _aplicar_atributos(pequeno, faces)
            except Exception as e:  # noqa: BLE001
                log.warning("Falha nos atributos: %s", e)

        # Remapeia as caixas para a resolução cheia.
        inv = 1.0 / escala
        for f in faces:
            a = f["area"]
            f["area"] = {k: int(a.get(k, 0) * inv) for k in ("x", "y", "w", "h")}

        with _faces_lock:
            _faces_cache = faces
        time.sleep(0.01)  # cede CPU; a própria análise já é o limitante


# --------------------------------------------------------------------------- #
# Desenho + gerador MJPEG
# --------------------------------------------------------------------------- #
def _anotar(img, faces):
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

        # Atributos abaixo da caixa (texto branco com contorno preto p/ legibilidade).
        attrs = f.get("attrs")
        if attrs:
            linhas = [
                f"{attrs['genero']}, {attrs['idade']} anos",
                f"emocao: {attrs['emocao']}",
                f"etnia: {attrs['raca']}",
            ]
            yy = y + h + 18
            for ln in linhas:
                cv2.putText(img, ln, (x, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                            (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(img, ln, (x, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                            (255, 255, 255), 1, cv2.LINE_AA)
                yy += 18
    return img


def _gerar():
    intervalo = 1.0 / DISPLAY_FPS
    while True:
        t0 = time.time()
        with _frame_lock:
            frame = None if _frame_atual is None else _frame_atual.copy()
        if frame is None:
            time.sleep(0.1)
            continue
        with _faces_lock:
            faces = list(_faces_cache)
        _anotar(frame, faces)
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


# Inicia as threads de fundo ao carregar o módulo.
threading.Thread(target=_loop_captura, name="cam", daemon=True).start()
threading.Thread(target=_loop_reconhecimento, name="reco", daemon=True).start()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=18090, threaded=True)
