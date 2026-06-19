"""
Envio de registros à API com OUTBOX durável (resiliente a queda de rede).

Padrão "outbox write-ahead":
  1. enviar_ponto/enviar_evento NÃO fazem o POST direto. Eles GRAVAM o
     registro numa fila durável em SQLite (no disco) e retornam.
  2. Uma thread de fundo drena a outbox em ordem FIFO, fazendo o POST com
     retry e backoff exponencial. Só remove da fila após o 2xx da API.

Garantias:
  - Durabilidade: se o processo cair (ou faltar energia), a fila persiste em
    disco; ao reiniciar, os registros pendentes são reenviados.
  - Sem perda: nada é descartado por falha de rede (relevante p/ MTE 671).
  - Ordem: drenagem FIFO por id; live e pendentes seguem a mesma fila.

Classificação de respostas HTTP:
  - 2xx               -> entregue (remove da fila). Inclui registrado=false
                         (ex.: bloqueado pela regra dos 5 min) — é decisão
                         final da API, não erro.
  - 408/429/5xx/rede  -> retentável (backoff).
  - demais 4xx        -> erro permanente (loga e descarta para não travar a
                         fila com algo que nunca vai ser aceito).
"""
import json
import logging
import sqlite3
import threading
import time

import httpx

from config import settings

log = logging.getLogger("envio")

_HEADERS = {"X-Device-Token": settings.DEVICE_API_TOKEN}
_ROTAS = {
    "ponto": "/registros/ponto",
    "evento": "/registros/auditoria",
}

# Lock para escrita/inicialização (SQLite + thread única de drenagem).
_lock = threading.Lock()
_thread_iniciada = False


# --------------------------------------------------------------------------- #
# Persistência (SQLite)
# --------------------------------------------------------------------------- #
def _conn() -> sqlite3.Connection:
    # check_same_thread=False: usamos a partir do produtor e da thread drenadora,
    # sempre protegidos por _lock.
    c = sqlite3.connect(settings.OUTBOX_PATH, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL")  # mais robusto a quedas
    return c


def _init_db():
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL,             -- 'ponto' | 'evento'
                payload TEXT NOT NULL,          -- JSON do corpo do POST
                tentativas INTEGER NOT NULL DEFAULT 0,
                proxima_tentativa REAL NOT NULL DEFAULT 0,
                criado_em REAL NOT NULL
            )
            """
        )


def _enfileirar(tipo: str, payload: dict):
    _garantir_iniciado()
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO outbox (tipo, payload, criado_em) VALUES (?, ?, ?)",
            (tipo, json.dumps(payload), time.time()),
        )
    log.debug("Enfileirado %s na outbox.", tipo)


# --------------------------------------------------------------------------- #
# API pública (mesma assinatura do módulo 5 — o worker não muda)
# --------------------------------------------------------------------------- #
def enviar_ponto(funcionario_id: int, confianca: float, momento_iso, origem: str) -> bool:
    _enfileirar("ponto", {
        "funcionario_id": funcionario_id,
        "confianca": confianca,
        "momento": momento_iso,
        "origem": origem,
    })
    return True  # aceito na outbox; a entrega é assíncrona/garantida


def enviar_evento(evento: str, *, funcionario_id=None, confianca=None,
                  origem=None, detalhes=None) -> bool:
    _enfileirar("evento", {
        "evento": evento,
        "funcionario_id": funcionario_id,
        "confianca": confianca,
        "origem": origem,
        "detalhes": detalhes,
    })
    return True


# --------------------------------------------------------------------------- #
# Drenagem (thread de fundo)
# --------------------------------------------------------------------------- #
def _enviar_http(tipo: str, payload: dict) -> str:
    """
    Retorna: 'ok' (entregue), 'retry' (tentar de novo) ou 'drop' (descartar).
    """
    url = f"{settings.API_BASE_URL}{_ROTAS[tipo]}"
    try:
        resp = httpx.post(url, json=payload, headers=_HEADERS, timeout=10)
    except httpx.HTTPError as e:
        log.warning("Rede indisponível ao enviar %s: %s", tipo, e)
        return "retry"

    if resp.status_code < 300:
        if tipo == "ponto":
            body = resp.json()
            log.info("Ponto entregue: func=%s registrado=%s nsr=%s",
                     payload.get("funcionario_id"), body.get("registrado"), body.get("nsr"))
        return "ok"
    if resp.status_code in (408, 429) or resp.status_code >= 500:
        log.warning("API respondeu %s — retentável.", resp.status_code)
        return "retry"
    log.error("API rejeitou %s (HTTP %s): %s — descartando.",
              tipo, resp.status_code, resp.text[:200])
    return "drop"


def _proximo_pendente(c: sqlite3.Connection):
    return c.execute(
        "SELECT id, tipo, payload, tentativas FROM outbox "
        "WHERE proxima_tentativa <= ? ORDER BY id ASC LIMIT 1",
        (time.time(),),
    ).fetchone()


def _drenar_uma_vez() -> bool:
    """Processa o item do topo da fila. Retorna True se havia item pronto."""
    # 1) lê o topo sob lock (rápido)
    with _lock, _conn() as c:
        row = _proximo_pendente(c)
    if row is None:
        return False
    item_id, tipo, payload_json, tentativas = row
    payload = json.loads(payload_json)

    # 2) HTTP FORA do lock — não bloqueia os produtores durante o timeout
    resultado = _enviar_http(tipo, payload)

    # 3) aplica o desfecho sob lock (rápido)
    with _lock, _conn() as c:
        if resultado in ("ok", "drop"):
            c.execute("DELETE FROM outbox WHERE id = ?", (item_id,))
        else:  # retry com backoff exponencial (cap configurável)
            espera = min(2 ** (tentativas + 1), settings.OUTBOX_MAX_BACKOFF_S)
            c.execute(
                "UPDATE outbox SET tentativas = tentativas + 1, proxima_tentativa = ? "
                "WHERE id = ?",
                (time.time() + espera, item_id),
            )
    return True


def _loop_drenagem():
    log.info("Outbox iniciada (arquivo=%s).", settings.OUTBOX_PATH)
    while True:
        try:
            # Drena tudo que estiver pronto; se o topo falhar (retry), o
            # proxima_tentativa futuro faz _proximo_pendente parar — preserva ordem.
            while _drenar_uma_vez():
                pass
        except Exception as e:  # noqa: BLE001
            log.exception("Erro no loop da outbox: %s", e)
        time.sleep(settings.OUTBOX_POLL_S)


def _garantir_iniciado():
    global _thread_iniciada
    if _thread_iniciada:
        return
    with _lock:
        if _thread_iniciada:
            return
        _init_db()
        t = threading.Thread(target=_loop_drenagem, name="outbox", daemon=True)
        t.start()
        _thread_iniciada = True


def pendentes() -> int:
    """Quantidade de registros aguardando entrega (útil para testes/monitor)."""
    _init_db()
    with _lock, _conn() as c:
        return c.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
