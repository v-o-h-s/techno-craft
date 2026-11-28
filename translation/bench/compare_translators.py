"""Compare Darija -> English translators on the same inputs.

Sets:
  A  translation cases from the Spectrum eval that have an English reference (scored with chrF)
  B  inputs of other Spectrum eval tasks (no reference; for reading)
  C  real platform transcripts from a Spectral CSV export (no reference; for reading)

The eval file is only read for inputs and references. Nothing here trains on it.

Usage:
  python compare_translators.py --eval EVAL.jsonl --calls CALLS.csv --out results.json [--models a,b] [--device cuda]
"""

import argparse
import csv
import json
import re
import time
from collections import Counter
from pathlib import Path

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

MODELS = {
    "algerian-nllb-1.3b": ("zakaCH/Algerian-Darija-Translator", "arb_Arab"),
    "nllb-1.3b-base-ary": ("facebook/nllb-200-distilled-1.3B", "ary_Arab"),
    "moroccan-nllb-600m": ("ychafiqui/darija-to-english-2", "ary_Arab"),
    "farid-nllb-600m": ("Farid59/nllb-darija-fr_eng", "ary_Arab"),
    # Same model, French target: does going to French keep Arabized-French loanwords intact?
    "farid-nllb-600m-fr": ("Farid59/nllb-darija-fr_eng", "ary_Arab", "fra_Latn"),
}

SEGMENT_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\s*<sepa>\s*|\n+|\s+(?=(?:Agent|Customer|Caller)\s*:)")
MAX_WORDS = 40


def segments(text: str) -> list[str]:
    """Split a transcript into sentence-sized pieces NLLB can handle (it was trained on sentences)."""
    out = []
    for part in SEGMENT_SPLIT.split(text):
        words = part.split()
        for i in range(0, len(words), MAX_WORDS):
            chunk = " ".join(words[i : i + MAX_WORDS]).strip()
            if chunk:
                out.append(chunk)
    return out


def chrf(hyp: str, ref: str, n: int = 6, beta: float = 2.0) -> float:
    """Character n-gram F-score (chrF), whitespace removed, averaged over n=1..6."""
    hyp, ref = re.sub(r"\s+", "", hyp.lower()), re.sub(r"\s+", "", ref.lower())
    ps, rs = [], []
    for k in range(1, n + 1):
        h = Counter(hyp[i : i + k] for i in range(len(hyp) - k + 1))
        r = Counter(ref[i : i + k] for i in range(len(ref) - k + 1))
        if not h or not r:
            continue
        overlap = sum((h & r).values())
        ps.append(overlap / sum(h.values()))
        rs.append(overlap / sum(r.values()))
    if not ps:
        return 0.0
    p, r = sum(ps) / len(ps), sum(rs) / len(rs)
    return 0.0 if p + r == 0 else 100 * (1 + beta**2) * p * r / (beta**2 * p + r)


def load_inputs(eval_path: Path, calls_path: Path | None) -> list[dict]:
    rows = [json.loads(l) for l in eval_path.open(encoding="utf-8") if l.strip()]
    items = []
    for r in rows:
        if r["capability"].startswith("14_") and "english" in r["task"].lower():
            items.append({"set": "A", "id": r["id"], "text": r["input"], "ref": r["output"]})
    # B: two inputs per other capability, skipping Arabizi-only so the set mirrors ASR output (Arabic script)
    per_cap = Counter()
    for r in rows:
        cap = r["capability"]
        if cap.startswith("14_") or per_cap[cap] >= 2 or not isinstance(r["input"], str):
            continue
        per_cap[cap] += 1
        items.append({"set": "B", "id": r["id"], "text": r["input"]})
    if calls_path and calls_path.exists():
        csv.field_size_limit(10**8)
        seen = set()
        for r in csv.DictReader(calls_path.open(encoding="utf-8-sig")):
            t = (r.get("transcript") or "").strip()
            key = t[:80]
            if r.get("status") != "done" or len(t.split()) < 20 or key in seen:
                continue
            seen.add(key)
            items.append({"set": "C", "id": r["filename"], "text": t})
            if sum(1 for i in items if i["set"] == "C") >= 8:
                break
    return items


def run_model(name: str, items: list[dict], device: str) -> dict:
    repo, src, *tgt = MODELS[name]
    tok = AutoTokenizer.from_pretrained(repo, src_lang=src)
    dtype = torch.float16 if device == "cuda" else torch.float32
    model = AutoModelForSeq2SeqLM.from_pretrained(repo, dtype=dtype).to(device).eval()
    eng = tok.convert_tokens_to_ids(tgt[0] if tgt else "eng_Latn")
    started = time.perf_counter()
    out = {}
    for it in items:
        segs = segments(it["text"])
        translated = []
        for i in range(0, len(segs), 8):
            batch = tok(segs[i : i + 8], return_tensors="pt", padding=True, truncation=True, max_length=256).to(device)
            with torch.inference_mode():
                gen = model.generate(**batch, forced_bos_token_id=eng, max_new_tokens=160, num_beams=4, no_repeat_ngram_size=4)
            translated += tok.batch_decode(gen, skip_special_tokens=True)
        out[it["id"]] = " ".join(translated)
    seconds = time.perf_counter() - started
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return {"seconds": round(seconds, 1), "translations": out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", type=Path, required=True)
    ap.add_argument("--calls", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()

    items = load_inputs(a.eval, a.calls)
    print(f"{len(items)} inputs: {Counter(i['set'] for i in items)}", flush=True)
    results = json.loads(a.out.read_text(encoding="utf-8")) if a.out.exists() else {"items": items, "models": {}}
    results["items"] = items
    for name in a.models.split(","):
        print(f"running {name} on {a.device}...", flush=True)
        r = run_model(name, items, a.device)
        a_items = [i for i in items if i["set"] == "A"]
        r["chrf_A"] = round(sum(chrf(r["translations"][i["id"]], i["ref"]) for i in a_items) / max(1, len(a_items)), 1)
        results["models"][name] = r
        print(f"  {name}: chrF(A)={r['chrf_A']}  {r['seconds']}s", flush=True)
        a.out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
