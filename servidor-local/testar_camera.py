"""
Diagnóstico rápido da câmera (webcam, RTSP ou IP Webcam/MJPEG).

Abre a fonte definida em CAMERA_SOURCE, lê alguns frames e reporta resolução
e FPS reais — SEM precisar de Redis, API ou DeepFace. Use para validar a
câmera antes de subir o pipeline inteiro.

    python testar_camera.py            # lê 100 frames e mostra estatísticas
    python testar_camera.py --janela   # também exibe a imagem (precisa de GUI)
"""
import argparse
import time

import cv2

from config import settings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=100, help="quantos frames ler")
    ap.add_argument("--janela", action="store_true", help="exibir o vídeo")
    args = ap.parse_args()

    fonte = settings.camera_source
    print(f"Abrindo fonte: {fonte!r}")
    cap = cv2.VideoCapture(fonte)

    if not cap.isOpened():
        print("❌ NÃO foi possível abrir a câmera. Verifique:")
        print("   - celular e PC na MESMA rede Wi-Fi;")
        print("   - o IP/porta estão corretos (veja no app);")
        print("   - tente a URL no navegador do PC: deve mostrar o vídeo;")
        print("   - para IP Webcam, use o sufixo /video (MJPEG).")
        return

    largura = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    altura = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"✅ Conectado. Resolução: {largura}x{altura}")

    lidos, falhas = 0, 0
    t0 = time.time()
    while lidos < args.frames:
        ok, frame = cap.read()
        if not ok or frame is None:
            falhas += 1
            if falhas > 30:
                print("❌ Muitas falhas de leitura — stream instável.")
                break
            continue
        lidos += 1
        if args.janela:
            cv2.imshow("Teste de camera (q para sair)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    dt = time.time() - t0
    fps = lidos / dt if dt > 0 else 0
    print(f"📊 Lidos {lidos} frames em {dt:.1f}s  ->  {fps:.1f} FPS reais "
          f"(falhas: {falhas})")

    cap.release()
    if args.janela:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
