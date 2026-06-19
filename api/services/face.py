"""
Geração de encoding facial a partir de uma foto enviada pelo RH no cadastro.

LGPD/minimização: recebemos os bytes da imagem APENAS em memória, extraímos o
vetor de embedding e descartamos a imagem. Nada é gravado em disco.

DeepFace/TensorFlow são pesados. Para manter a API leve e testável, o import
é PREGUIÇOSO: só carrega quando o endpoint de encoding é realmente chamado.
Assim, login/registros/relatórios funcionam mesmo sem o extra instalado.
"""
from config import settings


class FaceError(Exception):
    """Erro de processamento facial (sem face, múltiplas faces, etc.)."""


def gerar_encoding(imagem_bytes: bytes) -> tuple[list[float], int, str]:
    """
    Recebe os bytes de uma imagem e retorna (vetor, dimensao, modelo).
    Levanta FaceError se nenhuma (ou mais de uma) face for detectada.
    """
    try:
        import cv2  # noqa: PLC0415  (lazy)
        import numpy as np  # noqa: PLC0415
        from deepface import DeepFace  # noqa: PLC0415
    except ImportError as e:  # pragma: no cover
        raise FaceError(
            "Dependências de reconhecimento ausentes. Instale: "
            "pip install -r requirements-face.txt"
        ) from e

    # Decodifica a imagem em memória (BGR), sem tocar o disco.
    arr = np.frombuffer(imagem_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise FaceError("Arquivo enviado não é uma imagem válida.")

    modelo = settings.DEEPFACE_MODEL if hasattr(settings, "DEEPFACE_MODEL") else "Facenet"

    try:
        reps = DeepFace.represent(
            img_path=img,
            model_name=modelo,
            detector_backend="opencv",
            enforce_detection=True,  # falha se não houver rosto
            align=True,
        )
    except ValueError as e:
        raise FaceError("Nenhum rosto detectado na imagem.") from e

    if not reps:
        raise FaceError("Nenhum rosto detectado na imagem.")
    if len(reps) > 1:
        raise FaceError(
            "Mais de um rosto na imagem. Envie uma foto com apenas o funcionário."
        )

    vetor = [float(x) for x in reps[0]["embedding"]]
    return vetor, len(vetor), modelo
