"""Add bounded, source-attributed language rehearsal from the Algerian Darja Corpus."""

import argparse
from collections import Counter
from hashlib import sha256
import heapq
import json
from pathlib import Path
import random
import re

from data import read_jsonl, write_jsonl


CORPUS = "https://huggingface.co/datasets/algerian-nlp/algerian-darja-corpus"
CONTACT = re.compile(
    r"https?://\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:\+?\d[\s.()/\-]*){9,}|<\|[^>]+\|>"
)


def sample_documents(path, count, seed):
    """Select distinct language windows. Keep document IDs stable across samples."""
    selected = []
    seen = set()
    digest = sha256()
    with path.open("rb") as stream:
        for raw in stream:
            digest.update(raw)
            if not raw.strip():
                continue
            source = json.loads(raw)
            text = source["text"]
            doc_id = sha256(text.encode("utf-8")).hexdigest()
            if doc_id in seen:
                continue
            seen.add(doc_id)
            rng = random.Random(f"{seed}:{doc_id}")
            priority = rng.random()
            if len(selected) == count and priority >= -selected[0][0]:
                continue
            words = CONTACT.sub(" ", text).split()
            if len(words) < 70:
                continue
            start = rng.randrange(len(words) - 69)
            excerpt = words[start:start + 70]
            if len(re.findall(r"[\u0600-\u06ff]", " ".join(excerpt))) < 45:
                continue
            record = (-priority, doc_id, " ".join(excerpt[:50]), " ".join(excerpt[50:]))
            if len(selected) == count:
                heapq.heapreplace(selected, record)
            else:
                heapq.heappush(selected, record)
    return sorted(selected, reverse=True), digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("instructions", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=96)
    parser.add_argument("--seed", type=int, default=27)
    args = parser.parse_args()
    rows = read_jsonl(args.instructions)
    training_count = sum(row["split"] == "train" for row in rows)
    if not 0 < args.samples <= training_count // 3:
        parser.error("Use a positive language-rehearsal sample count up to one third of supervised training rows")
    samples, corpus_hash = sample_documents(args.corpus, args.samples, args.seed)
    for _, doc_id, context, continuation in samples:
        rows.append({
            "conversation_id": f"darja-{doc_id}", "split": "train", "kind": "language_rehearsal",
            "source": "algerian-darja-corpus", "source_url": CORPUS, "source_sha256": corpus_hash,
            "input": context, "task": "Continue the passage in the same spoken language.",
            "output": continuation,
        })
    write_jsonl(args.output, rows)
    print(dict(Counter(row["split"] for row in rows)))


if __name__ == "__main__":
    main()
