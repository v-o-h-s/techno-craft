"""CPU-only baseline for classifying and summarizing SONELGAZ transcripts."""

import argparse
from collections import Counter
import csv
import json
from math import log
from pathlib import Path
import re
import unicodedata


HERE = Path(__file__).resolve().parent
AXES = ("intent", "topic")
ARABIC_VARIANTS = str.maketrans("أإآٱى", "ااااي")


def read_calls(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def features(transcript):
    text = unicodedata.normalize("NFKC", transcript).casefold()
    text = re.sub(r"[\u0640\u064b-\u065f\u0670]", "", text.translate(ARABIC_VARIANTS))
    tokens = re.findall(r"[^\W_]+", text)
    for token in tokens:
        padded = f" {token} "
        for size in range(2, 6):
            yield from (padded[i:i + size] for i in range(len(padded) - size + 1))


class Classifier:
    def __init__(self, rows, axis):
        self.counts = {}
        for row in rows:
            self.counts.setdefault(row[axis], Counter()).update(set(features(row["transcript"])))
        if len(self.counts) < 2:
            raise ValueError(f"Training requires at least two {axis} labels")
        self.vocabulary = set().union(*self.counts.values())
        self.denominators = {
            label: log(sum(counts.values()) + len(self.vocabulary))
            for label, counts in self.counts.items()
        }

    def predict(self, grams, minimum_margin):
        known = grams & self.vocabulary
        if not known:
            return {"label": "needs_review", "margin": None}
        scores = sorted(
            (
                sum(log(counts[gram] + 1) for gram in known) / len(known)
                - self.denominators[label],
                label,
            )
            for label, counts in self.counts.items()
        )
        best, label = scores[-1]
        margin = best - scores[-2][0]
        return {
            "label": label if margin > minimum_margin else "needs_review",
            "margin": round(margin, 4),
        }


def train(rows):
    return {axis: Classifier(rows, axis) for axis in AXES}


def summarize_batch(calls, models, minimum_margin=0.03):
    """Accept one transcript per call and return JSON-ready counts and labels."""
    results = []
    for call in calls:
        grams = set(features(call["transcript"] or ""))
        results.append({
            "call_id": call["call_id"],
            **{axis: models[axis].predict(grams, minimum_margin) for axis in AXES},
        })

    distributions = {}
    for axis in AXES:
        counts = Counter(row[axis]["label"] for row in results)
        distributions[axis] = [
            {"label": label, "count": count, "share": round(count / len(results), 4)}
            for label, count in counts.most_common()
        ]

    topics = [
        item for item in distributions["topic"]
        if item["label"] not in {"other", "needs_review"}
    ]
    review_count = sum(
        any(row[axis]["label"] == "needs_review" for axis in AXES) for row in results
    )
    return {
        "total_calls": len(results),
        "review_count": review_count,
        "top_topics": topics,
        "distributions": distributions,
        "calls": results,
    }


def evaluate(rows, predictions):
    report = {}
    for axis in AXES:
        counts = Counter(
            (row[axis], result[axis]["label"]) for row, result in zip(rows, predictions)
        )
        labels = sorted({row[axis] for row in rows})
        by_label = {}
        for label in labels:
            correct = counts[label, label]
            support = sum(n for (actual, _), n in counts.items() if actual == label)
            predicted = sum(n for (_, guess), n in counts.items() if guess == label)
            by_label[label] = {
                "support": support,
                "precision": round(correct / predicted, 3) if predicted else 0,
                "recall": round(correct / support, 3),
                "f1": round(2 * correct / (support + predicted), 3),
            }
        report[axis] = {
            "macro_f1": round(sum(metrics["f1"] for metrics in by_label.values()) / len(labels), 3),
            "by_label": by_label,
            "confusions": {
                f"{actual} -> {guess}": n
                for (actual, guess), n in sorted(counts.items()) if actual != guess
            },
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calls", type=Path, help="UTF-8 CSV with call_id and transcript")
    parser.add_argument("--train", type=Path, default=HERE / "train.csv")
    parser.add_argument("--evaluate", action="store_true", help="Read gold intent and topic labels")
    parser.add_argument("--minimum-margin", type=float, default=0.03)
    args = parser.parse_args()
    calls = read_calls(args.calls)
    if args.evaluate and not calls:
        parser.error("evaluation requires at least one labeled call")
    if args.minimum_margin < 0:
        parser.error("minimum margin must be nonnegative")
    result = summarize_batch(calls, train(read_calls(args.train)), args.minimum_margin)
    if args.evaluate:
        result["evaluation"] = evaluate(calls, result["calls"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
