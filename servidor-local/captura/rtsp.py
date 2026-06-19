"""
Captura contínua de frames da câmera (RTSP) ou webcam e os empilha no Redis.

Roda 24/7 no servidor local. Princípios:
  - NÃO faz reconhecimento (isso é do worker) — só captura e enfileira, para
    o stream nunca travar por causa do processamento pesado.
  - Reconecta sozinho se a câmera/rede cair (loop com backoff).
  - Amostra 1 frame a cada FRAME_SAMPLE_RATE (reduz carga; ninguém precisa de
    30 fps para bater ponto).
  - Usa um Redis STREAM com MAXLEN aproximado: se o worker atrasar, os frames
    ANTIGOS são descartados em vez de estourar a memória (backpressure).

Fonte: CAMERA_SOURCE no .env. "0" => webcam (dev); rtsp://... => câmera IP.
"""
import logging
import signal
import sys
import time
from datetime import datetime, timezone

import cv2
import redis

from config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [captura] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

# Largura para downscale antes de encodar (preview e worker usam o mesmo JPEG).
PREVIEW_WIDTH = 1280

# Flag de parada acionada por SIGINT/SIGTERM (shutdown gracioso).
_parar = False


def _reduzir(frame):
    if frame.shape[1] > PREVIEW_WIDTH:
        escala = PREVIEW_WIDTH / frame.shape[1]
        return cv2.resize(frame, (PREVIEW_WIDTH, int(frame.shape[0] * escala)))
    return frame


def _handler_sinal(signum, _frame):
    global _parar
    log.info("Sinal %s recebido — encerrando captura...", signum)
    _parar = True


def _abrir_camera():
    """Abre a câmera com tentativas e backoff. Retorna VideoCapture ou None."""
    fonte = settings.camera_source
    backoff = 1
    while not _parar:
        log.info("Abrindo fonte de vídeo: %r", fonte)
        cap = cv2.VideoCapture(fonte)
        # Buffer pequeno: queremos o frame mais recente, não os acumulados.
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:  # noqa: BLE001  (nem todo backend suporta)
            pass
        if cap.isOpened():
            log.info("Câmera conectada.")
            return cap
        cap.release()
        log.warning("Falha ao abrir a câmera. Nova tentativa em %ss.", backoff)
        _dormir(backoff)
        backoff = min(backoff * 2, 30)  # backoff exponencial até 30s
    return None


def _dormir(segundos: float):
    """Sleep que respeita o pedido de parada."""
    fim = time.time() + segundos
    while time.time() < fim and not _parar:
        time.sleep(0.1)


def _conectar_redis() -> redis.Redis:
    return redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)


def _publicar_frame(r: redis.Redis, jpeg: bytes, fila: str, maxlen: int):
    """Adiciona o frame a um stream com MAXLEN aproximado (backpressure)."""
    r.xadd(
        fila,
        {
            "jpg": jpeg,
            "ts": datetime.now(timezone.utc).isoformat(),
            "origem": settings.CAMERA_ID,
        },
        maxlen=maxlen,
        approximate=True,
    )


def main():
    signal.signal(signal.SIGINT, _handler_sinal)
    signal.signal(signal.SIGTERM, _handler_sinal)

    r = _conectar_redis()
    try:
        r.ping()
        log.info("Conectado ao Redis em %s:%s (stream=%s).",
                 settings.REDIS_HOST, settings.REDIS_PORT, settings.REDIS_QUEUE)
    except redis.exceptions.RedisError as e:
        log.error("Não foi possível conectar ao Redis: %s", e)
        sys.exit(1)

    intervalo = 1.0 / max(settings.CAPTURE_FPS, 1)  # pacing do loop
    contador = 0
    enfileirados = 0

    cap = _abrir_camera()
    if cap is None:
        return

    ultimo_log = time.time()
    while not _parar:
        inicio = time.time()
        ok, frame = cap.read()

        if not ok or frame is None:
            log.warning("Leitura falhou — reconectando à câmera.")
            cap.release()
            cap = _abrir_camera()
            if cap is None:
                break
            continue

        contador += 1
        # Downscale + encode UMA vez; reaproveita p/ preview e worker.
        ok_enc, buf = cv2.imencode(
            ".jpg", _reduzir(frame), [cv2.IMWRITE_JPEG_QUALITY, 80]
        )
        if ok_enc:
            jpg = buf.tobytes()
            try:
                # preview: TODO frame (vídeo fluido na aba Câmera)
                _publicar_frame(r, jpg, settings.PREVIEW_QUEUE, settings.PREVIEW_MAXLEN)
                # worker: 1 a cada N (amostrado, p/ reconhecer)
                if contador % settings.FRAME_SAMPLE_RATE == 0:
                    _publicar_frame(r, jpg, settings.REDIS_QUEUE, settings.STREAM_MAXLEN)
                    enfileirados += 1
            except redis.exceptions.RedisError as e:
                log.error("Erro ao publicar no Redis: %s", e)

        # Log de saúde a cada 30s.
        if time.time() - ultimo_log >= 30:
            log.info("Lidos=%d enfileirados=%d (stream len~%s)",
                     contador, enfileirados, r.xlen(settings.REDIS_QUEUE))
            ultimo_log = time.time()

        # Pacing para respeitar CAPTURE_FPS.
        gasto = time.time() - inicio
        if gasto < intervalo:
            time.sleep(intervalo - gasto)

    cap.release()
    log.info("Captura encerrada. Total lidos=%d, enfileirados=%d.",
             contador, enfileirados)


if __name__ == "__main__":
    main()
