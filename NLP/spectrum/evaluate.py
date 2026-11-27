"""Score frozen Spectrum checkpoints without using test answers in generation."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import log
from pathlib import Path
import re
from time import perf_counter

from data import read_jsonl
from run import DEFAULT_MODEL, Spectrum, render


def exact_match(prediction, reference):
    prediction = prediction.strip()
    if isinstance(reference, str):
        return prediction == reference.strip()
    try:
        parsed = json.loads(prediction)
    except json.JSONDecodeError:
        return False
    return json.dumps(parsed, sort_keys=True) == json.dumps(reference, sort_keys=True)


class Demonstrations:
    """Select one example from the independent training partition by instruction text."""

    def __init__(self, rows):
        if any("capability" in row for row in rows):
            raise ValueError("Evaluation rows cannot be used as demonstrations")
        self.examples = [
            (self.terms(row["task"]), row) for row in rows
            if row["split"] == "train" and len(render(row["input"]).split()) <= 90
        ]
        if not self.examples:
            raise ValueError("No eligible training demonstrations")
        frequencies = Counter(term for terms, _ in self.examples for term in terms)
        self.weights = {term: log((1 + len(self.examples)) / (1 + count))
                        for term, count in frequencies.items()}

    @staticmethod
    def terms(text):
        return set(re.findall(r"[^\W_]+", text.casefold()))

    def prompt(self, task):
        terms = self.terms(task)

        def relevance(entry):
            tokens, _ = entry
            return sum(self.weights[word] for word in sorted(terms & tokens)) / max(1, len(tokens))**0.5

        closest = max(self.examples, key=relevance)
        if relevance(closest) == 0:
            return task
        example = closest[1]
        return (
            "Here is a separate example of an instruction and its answer. "
            "Use it to understand the format. The real task is after END EXAMPLE.\n"
            f"EXAMPLE TASK: {example['task']}\n"
            f"EXAMPLE INPUT: {render(example['input'])}\n"
            f"EXAMPLE ANSWER: {render(example['output'])}\n"
            f"END EXAMPLE\n\nACTUAL TASK: {task}"
        )


def score(model, rows, path, batch_size, max_new_tokens, demonstrations=None):
    totals, correct = Counter(), Counter()
    if not rows:
        raise ValueError("No evaluation rows")
    if batch_size < 1 or max_new_tokens < 1:
        raise ValueError("Batch size and generation budget must be positive")
    started = perf_counter()
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for start in range(0, len(rows), batch_size):
            batch = rows[start:start + batch_size]
            prompts = [
                (row["input"], demonstrations.prompt(row["task"]) if demonstrations else row["task"])
                for row in batch
            ]
            responses = model.process_batch(
                prompts, max_new_tokens
            )
            for row, prediction in zip(batch, responses, strict=True):
                name = row.get("capability", row.get("kind"))
                passed = exact_match(prediction, row["output"])
                totals[name] += 1
                correct[name] += passed
                stream.write(json.dumps(
                    {**row, "prediction": prediction, "exact": passed}, ensure_ascii=False
                ) + "\n")
            stream.flush()
            print(f"Scored {min(start + len(batch), len(rows))}/{len(rows)}", flush=True)
    groups = {name: {"correct": correct[name], "total": total}
              for name, total in sorted(totals.items())}
    # The supplied set contains two numeric prefixes for the same NER capability.
    if "02_ner_extraction" in totals and "03_ner_extraction" in totals:
        names = ("02_ner_extraction", "03_ner_extraction")
        groups["ner_extraction_combined"] = {
            "correct": sum(correct[name] for name in names),
            "total": sum(totals[name] for name in names),
        }
    return {"parameters": model.parameter_count, "rows": len(rows), "correct": sum(correct.values()),
            "seconds": round(perf_counter() - started, 2), "groups": groups}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--split")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--demonstrations", type=Path, help="Optional independent training export")
    args = parser.parse_args()
    rows = read_jsonl(args.input)
    if args.split:
        rows = [row for row in rows if row.get("split") == args.split]
    model = Spectrum(args.model, adapter=args.adapter)
    demonstrations = Demonstrations(read_jsonl(args.demonstrations)) if args.demonstrations else None
    result = score(model, rows, args.predictions, args.batch_size, args.max_new_tokens, demonstrations)
    result["input_sha256"] = sha256(args.input.read_bytes()).hexdigest()
    result["model"] = args.model
    result["batch_size"] = args.batch_size
    result["max_new_tokens"] = args.max_new_tokens
    if args.demonstrations:
        result["demonstrations_sha256"] = sha256(args.demonstrations.read_bytes()).hexdigest()
    if args.adapter:
        weights = args.adapter / "adapter_model.safetensors"
        if weights.is_file():
            result["adapter_sha256"] = sha256(weights.read_bytes()).hexdigest()
    summary = args.predictions.with_suffix(".summary.json")
    with summary.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
