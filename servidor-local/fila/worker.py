"""
Worker da fila de reconhecimento.

Consome o Redis STREAM de frames usando um CONSUMER GROUP (permite escalar
para vários workers e reprocessar mensagens não confirmadas), reconhece com o
motor e decide:
  - identificado          -> envia ponto à API (POST /registros/ponto)
  - desconhecido (c/ face) -> evento de auditoria (baixa confiança / não id.)
  - sem_face              -> ignora (ack)

Otimização: cooldown LOCAL por funcionário evita disparar dezenas de POSTs
enquanto a pessoa fica parada na frente da câmera. A regra dos 5 min continua
sendo a fonte de verdade NA API; o cooldown só reduz o tráfego.

LGPD: o frame (jpg) só existe em memória durante o processamento; nunca é gravado.
"""
import logging
import time

import redis

from config import settings
from enviar_registro import enviar_evento, enviar_ponto
from reconhecimento.motor import MotorReconhecimento

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [worker] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

GRUPO = "reconhecedores"
CONSUMIDOR = "worker-1"
COOLDOWN_LOCAL_S = 30  # não reenvia o mesmo funcionário antes disso


def _garantir_grupo(r: redis.Redis):
    try:
        r.xgroup_create(settings.REDIS_QUEUE, GRUPO, id="0", mkstream=True)
        log.info("Consumer group '%s' criado.", GRUPO)
    except redis.exceptions.ResponseError as e:
        if "BUSYGROUP" in str(e):
            log.info("Consumer group '%s' já existe.", GRUPO)
        else:
            raise


def _processar(r: redis.Redis, motor: MotorReconhecimento, msg_id, campos, cooldown):
    jpg = campos.get(b"jpg")
    ts = (campos.get(b"ts") or b"").decode() or None
    origem = (campos.get(b"origem") or b"").decode() or settings.CAMERA_ID

    if not jpg:
        return

    res = motor.reconhecer(jpg)

    if res.status == "sem_face":
        return

    if res.status == "identificado":
        agora = time.time()
        ultimo = cooldown.get(res.funcionario_id, 0)
        if agora - ultimo < COOLDOWN_LOCAL_S:
            return  # já enviado recentemente; deixa a API cuidar do resto
        if enviar_ponto(res.funcionario_id, res.confianca, ts, origem):
            cooldown[res.funcionario_id] = agora
        return

    # desconhecido: havia rosto, mas sem match suficiente
    if res.confianca is not None:
        enviar_evento(
            "reconhecimento_baixa_confianca",
            confianca=res.confianca, origem=origem,
            detalhes={"melhor_similaridade": round(res.confianca, 4)},
        )
    else:
        enviar_evento("nao_identificado", origem=origem)


def main():
    log.info("Inicializando worker (modelo=%s, limiar=%.2f)...",
             settings.DEEPFACE_MODEL, settings.RECOGNITION_MIN_CONFIDENCE)
    motor = MotorReconhecimento()
    motor.atualizar_encodings(forcar=True)

    r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)
    _garantir_grupo(r)

    cooldown: dict[int, float] = {}
    log.info("Worker pronto. Aguardando frames...")

    while True:
        try:
            resp = r.xreadgroup(
                GRUPO, CONSUMIDOR,
                {settings.REDIS_QUEUE: ">"},
                count=1, block=5000,  # bloqueia até 5s esperando frame
            )
        except redis.exceptions.RedisError as e:
            log.error("Erro lendo do Redis: %s. Retentando em 2s.", e)
            time.sleep(2)
            continue

        if not resp:
            continue  # timeout sem frames; volta a esperar

        for _stream, mensagens in resp:
            for msg_id, campos in mensagens:
                try:
                    _processar(r, motor, msg_id, campos, cooldown)
                except Exception as e:  # noqa: BLE001
                    log.exception("Erro ao processar frame %s: %s", msg_id, e)
                finally:
                    # ACK sempre: frame é descartável; não queremos reprocessar
                    # eternamente um frame problemático.
                    r.xack(settings.REDIS_QUEUE, GRUPO, msg_id)


if __name__ == "__main__":
    main()
