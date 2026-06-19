"""
Motor de DESCRIÇÃO de objetos (VLM) — diz "o que é" um recorte de imagem.

Backend: Florence-2 (Microsoft, licença MIT), rodando LOCALMENTE na CPU via
HuggingFace Transformers. Recebe o recorte (BGR) de um objeto e devolve uma
legenda curta (ex.: "a wheelbarrow", "a cardboard box").

Usado só quando o YOLOX NÃO tem certeza (classe fora da allowlist ou confiança
baixa) — ver deteccao/rotulador.py. Por isso a latência (1–5s/ imagem na CPU)
é aceitável: roda 1x por objeto novo, em thread de fundo.

Carregamento do modelo é TARDIO (1ª descrição baixa ~0,5GB de pesos do HF).
"""
import logging

import cv2
import numpy as np

from config import settings

log = logging.getLogger("descricao")


class MotorDescricao:
    def __init__(self):
        self._modelo = None
        self._processor = None
        self._task = settings.FLORENCE_TASK

    def _carregar(self):
        if self._modelo is not None:
            return
        from unittest.mock import patch  # noqa: PLC0415

        import torch  # noqa: PLC0415
        from transformers import AutoModelForCausalLM, AutoProcessor  # noqa: PLC0415
        from transformers.dynamic_module_utils import get_imports  # noqa: PLC0415

        # Florence-2 importa flash_attn (só GPU) num try/except, mas o scanner
        # de imports do transformers o marca como obrigatório. Em CPU rodamos
        # sem ele — removemos da checagem para o modelo carregar com atenção eager.
        def _sem_flash_attn(filename):
            imports = get_imports(filename)
            return [i for i in imports if i != "flash_attn"]

        nome = settings.FLORENCE_MODEL
        log.info("Carregando VLM de descrição (%s)... (1ª vez baixa os pesos)", nome)
        self._torch = torch
        with patch("transformers.dynamic_module_utils.get_imports", _sem_flash_attn):
            self._modelo = AutoModelForCausalLM.from_pretrained(
                nome, trust_remote_code=True, torch_dtype=torch.float32,
                attn_implementation="eager",
            ).eval()
            self._processor = AutoProcessor.from_pretrained(
                nome, trust_remote_code=True
            )
        log.info("VLM de descrição pronto.")

    def descrever(self, recorte_bgr: np.ndarray) -> str:
        """Devolve uma legenda curta p/ o recorte (BGR). String vazia se falhar."""
        if recorte_bgr is None or recorte_bgr.size == 0:
            return ""
        try:
            self._carregar()
            from PIL import Image  # noqa: PLC0415

            rgb = cv2.cvtColor(recorte_bgr, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)

            inputs = self._processor(
                text=self._task, images=img, return_tensors="pt"
            )
            with self._torch.inference_mode():
                ids = self._modelo.generate(
                    input_ids=inputs["input_ids"],
                    pixel_values=inputs["pixel_values"],
                    max_new_tokens=48, num_beams=3, do_sample=False,
                )
            texto = self._processor.batch_decode(ids, skip_special_tokens=False)[0]
            parsed = self._processor.post_process_generation(
                texto, task=self._task, image_size=(img.width, img.height)
            )
            legenda = parsed.get(self._task, "")
            if isinstance(legenda, dict):           # tasks de detecção devolvem dict
                legenda = ", ".join(legenda.get("labels", [])) or ""
            return self._limpar(str(legenda))
        except Exception as e:  # noqa: BLE001
            log.warning("Falha ao descrever objeto: %s", e)
            return ""

    @staticmethod
    def _limpar(txt: str) -> str:
        txt = txt.strip().strip(".").strip()
        # tira artigos iniciais p/ caber melhor na caixa
        for art in ("a ", "an ", "the "):
            if txt.lower().startswith(art):
                txt = txt[len(art):]
                break
        return txt[:40]
