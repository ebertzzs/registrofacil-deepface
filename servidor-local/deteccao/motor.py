"""
Motor de detecção de OBJETOS em movimento (YOLOX + ByteTrack).

Espelha o papel do reconhecimento.motor, mas para "coisas" em vez de rostos:
  - YOLOX (ONNX, licença Apache-2.0) detecta objetos das 80 classes COCO;
  - ByteTrack via Supervision (MIT) atribui um ID estável a cada objeto e o
    segue entre frames (é o que dá a noção de "movimento").

Tudo permissivo p/ uso comercial — não usamos o YOLO do Ultralytics (AGPL).

Inferência em ONNX Runtime (CPU): leve e sem dependência de PyTorch/TensorFlow.
As rotinas de pré/pós-processamento abaixo são adaptadas do demo oficial do
YOLOX (Megvii-BaseDetection/YOLOX, Apache-2.0).
"""
import logging
import os
from dataclasses import dataclass

import cv2
import numpy as np

from config import settings

log = logging.getLogger("deteccao")

# Classes do dataset COCO, na ordem usada pelo YOLOX.
COCO_CLASSES = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train",
    "truck", "boat", "traffic light", "fire hydrant", "stop sign",
    "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag",
    "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite",
    "baseball bat", "baseball glove", "skateboard", "surfboard",
    "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon",
    "bowl", "banana", "apple", "sandwich", "orange", "broccoli", "carrot",
    "hot dog", "pizza", "donut", "cake", "chair", "couch", "potted plant",
    "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote",
    "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
    "hair drier", "toothbrush",
)


@dataclass
class Deteccao:
    tracker_id: int          # id estável atribuído pelo ByteTrack
    classe_id: int
    classe: str
    confianca: float
    caixa: tuple[int, int, int, int]  # (x1, y1, x2, y2) no frame original


# ---------------------------------------------------------------------------
# Pré/pós-processamento YOLOX (adaptado do demo oficial — Apache-2.0)
# ---------------------------------------------------------------------------
def _preprocess(img: np.ndarray, input_size: tuple[int, int]):
    """Letterbox p/ (H,W) com padding 114, retorna tensor CHW e a escala."""
    padded = np.ones((input_size[0], input_size[1], 3), dtype=np.uint8) * 114
    r = min(input_size[0] / img.shape[0], input_size[1] / img.shape[1])
    rw, rh = int(img.shape[1] * r), int(img.shape[0] * r)
    resized = cv2.resize(img, (rw, rh), interpolation=cv2.INTER_LINEAR).astype(np.uint8)
    padded[:rh, :rw] = resized
    padded = padded.transpose(2, 0, 1)  # HWC -> CHW
    return np.ascontiguousarray(padded, dtype=np.float32), r


