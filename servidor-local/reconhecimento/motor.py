"""
Motor de reconhecimento facial.

Responsabilidade:
  - baixar os encodings dos funcionários ATIVOS da API (com cache/refresh);
  - extrair o embedding do rosto presente num frame (DeepFace/FaceNet);
  - comparar por SIMILARIDADE DE COSSENO e aplicar o limiar de confiança.

Definição de "confiança" aqui = similaridade de cosseno (0–1) entre o rosto
capturado e o encoding cadastrado mais próximo. É intuitivo: 1.0 = idêntico.
O limiar (RECOGNITION_MIN_CONFIDENCE, padrão 0.70) é comparado direto com ela.

LGPD: o motor recebe BYTES de imagem, extrai o vetor e não persiste nada.
"""
import logging
import time
from dataclasses import dataclass

import cv2
import httpx
import numpy as np

from config import settings

log = logging.getLogger("reconhecimento")


@dataclass
class Resultado:
    # status: "identificado" | "desconhecido" | "sem_face"
    status: str
    funcionario_id: int | None = None
    confianca: float | None = None


def _normalizar(m: np.ndarray) -> np.ndarray:
    """Normaliza L2 cada linha (para similaridade de cosseno via produto)."""
    normas = np.linalg.norm(m, axis=1, keepdims=True)
    normas[normas == 0] = 1e-10
    return m / normas


class MotorReconhecimento:
    def __init__(self, refresh_segundos: int = 300):
        self.modelo = settings.DEEPFACE_MODEL
        self.detector = settings.DEEPFACE_DETECTOR
        self.min_conf = settings.RECOGNITION_MIN_CONFIDENCE
        self.refresh_segundos = refresh_segundos

        self._ids: np.ndarray = np.empty((0,), dtype=int)
        self._nomes: dict[int, str] = {}        # funcionario_id -> nome
        self._matriz: np.ndarray | None = None  # (N, D) normalizada
        self._ultimo_refresh = 0.0

        # Aquece o DeepFace (primeira chamada baixa/carrega os pesos).
        self._aquecer()

    # ---- carga de encodings ----
    def atualizar_encodings(self, forcar: bool = False):
        agora = time.time()
        if not forcar and (agora - self._ultimo_refresh) < self.refresh_segundos:
            return
        url = f"{settings.API_BASE_URL}/funcionarios/encodings"
        try:
            resp = httpx.get(
                url, headers={"X-Device-Token": settings.DEVICE_API_TOKEN}, timeout=15
            )
            resp.raise_for_status()
            dados = resp.json()
        except httpx.HTTPError as e:
            log.error("Falha ao baixar encodings: %s", e)
            return

        vetores, ids, nomes = [], [], {}
        for e in dados:
            if e.get("modelo") != self.modelo:
                continue  # ignora encodings de modelo incompatível
            vetores.append(e["vetor"])
            ids.append(e["funcionario_id"])
            if e.get("nome"):
                nomes[e["funcionario_id"]] = e["nome"]

        self._nomes = nomes
        if vetores:
            mat = np.asarray(vetores, dtype=np.float32)
            self._matriz = _normalizar(mat)
            self._ids = np.asarray(ids, dtype=int)
        else:
            self._matriz, self._ids = None, np.empty((0,), dtype=int)

        self._ultimo_refresh = agora
        log.info("Encodings atualizados: %d vetores de %d funcionários.",
                 len(ids), len(set(ids)))

    # ---- reconhecimento ----
    def reconhecer(self, jpeg: bytes) -> Resultado:
        self.atualizar_encodings()  # respeita o intervalo de refresh

        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return Resultado("sem_face")

        # Downscale antes da detecção: num frame menor o detector roda muito
        # mais rápido, então o worker dá conta de mais frames (cenário B).
        largura_alvo = settings.RECOGNITION_DETECT_WIDTH
        if largura_alvo and img.shape[1] > largura_alvo:
            escala = largura_alvo / img.shape[1]
            img = cv2.resize(img, (largura_alvo, int(img.shape[0] * escala)))

        embeddings = self._extrair_embeddings(img)
        if not embeddings:
            return Resultado("sem_face")

        if self._matriz is None or len(self._ids) == 0:
            return Resultado("desconhecido")  # ninguém cadastrado ainda

        melhor = Resultado("desconhecido")
        for emb in embeddings:
            q = _normalizar(emb.reshape(1, -1))[0]
            sims = self._matriz @ q          # similaridade de cosseno (N,)
            idx = int(np.argmax(sims))
            conf = float(sims[idx])
            if melhor.confianca is None or conf > melhor.confianca:
                if conf >= self.min_conf:
                    melhor = Resultado("identificado", int(self._ids[idx]), conf)
                else:
                    melhor = Resultado("desconhecido", None, conf)
        return melhor

    def analisar_frame(self, img: np.ndarray) -> list[dict]:
        """
        Para VISUALIZAÇÃO: devolve todos os rostos do frame com sua caixa
        (facial_area), status, nome e confiança. Diferente de reconhecer(),
        que só retorna o melhor match único.
        """
        self.atualizar_encodings()
        try:
            reps = self._DeepFace.represent(
                img_path=img, model_name=self.modelo,
                detector_backend=self.detector, enforce_detection=False, align=True,
            )
        except Exception:  # noqa: BLE001
            return []

        resultados = []
        for r in reps:
            # com enforce_detection=False, um frame sem rosto volta como
            # "face" do quadro inteiro com face_confidence 0 — descartamos.
            if not r.get("face_confidence"):
                continue
            area = r.get("facial_area", {}) or {}
            emb = np.asarray(r["embedding"], dtype=np.float32)
            item = {"area": area, "status": "desconhecido",
                    "funcionario_id": None, "nome": None, "confianca": None}
            if self._matriz is not None and len(self._ids):
                q = _normalizar(emb.reshape(1, -1))[0]
                sims = self._matriz @ q
                idx = int(np.argmax(sims))
                conf = float(sims[idx])
                item["confianca"] = conf
                if conf >= self.min_conf:
                    fid = int(self._ids[idx])
                    item.update(status="identificado", funcionario_id=fid,
                                nome=self._nomes.get(fid))
            resultados.append(item)
        return resultados

    # ---- DeepFace ----
    def _aquecer(self):
        try:
            from deepface import DeepFace  # noqa: PLC0415
            self._DeepFace = DeepFace
            log.info("Carregando modelo %s...", self.modelo)
            # Build do modelo na memória (1ª chamada é lenta).
            DeepFace.build_model(self.modelo)
            log.info("Modelo pronto.")
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"Falha ao inicializar DeepFace: {e}") from e

    def _extrair_embeddings(self, img: np.ndarray) -> list[np.ndarray]:
        try:
            reps = self._DeepFace.represent(
                img_path=img,
                model_name=self.modelo,
                detector_backend=self.detector,
                enforce_detection=True,  # ValueError se não houver rosto
                align=True,
            )
        except ValueError:
            return []  # nenhum rosto no frame
        return [np.asarray(r["embedding"], dtype=np.float32) for r in reps]
