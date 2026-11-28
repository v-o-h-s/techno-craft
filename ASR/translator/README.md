# Darija -> English translator

Model: [`zakaCH/Algerian-Darija-Translator`](https://huggingface.co/zakaCH/Algerian-Darija-Translator)
([NLLB-200 1.3B](https://huggingface.co/facebook/nllb-200-1.3B) fine-tuned on Algerian Darija), copied byte-for-byte from the Hugging Face release into `model/` (4.3 GB, git-ignored).
Meta lists the base checkpoint under CC BY-NC 4.0 and describes it as a research model.

The author published the weights in fp16, so this is the full precision that exists; upcasting to fp32 adds no information.

Usage: see `translate.py` (`Translator().translate(text)` or `python translate.py "..."`).
Needs `torch` and `transformers` (tested with transformers 5.x). The local weights file occupies about 4.3 GB. The CPU Compose profile uses CPU translation. With the CUDA profile, the full FP16 translator runs on the GPU during translation and ASR returns to the GPU afterward.

## Why this model
Benchmarked in `../../translation/bench/` against plain NLLB-1.3B, `ychafiqui/darija-to-english-2` (600M)
and `Farid59/nllb-darija-fr_eng` (600M). Scores are chrF on 5 English-reference cases:

| Model | chrF |
|---|---|
| facebook/nllb-200-distilled-1.3B | 46.9 |
| **zakaCH/Algerian-Darija-Translator** | 44.2 |
| ychafiqui/darija-to-english-2 | 36.1 |
| Farid59/nllb-darija-fr_eng | 12.6 |

The top two are within noise on 5 cases. This one was chosen because it handled Algerian phrasing better on real call transcripts.

## Known limitations (read before relying on it)
- French words written in Arabic script are often mistranslated: تريسيتي (électricité), لافاكتور (facture), الكونتور (compteur), الديجونكتور (disjoncteur).
- It sometimes changes numbers or negation (e.g. "48 hours" -> "84 hours", an added "don't").
- Arabizi (Latin-script Darija) is often copied through untranslated.
- Keep the original transcript alongside the translation. Tasks that need verbatim Darija (quotes, dialogue reconstruction, ASR correction) must use the original.
