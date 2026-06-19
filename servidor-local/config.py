"""
Configuração do SERVIDOR LOCAL (captura + worker), lida do .env da raiz.

Em dev (nativo), rodamos a partir de servidor-local/ e o .env fica em ../.env.
Em Docker, o compose injeta as variáveis no ambiente (env_file: ../.env).
Por isso aceitamos os dois caminhos de .env.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- Redis (fila de frames) ---
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_QUEUE: str = "frames"          # stream amostrado (worker reconhece)
    STREAM_MAXLEN: int = 100             # backpressure: descarta frames antigos
    PREVIEW_QUEUE: str = "frames_preview"  # stream de alta taxa (só visualização)
    PREVIEW_MAXLEN: int = 30             # buffer curto: só interessa o recente

    # --- Câmera / captura ---
    CAMERA_SOURCE: str = "0"             # RTSP url ou índice da webcam ("0")
    CAMERA_ID: str = "cam-entrada"       # identificador da origem (vai no registro)
    FRAME_SAMPLE_RATE: int = 10          # processa 1 a cada N frames lidos
    CAPTURE_FPS: int = 15                # limita a taxa de leitura do loop

    # --- API (usado pelo worker no módulo 6) ---
    API_BASE_URL: str = "http://localhost:8000"
    DEVICE_API_TOKEN: str = "dev-device-token-troque"

    # --- Outbox (envio com retry / offline) ---
    OUTBOX_PATH: str = "outbox.db"       # arquivo SQLite da fila durável
    OUTBOX_MAX_BACKOFF_S: int = 300      # teto do backoff entre tentativas
    OUTBOX_POLL_S: float = 1.0           # intervalo de varredura da outbox

    # --- Reconhecimento (usado pelo worker no módulo 5) ---
    DEEPFACE_MODEL: str = "Facenet"
    DEEPFACE_DETECTOR: str = "opencv"
    RECOGNITION_MIN_CONFIDENCE: float = 0.70
    # Largura para a detecção do worker (downscale acelera). 0 = sem reduzir.
    RECOGNITION_DETECT_WIDTH: int = 960
    # Mostra idade/gênero/raça/emoção na aba Câmera (DeepFace.analyze).
    # Pesado em CPU — só para demonstração; deixa o preview mais lento.
    STREAM_ANALISE_ATRIBUTOS: bool = True

    # --- Detecção de objetos em movimento (YOLOX + ByteTrack) ---
    # Módulo SEPARADO do ponto facial; consome os mesmos frames do Redis via
    # um consumer group próprio. YOLOX é Apache-2.0; ByteTrack (Supervision) MIT.
    YOLOX_MODEL_PATH: str = "modelos/yolox_s.onnx"  # peso ONNX (rode baixar_modelo)
    YOLOX_INPUT_SIZE: int = 640          # 640 p/ yolox_s/m; 416 p/ nano/tiny
    DETECTION_MIN_CONFIDENCE: float = 0.30
    DETECTION_NMS_THRESHOLD: float = 0.45
    # Classes COCO a manter (nomes separados por vírgula). Vazio = todas.
    DETECTION_CLASSES: str = ""
    DETECTION_SOURCE_QUEUE: str = "frames"             # stream lido (= REDIS_QUEUE)
    DETECTION_PREVIEW_QUEUE: str = "deteccao_preview"  # frames anotados (viz)
    DETECTION_PREVIEW_MAXLEN: int = 30
    DETECTION_PUBLISH_PREVIEW: bool = True

    # --- Descrição de objetos desconhecidos por IA (VLM Florence-2, MIT, CPU) ---
    # Quando o YOLOX não tem certeza (confiança < limiar ou classe fora da
    # allowlist), recorta a caixa e pergunta ao VLM "o que é isto?" — 1x por
    # objeto (tracker_id), em thread de fundo. Pesos baixam do HuggingFace.
    DESCRICAO_ENABLED: bool = True
    FLORENCE_MODEL: str = "microsoft/Florence-2-base-ft"
    FLORENCE_TASK: str = "<CAPTION>"          # <CAPTION> | <DETAILED_CAPTION> | <OD>
    DESCRICAO_CONF_CONHECIDO: float = 0.50    # >= isso (e na allowlist) confia no YOLOX
    # Classes COCO consideradas "conhecidas" (não chamam a IA). Vazio = as 80.
    DESCRICAO_CLASSES_CONHECIDAS: str = ""

    @property
    def deteccao_classes(self) -> list[str]:
        return [c.strip() for c in self.DETECTION_CLASSES.split(",") if c.strip()]

    @property
    def camera_source(self):
        """Devolve int (webcam) se for um número, senão a string (RTSP)."""
        s = self.CAMERA_SOURCE.strip()
        return int(s) if s.isdigit() else s


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
