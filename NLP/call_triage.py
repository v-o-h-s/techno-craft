"""Classify utility call topics with a trained CPU model."""

import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from .batch_analytics import HERE, Classifier, features, read_calls
else:
    from batch_analytics import HERE, Classifier, features, read_calls


def fit_topic(rows):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, make_pipeline

    return make_pipeline(
        FeatureUnion([
            ("characters", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))),
            ("words", TfidfVectorizer(ngram_range=(1, 2), token_pattern=r"(?u)\b\w+\b")),
        ]),
        LogisticRegression(C=4, class_weight="balanced", max_iter=500),
    ).fit([row["transcript"] for row in rows], [row["topic"] for row in rows])


def analyze(calls, topic_model):
    if not calls:
        return []
    texts = [call.get("transcript") or "" for call in calls]
    predicted = topic_model.predict(texts)
    return [
        {
            "call_id": call["call_id"],
            "issue": {"label": str(topic) if text.strip() else "needs_review"},
        }
        for call, text, topic in zip(calls, texts, predicted, strict=True)
    ]


def metrics(actual, predicted):
    from sklearn.metrics import accuracy_score, f1_score

    return {
        "correct": sum(a == b for a, b in zip(actual, predicted, strict=True)),
        "total": len(actual),
        "accuracy": round(accuracy_score(actual, predicted), 3),
        "macro_f1": round(f1_score(actual, predicted, labels=sorted(set(actual)),
                                   average="macro", zero_division=0), 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calls", type=Path, help="JSONL or CSV with call_id and transcript")
    parser.add_argument("--train", type=Path, default=HERE / "train.csv")
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    if args.calls.suffix.casefold() == ".jsonl":
        with args.calls.open(encoding="utf-8-sig") as stream:
            calls = [json.loads(line) for line in stream if line.strip()]
    else:
        calls = read_calls(args.calls)
    if args.evaluate and (not calls or any("topic" not in call for call in calls)):
        parser.error("topic evaluation requires labeled calls with a topic field")
    training = read_calls(args.train)
    predictions = analyze(calls, fit_topic(training))
    result = {
        "calls": predictions,
        "issue_counts": dict(Counter(p["issue"]["label"] for p in predictions)),
    }
    if args.evaluate:
        actual = [call["topic"] for call in calls]
        old = Classifier(training, "topic")
        result["issue_metrics"] = metrics(actual, [p["issue"]["label"] for p in predictions])
        result["prior_issue_baseline"] = metrics(actual, [
            old.predict(set(features(call["transcript"])), 0.03)["label"] for call in calls
        ])
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
