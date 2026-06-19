"""
Rotulador de objetos: decide o RÓTULO de exibição de cada objeto rastreado.

Regra (modo "só baixa confiança/desconhecido"):
  - YOLOX confiante E classe na allowlist  -> usa o rótulo do YOLOX (rápido);
  - caso contrário (confiança baixa ou classe fora do "db") -> pede à IA (VLM)
    "o que é isto?" sobre o recorte da caixa.

Eficiência: cada objeto tem um tracker_id estável (ByteTrack), então a IA é
chamada UMA vez por objeto. A descrição roda numa THREAD DE FUNDO (a VLM é
lenta na CPU); enquanto não fica pronta, a caixa mostra "analisando…". O
resultado fica em cache {tracker_id: rótulo}.
"""
import logging
import threading
from queue import Empty, Queue

from config import settings
from deteccao.descricao import MotorDescricao
from deteccao.motor import COCO_CLASSES

log = logging.getLogger("rotulador")

_MAX_CACHE = 2048  # evita crescer sem limite em operação 24/7


class RotuladorObjetos:
    def __init__(self):
        self._ativo = settings.DESCRICAO_ENABLED
        self._conf_conhecido = settings.DESCRICAO_CONF_CONHECIDO
        nomes = {c.strip() for c in settings.DESCRICAO_CLASSES_CONHECIDAS.split(",") if c.strip()}
        # Allowlist de classes COCO "confiáveis". Vazio = todas as 80 contam.
        self._conhecidas = nomes or set(COCO_CLASSES)

        self._cache: dict[int, str] = {}      # tracker_id -> rótulo da IA
        self._pendentes: set[int] = set()      # ids já enfileirados p/ a IA
        self._lock = threading.Lock()
        self._fila: Queue = Queue(maxsize=64)

        if self._ativo:
            self._motor = MotorDescricao()
            threading.Thread(target=self._loop_ia, name="vlm", daemon=True).start()

    # ---- chamado pela pipeline de detecção a cada frame ----
    def atualizar(self, dets, frame):
        """Enfileira p/ a IA os objetos novos que precisam de descrição."""
        if not self._ativo:
            return
        for d in dets:
            if self._conhecido(d):
                continue
            with self._lock:
                if d.tracker_id in self._cache or d.tracker_id in self._pendentes:
                    continue
                self._pendentes.add(d.tracker_id)
            recorte = self._recortar(frame, d.caixa)
            try:
                self._fila.put_nowait((d.tracker_id, recorte))
            except Exception:  # fila cheia: tenta de novo num frame futuro  # noqa: BLE001
                with self._lock:
                    self._pendentes.discard(d.tracker_id)

    def rotulo(self, d) -> str:
        """Rótulo de exibição para um objeto (usado no desenho da caixa)."""
        if self._conhecido(d):
            return d.classe
        with self._lock:
            if d.tracker_id in self._cache:
                return self._cache[d.tracker_id]
        return "analisando…"

    # ---- internos ----
    def _conhecido(self, d) -> bool:
        return d.confianca >= self._conf_conhecido and d.classe in self._conhecidas

    @staticmethod
    def _recortar(frame, caixa):
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = caixa
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        return frame[y1:y2, x1:x2].copy()

    def _loop_ia(self):
        while True:
            try:
                tid, recorte = self._fila.get(timeout=1.0)
            except Empty:
                continue
            legenda = self._motor.descrever(recorte) if recorte is not None else ""
            rotulo = legenda or "objeto desconhecido"
            with self._lock:
                if len(self._cache) >= _MAX_CACHE:
                    self._cache.clear()
                self._cache[tid] = rotulo
                self._pendentes.discard(tid)
            log.info("IA descreveu objeto #%d: %r", tid, rotulo)
