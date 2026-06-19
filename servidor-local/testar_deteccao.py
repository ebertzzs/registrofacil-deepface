"""
Diagnóstico rápido da detecção de objetos (YOLOX + ByteTrack).

Abre a câmera (CAMERA_SOURCE), roda alguns frames pelo motor e imprime os
objetos detectados/rastreados — SEM precisar de Redis nem do worker. Use para
validar o modelo antes de subir o pipeline.

    python testar_deteccao.py            # 30 frames, resume o que viu
    python testar_deteccao.py --frames 60
"""
import argparse
import time
from collections import Counter

import cv2

from config import settings
from deteccao.motor import MotorDeteccao


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=30)
    args = ap.parse_args()

    print("Carregando motor de detecção...")
    motor = MotorDeteccao()

    fonte = settings.camera_source
    print(f"Abrindo fonte: {fonte!r}")
    cap = cv2.VideoCapture(fonte)
    if not cap.isOpened():
        print("❌ Não foi possível abrir a câmera.")
        return

    classes = Counter()
    ids = set()
    lidos = 0
    t0 = time.time()
    while lidos < args.frames:
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        lidos += 1
        for d in motor.detectar_img(frame):
            classes[d.classe] += 1
            ids.add(d.tracker_id)

    dt = time.time() - t0
    cap.release()
    print(f"\n📊 {lidos} frames em {dt:.1f}s -> {lidos / dt:.1f} fps de inferência")
    print(f"   objetos distintos rastreados (ids): {len(ids)}")
    print("   detecções por classe (somadas nos frames):")
    for classe, n in classes.most_common():
        print(f"     - {classe}: {n}")
    if not classes:
        print("     (nada detectado — cena vazia? confiança alta demais?)")


if __name__ == "__main__":
    main()