def _demo_postprocess(outputs: np.ndarray, input_size: tuple[int, int]) -> np.ndarray:
    """Decodifica as grades/strides do YOLOX (sem decode embutido no ONNX)."""
    grids, expanded_strides = [], []
    strides = [8, 16, 32]
    hsizes = [input_size[0] // s for s in strides]
    wsizes = [input_size[1] // s for s in strides]
    for hsize, wsize, stride in zip(hsizes, wsizes, strides):
        xv, yv = np.meshgrid(np.arange(wsize), np.arange(hsize))
        grid = np.stack((xv, yv), 2).reshape(1, -1, 2)
        grids.append(grid)
        expanded_strides.append(np.full((*grid.shape[:2], 1), stride))
    grids = np.concatenate(grids, 1)
    expanded_strides = np.concatenate(expanded_strides, 1)
    outputs = outputs.copy()
    outputs[..., :2] = (outputs[..., :2] + grids) * expanded_strides
    outputs[..., 2:4] = np.exp(outputs[..., 2:4]) * expanded_strides
    return outputs


def _nms(boxes: np.ndarray, scores: np.ndarray, nms_thr: float) -> list[int]:
    """NMS de classe única."""
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1 + 1)
        h = np.maximum(0.0, yy2 - yy1 + 1)
        inter = w * h
        ovr = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[np.where(ovr <= nms_thr)[0] + 1]
    return keep


def _multiclass_nms(boxes, scores, nms_thr, score_thr):
    """NMS por classe. Retorna array [x1,y1,x2,y2,score,classe] ou None."""
    final = []
    for cls in range(scores.shape[1]):
        cls_scores = scores[:, cls]
        mask = cls_scores > score_thr
        if not mask.any():
            continue
        b, s = boxes[mask], cls_scores[mask]
        keep = _nms(b, s, nms_thr)
        if keep:
            cls_col = np.full((len(keep), 1), cls, dtype=np.float32)
            final.append(np.concatenate([b[keep], s[keep, None], cls_col], 1))
    return np.concatenate(final, 0) if final else None


class MotorDeteccao:
    def __init__(self):
        import onnxruntime as ort  # noqa: PLC0415  (import tardio: dep opcional)
        import supervision as sv   # noqa: PLC0415

        caminho = settings.YOLOX_MODEL_PATH
        if not os.path.exists(caminho):
            raise FileNotFoundError(
                f"Modelo YOLOX não encontrado em {caminho!r}. "
                f"Rode: python -m deteccao.baixar_modelo"
            )

        log.info("Carregando YOLOX (%s)...", caminho)
        self._sess = ort.InferenceSession(
            caminho, providers=["CPUExecutionProvider"]
        )
        self._input_name = self._sess.get_inputs()[0].name
        s = settings.YOLOX_INPUT_SIZE
        self._input_size = (s, s)
        self._min_conf = settings.DETECTION_MIN_CONFIDENCE
        self._nms_thr = settings.DETECTION_NMS_THRESHOLD

        # Filtro opcional de classes (por nome). Vazio = todas.
        nomes = set(settings.deteccao_classes)
        self._classes_filtro = {
            i for i, n in enumerate(COCO_CLASSES) if n in nomes
        } if nomes else None
        if self._classes_filtro is not None:
            log.info("Filtrando classes: %s", sorted(nomes))

        self._sv = sv
        self._tracker = sv.ByteTrack()
        log.info("Motor de detecção pronto (input=%dx%d).", s, s)

    def detectar(self, jpeg: bytes) -> list[Deteccao]:
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return []
        return self.detectar_img(img)

    def detectar_img(self, img: np.ndarray) -> list[Deteccao]:
        tensor, ratio = _preprocess(img, self._input_size)
        saida = self._sess.run(None, {self._input_name: tensor[None]})[0]
        preds = _demo_postprocess(saida, self._input_size)[0]

        boxes = preds[:, :4]
        scores = preds[:, 4:5] * preds[:, 5:]      # obj_conf * class_conf
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
        xyxy /= ratio                               # volta p/ coords do frame

        dets = _multiclass_nms(xyxy, scores, self._nms_thr, self._min_conf)

        sv = self._sv
        if dets is None:
            deteccoes = sv.Detections.empty()
        else:
            class_id = dets[:, 5].astype(int)
            if self._classes_filtro is not None:
                m = np.isin(class_id, list(self._classes_filtro))
                dets, class_id = dets[m], class_id[m]
            deteccoes = sv.Detections(
                xyxy=dets[:, :4].astype(np.float32),
                confidence=dets[:, 4].astype(np.float32),
                class_id=class_id,
            )

        # ByteTrack: associa IDs estáveis frame a frame.
        rastreadas = self._tracker.update_with_detections(deteccoes)

        resultado = []
        for caixa, conf, cls, tid in zip(
            rastreadas.xyxy, rastreadas.confidence,
            rastreadas.class_id, rastreadas.tracker_id,
        ):
            if tid is None:
                continue
            x1, y1, x2, y2 = (int(v) for v in caixa)
            resultado.append(Deteccao(
                tracker_id=int(tid),
                classe_id=int(cls),
                classe=COCO_CLASSES[int(cls)],
                confianca=float(conf),
                caixa=(x1, y1, x2, y2),
            ))
        return resultado
