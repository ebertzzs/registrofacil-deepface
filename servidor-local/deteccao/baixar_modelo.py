"""
Baixa o peso ONNX do YOLOX (licença Apache-2.0) para YOLOX_MODEL_PATH.

Pesos oficiais hospedados no release do projeto YOLOX:
    python -m deteccao.baixar_modelo            # baixa o definido no .env
    python -m deteccao.baixar_modelo yolox_tiny # baixa outra variante

Variantes (quanto maior, mais preciso e mais lento na CPU):
    yolox_nano (416)  <  yolox_tiny (416)  <  yolox_s (640)  <  yolox_m (640)
Ajuste YOLOX_INPUT_SIZE no .env conforme a variante (416 p/ nano/tiny).
"""
import os
import sys
import urllib.request

from config import settings

BASE = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0"
DISPONIVEIS = ("yolox_nano", "yolox_tiny", "yolox_s", "yolox_m", "yolox_l", "yolox_x")


def _progresso(bloco, tam_bloco, total):
    if total > 0:
        pct = min(100, bloco * tam_bloco * 100 // total)
        print(f"\r  baixando... {pct}%", end="", flush=True)


def main():
    if len(sys.argv) > 1:
        nome = sys.argv[1].removesuffix(".onnx")
        destino = os.path.join(os.path.dirname(settings.YOLOX_MODEL_PATH) or ".",
                               f"{nome}.onnx")
    else:
        destino = settings.YOLOX_MODEL_PATH
        nome = os.path.basename(destino).removesuffix(".onnx")

    if nome not in DISPONIVEIS:
        print(f"Variante inválida: {nome}. Use uma de: {', '.join(DISPONIVEIS)}")
        sys.exit(1)

    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    url = f"{BASE}/{nome}.onnx"
    print(f"Baixando {url}\n  -> {destino}")
    urllib.request.urlretrieve(url, destino, _progresso)
    print(f"\nPronto: {destino} ({os.path.getsize(destino) // 1024} KB)")


if __name__ == "__main__":
    main()
