"""Algerian Darija -> English translator (zakaCH/Algerian-Darija-Translator, NLLB-200 1.3B, fp16).

Library:
    from translate import Translator
    t = Translator()            # loads ./model on CUDA if available
    t.translate("الضو مقطوع من البارح")

CLI:
    python translate.py "الضو مقطوع من البارح"
    echo "..." | python translate.py
"""

import os
import re
import sys
from pathlib import Path

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

MODEL_DIR = Path(__file__).resolve().parent / "model"
SRC_LANG = "arb_Arab"  # the fine-tune was trained with this source code
TGT_LANG = "eng_Latn"
MAX_WORDS = 40  # NLLB is sentence-level; long transcripts are split

_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\n+|\s+(?=(?:Agent|Customer|Caller)\s*:)")


def segments(text: str) -> list[str]:
    out = []
    for part in _SPLIT.split(text):
        words = part.split()
        for i in range(0, len(words), MAX_WORDS):
            chunk = " ".join(words[i : i + MAX_WORDS]).strip()
            if chunk:
                out.append(chunk)
    return out


class Translator:
    def __init__(self, model_dir: Path | str = MODEL_DIR, device: str | None = None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.batch_size = max(1, int(os.getenv("ASR_TRANSLATOR_BATCH", "4")))
        self.beams = max(1, int(os.getenv("ASR_TRANSLATOR_BEAMS", "1")))
        if self.device == "cpu":
            torch.set_num_threads(int(os.getenv("ASR_CPU_THREADS", "4")))
        # The published checkpoint is FP16. Loading directly onto the target
        # device avoids an intermediate FP32 copy of the 4.3 GB checkpoint.
        dtype = torch.float16
        self.tok = AutoTokenizer.from_pretrained(model_dir, src_lang=SRC_LANG, local_files_only=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(
            model_dir, dtype=dtype, device_map=self.device, local_files_only=True,
        ).eval()
        self.tgt_id = self.tok.convert_tokens_to_ids(TGT_LANG)

    def translate(self, text: str) -> str:
        return self.translate_many([text])[0]

    def translate_many(self, texts: list[str]) -> list[str]:
        parts = [segments(text) for text in texts]
        flat = [part for row in parts for part in row]
        translated: list[str] = []
        with torch.inference_mode():
            for index in range(0, len(flat), self.batch_size):
                batch = self.tok(flat[index:index + self.batch_size], return_tensors="pt",
                                 padding=True, truncation=True, max_length=256).to(self.device)
                generated = self.model.generate(
                    **batch, forced_bos_token_id=self.tgt_id, max_new_tokens=128,
                    num_beams=self.beams, no_repeat_ngram_size=4,
                )
                translated.extend(self.tok.batch_decode(generated, skip_special_tokens=True))
        results = []
        index = 0
        for row in parts:
            end = index + len(row)
            results.append(" ".join(part.strip() for part in translated[index:end] if part.strip()))
            index = end
        return results


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else sys.stdin.read()
    print(Translator().translate(text))
