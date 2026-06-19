"""
Worker de DETECÇÃO de objetos em movimento (YOLOX + ByteTrack).

Espelha o fila/worker.py do ponto facial, mas é INDEPENDENTE dele:
  - lê os MESMOS frames do Redis, porém com um CONSUMER GROUP próprio
    ("detectores"), então não rouba nem atrapalha os frames do reconhecimento;
  - roda o motor de detecção e segue cada objeto por um tracker_id;
  - loga quando um objeto NOVO entra em cena e, opcionalmente, publica um
    frame anotado num stream separado (DETECTION_PREVIEW_QUEUE) p/ visualização.

Não toca em DeepFace, na API de ponto nem em dados biométricos.
"""
import logging
import time

import cv2
import numpy as np
import redis

from config import settings
from deteccao.motor import MotorDeteccao
from deteccao.rotulador import RotuladorObjetos

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [deteccao] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

GRUPO = "detectores"
CONSUMIDOR = "detector-1"
# Cores por classe (BGR) só p/ deixar o preview legível; deterministicas.
_rng = np.random.default_rng(42)
_CORES = _rng.integers(60, 255, size=(80, 3)).tolist()


def _garantir_grupo(r: redis.Redis):
    try:
        r.xgroup_create(settings.DETECTION_SOURCE_QUEUE, GRUPO, id="0", mkstream=True)
        log.info("Consumer group '%s' criado em '%s'.",
                 GRUPO, settings.DETECTION_SOURCE_QUEUE)
    except redis.exceptions.ResponseError as e:
        if "BUSYGROUP" in str(e):
            log.info("Consumer group '%s' já existe.", GRUPO)
        else:
            raise


def _anotar(img, dets, rotulador) -> bytes:
    """Desenha caixas + rótulo (classe/IA #id) sobre o frame e re-encoda."""
    for d in dets:
        x1, y1, x2, y2 = d.caixa
        cor = _CORES[d.classe_id % 80]
        cv2.rectangle(img, (x1, y1), (x2, y2), cor, 2)
        rotulo = f"{rotulador.rotulo(d)} #{d.tracker_id} {d.confianca:.2f}"
        cv2.putText(img, rotulo, (x1, max(15, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, cor, 1, cv2.LINE_AA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return buf.tobytes() if ok else b""


def _processar(r, motor, rotulador, campos, vistos: dict):
    jpg = campos.get(b"jpg")
    if not jpg:
        return
    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return
    dets = motor.detectar_img(img)
    rotulador.atualizar(dets, img)  # enfileira desconhecidos p/ a IA descrever

    # Loga objetos NOVOS (tracker_id ainda não visto nesta sessão). A descrição
    # da IA, quando fica pronta, é logada pelo próprio rotulador ("IA descreveu...").
    for d in dets:
        if d.tracker_id not in vistos:
            vistos[d.tracker_id] = d.classe
            log.info("Novo objeto: %s #%d (conf=%.2f)",
                     d.classe, d.tracker_id, d.confianca)

    if settings.DETECTION_PUBLISH_PREVIEW:
        anotado = _anotar(img, dets, rotulador)
        if anotado:
            try:
                r.xadd(
                    settings.DETECTION_PREVIEW_QUEUE,
                    {"jpg": anotado, "n": str(len(dets)),
                     "origem": settings.CAMERA_ID},
                    maxlen=settings.DETECTION_PREVIEW_MAXLEN, approximate=True,
                )
            except redis.exceptions.RedisError as e:
                log.error("Erro publicando preview anotado: %s", e)
    return len(dets)


def main():
    log.info("Inicializando worker de detecção (modelo=%s)...",
             settings.YOLOX_MODEL_PATH)
    motor = MotorDeteccao()
    rotulador = RotuladorObjetos()  # descreve objetos desconhecidos via IA (VLM)

    r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)
    _garantir_grupo(r)

    vistos: dict[int, str] = {}
    frames = 0
    ultimo_log = time.time()
    log.info("Worker de detecção pronto. Aguardando frames...")

    while True:
        try:
            resp = r.xreadgroup(
                GRUPO, CONSUMIDOR,
                {settings.DETECTION_SOURCE_QUEUE: ">"},
                count=1, block=5000,
            )
        except redis.exceptions.RedisError as e:
            log.error("Erro lendo do Redis: %s. Retentando em 2s.", e)
            time.sleep(2)
            continue

        if not resp:
            continue

        for _stream, mensagens in resp:
            for msg_id, campos in mensagens:
                try:
                    _processar(r, motor, rotulador, campos, vistos)
                    frames += 1
                except Exception as e:  # noqa: BLE001
                    log.exception("Erro ao processar frame %s: %s", msg_id, e)
                finally:
                    r.xack(settings.DETECTION_SOURCE_QUEUE, GRUPO, msg_id)

        if time.time() - ultimo_log >= 30:
            log.info("Frames processados=%d, objetos distintos vistos=%d.",
                     frames, len(vistos))
            ultimo_log = time.time()


if __name__ == "__main__":
    main()
