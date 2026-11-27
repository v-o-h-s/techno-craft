"""Compare lexical and frozen semantic call-topic classifiers on authored probes."""

import argparse
import json
from pathlib import Path
import sys
import unicodedata

from call_triage import HERE, fit_topic, metrics, read_calls


def read_conversations(path):
    with path.open(encoding="utf-8-sig") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    return [
        {
            "call_id": row["id"],
            "topic": row["topic"],
            "transcript": "\n".join(turn["text"] for turn in row["turns"]),
        }
        for row in rows
    ]


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def embed(checkpoint, transcripts, prefix):
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float32
    if device == "cuda":
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    print(f"Loading frozen encoder on {device}", file=sys.stderr, flush=True)
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    model = AutoModel.from_pretrained(checkpoint, local_files_only=True, dtype=dtype)
    if hasattr(model.config, "use_cache"):
        model.config.use_cache = False
    model.to(device).eval()
    print(f"Encoding {len(transcripts)} transcripts", file=sys.stderr, flush=True)
    batches = []
    with torch.inference_mode():
        for start in range(0, len(transcripts), 8):
            inputs = tokenizer(
                [prefix + text for text in transcripts[start:start + 8]], padding=True, truncation=True,
                max_length=512, return_tensors="pt",
            ).to(device)
            hidden = model(**inputs).last_hidden_state.float()
            mask = inputs.attention_mask.unsqueeze(-1)
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp_min(1)
            batches.append(torch.nn.functional.normalize(pooled).cpu().numpy())
    return np.concatenate(batches), device


def main():
    from sklearn.linear_model import LogisticRegression

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", help="Local checkpoint directory or cached model ID")
    parser.add_argument("--prefix", default="", help="Encoder input prefix, such as 'query: ' for E5")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    train = read_calls(HERE / "train.csv")
    labels = {call["topic"] for call in train}
    train_texts = {normalized(call["transcript"]) for call in train}
    grounded = read_conversations(HERE / "spectrum" / "grounded_conversations.jsonl")
    probes = {
        "synthetic_single_turn": read_calls(HERE / "synthetic_check.csv"),
        "scenario_grounded_calls": grounded,
    }
    excluded = {}
    for name, rows in probes.items():
        excluded[name] = {
            "out_of_taxonomy": [call["call_id"] for call in rows if call["topic"] not in labels],
            "exact_training_overlap": [
                call["call_id"] for call in rows if normalized(call["transcript"]) in train_texts
            ],
        }
        rejected = set(excluded[name]["out_of_taxonomy"] + excluded[name]["exact_training_overlap"])
        probes[name] = [call for call in rows if call["call_id"] not in rejected]

    all_calls = train + [call for rows in probes.values() for call in rows]
    vectors, device = embed(args.checkpoint, [call["transcript"] for call in all_calls], args.prefix)
    training_vectors = vectors[:len(train)]
    semantic = LogisticRegression(C=4, class_weight="balanced", max_iter=500)
    semantic.fit(training_vectors, [call["topic"] for call in train])
    lexical = fit_topic(train)
    report = {"checkpoint": args.checkpoint, "device": device, "prefix": args.prefix, "sets": {}}
    start = len(train)
    for name, rows in probes.items():
        actual = [call["topic"] for call in rows]
        predictions = {
            "lexical": lexical.predict([call["transcript"] for call in rows]).tolist(),
            "frozen_semantic": semantic.predict(vectors[start:start + len(rows)]).tolist(),
        }
        report["sets"][name] = {
            "excluded": excluded[name],
            "metrics": {key: metrics(actual, values) for key, values in predictions.items()},
            "calls": [
                {
                    "call_id": call["call_id"], "actual": call["topic"],
                    **{key: values[index] for key, values in predictions.items()},
                }
                for index, call in enumerate(rows)
            ],
        }
        start += len(rows)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({name: result["metrics"] for name, result in report["sets"].items()}, indent=2))


if __name__ == "__main__":
    main()
