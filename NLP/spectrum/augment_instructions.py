"""Derive independent structured-output and evidence tasks from known turns."""

import argparse
from collections import Counter
from pathlib import Path
import random
import re

from data import read_jsonl, write_jsonl


def variants(call):
    rng = random.Random(f"spectrum-structure-v1:{call['id']}")
    turns = call["turns"]
    dialogue = " ".join(turn["text"] for turn in turns)
    first = rng.randrange(len(turns))
    last = rng.randrange(first, len(turns))
    window = turns[first:last + 1]
    actor, quote = rng.choice([
        ("speaker", "verbatim"), ("locuteur", "citation"), ("participant", "source_text"),
    ])
    group = rng.choice(["items", "extraits", "exchanges"])
    fields = {
        "start": first + 1,
        "finish": last + 1,
        group: [{actor: turn["speaker"], quote: turn["text"]} for turn in window],
    }
    # This task supplies indexed evidence so the labels come from the source.
    numbered = "\n".join(f"{i}. {turn['speaker']}: {turn['text']}"
                         for i, turn in enumerate(turns, start=1))
    yield "window_schema", numbered, (
        f"Extract entries {first + 1} through {last + 1}, inclusive. Output only a JSON object "
        f"with keys start, finish and {group}. Put the requested inclusive indexes in start and finish. "
        f"Each item in {group} uses {actor} for the numeric source speaker ID "
        f"(null where unknown) and {quote} for the exact text without its number or speaker prefix."
    ), fields

    promise = call["promise"] if call["promise"] != "unknown" else None
    action_key, evidence_key = rng.choice([
        ("engagement", "extrait"), ("promised", "quote"), ("has_commitment", "verbatim"),
    ])
    yield "commitment_schema", dialogue, (
        f"Réponds en JSON avec les clés {action_key} et {evidence_key}. "
        f"{action_key} est vrai uniquement si l'interlocuteur chargé du service promet une action future. "
        f"Dans {evidence_key}, donne ses mots exacts ou null s'il n'y a pas d'engagement explicite."
    ), {action_key: promise is not None, evidence_key: promise}

    text_key, number_key = rng.choice([
        ("anchor_text", "word_count"), ("citation", "mots"), ("line", "tokens_by_space"),
    ])
    excerpt = turns[first]["text"]
    yield "copy_and_count", numbered, (
        f"Copy the text of entry {first + 1} exactly, excluding its number and speaker prefix. "
        f"Use JSON with {text_key} for the copied text and {number_key} for the number of "
        "whitespace-separated words in that text."
    ), {text_key: excerpt, number_key: len(excerpt.split())}


def public_repairs(documents):
    for source in documents:
        excerpt = " ".join(source["input"].split()[:35])
        eligible = list(re.finditer(r"[^\W\d_]{7,}", excerpt))
        if len(eligible) < 2:
            continue
        rng = random.Random(f"spacing:{source['conversation_id']}")
        cuts = [
            match.start() + rng.randint(3, len(match.group()) - 3)
            for match in rng.sample(eligible, 2)
        ]
        corrupted = excerpt
        for cut in sorted(cuts, reverse=True):
            corrupted = corrupted[:cut] + " " + corrupted[cut:]
        task = rng.choice([
            "Rejoin the two words the recognizer split. Return the corrected text. Preserve the language and original wording.",
            "Répare uniquement les deux mots coupés par un espace. Rends le texte complet en gardant la langue et les mots d'origine.",
            "أصلح الكلمتين اللتين فصلهما فراغ بالخطأ. أعد النص كاملا وحافظ على لغته وكلماته.",
        ])
        yield {**source, "kind": "public_spacing_repair", "input": corrupted,
               "task": task, "output": excerpt}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instructions", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path, action="append", required=True)
    parser.add_argument("--public-annotations", type=Path)
    parser.add_argument("--public-repairs", action="store_true")
    args = parser.parse_args()
    rows = read_jsonl(args.instructions)
    splits = {row["conversation_id"]: row["split"] for row in rows}
    for source in args.source:
        for call in read_jsonl(source):
            if splits.get(call["id"]) != call["split"]:
                raise ValueError(f"Source partition mismatch for {call['id']}")
            if call["split"] != "train":
                continue
            for kind, source_text, task, output in variants(call):
                rows.append({
                    "conversation_id": call["id"], "split": "train", "kind": kind,
                    "source": call["source"], "input": source_text, "task": task, "output": output,
                })
    if args.public_annotations or args.public_repairs:
        documents = {}
        for row in rows:
            if row["kind"] != "language_rehearsal" or row["split"] != "train":
                continue
            prefix = row["conversation_id"].removeprefix("darja-")[:12]
            if prefix in documents:
                raise ValueError(f"Duplicate public document prefix: {prefix}")
            documents[prefix] = row
        if args.public_annotations:
            for annotation in read_jsonl(args.public_annotations):
                source = documents[annotation["document"]]
                rows.append({
                    **source, "kind": "public_darja_semantics",
                    "input": f"{source['input']} {source['output']}",
                    "task": annotation["task"], "output": annotation["output"],
                })
        if args.public_repairs:
            rows.extend(public_repairs(documents.values()))
    write_jsonl(args.output, rows)
    print(dict(Counter(row["split"] for row in rows)))


if __name__ == "__main__":
    main()
