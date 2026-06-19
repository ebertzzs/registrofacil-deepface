"""
Servidor de VISUALIZAÇÃO (MJPEG) — câmera ao vivo com YOLOX+ByteTrack anotando
OBJETOS em movimento (caixa por objeto + classe e id de rastreio).

Irmão do visualizacao/stream.py (que faz rostos). Mesma arquitetura p/ vídeo
fluido sem GPU:
  - Thread CAPTURA: pega o frame mais recente do stream de PREVIEW no Redis
    (não abre conexão própria com a câmera).
  - Thread DETECÇÃO: roda o MotorDeteccao no frame atual o mais rápido que a
    CPU permitir e guarda as caixas em CACHE.
  - Gerador MJPEG: a ~15 fps desenha as ÚLTIMAS caixas sobre o frame atual.

Independente do ponto facial e do worker de detecção. Exponha a porta como
você fez com o stream de rostos (18090) — aqui usamos a 18091.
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

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [stream-det] %(levelname)s %(message)s")
log = logging.getLogger(__name__)

DISPLAY_FPS = 15
# Cores por classe (BGR), determinísticas, p/ legibilidade.
_rng = np.random.default_rng(42)
_CORES = _rng.integers(60, 255, size=(80, 3)).tolist()

app = Flask(__name__)

_frame_lock = threading.Lock()
_dets_lock = threading.Lock()
_frame_atual: np.ndarray | None = None
_dets_cache: list = []

log.info("Carregando motor de detecção...")
_motor = MotorDeteccao()
_rotulador = RotuladorObjetos()   # descreve objetos desconhecidos via IA (VLM)
_r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)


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


def _loop_deteccao():
    global _dets_cache
    while True:
        with _frame_lock:
            frame = None if _frame_atual is None else _frame_atual.copy()
        if frame is None:
            time.sleep(0.05)
            continue
        try:
            dets = _motor.detectar_img(frame)
            _rotulador.atualizar(dets, frame)  # enfileira desconhecidos p/ a IA
        except Exception as e:  # noqa: BLE001
            log.warning("Falha na detecção: %s", e)
            dets = []
        with _dets_lock:
            _dets_cache = dets
        time.sleep(0.01)  # cede CPU; a inferência já é o limitante


def _anotar(img, dets):
    for d in dets:
        x1, y1, x2, y2 = d.caixa
        cor = _CORES[d.classe_id % 80]
        cv2.rectangle(img, (x1, y1), (x2, y2), cor, 2)
        rotulo = f"{_rotulador.rotulo(d)} #{d.tracker_id} {d.confianca*100:.0f}%"
        cv2.rectangle(img, (x1, y1 - 22), (x1 + max(x2 - x1, 140), y1), cor, -1)
        cv2.putText(img, rotulo, (x1 + 4, y1 - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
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
        with _dets_lock:
            dets = list(_dets_cache)
        _anotar(frame, dets)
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
threading.Thread(target=_loop_deteccao, name="det", daemon=True).start()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=18091, threaded=True)
