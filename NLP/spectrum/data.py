"""Build reproducible Spectrum instruction rows from annotated conversations."""

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import re


HERE = Path(__file__).resolve().parent
TOPICS = {
    "outage": "interruption de l'électricité",
    "billing": "facture, paiement ou remboursement",
    "meter": "lecture ou défaut d'un compteur",
    "connection": "nouveau raccordement ou abonnement",
    "gas": "pression ou interruption du gaz",
    "safety": "danger signalé, comme un fil tombé ou une odeur de gaz",
    "other": "autre sujet administratif",
}
EVERYDAY_TOPICS = {
    "event": "organisation d'une activité ou d'un événement collectif",
    "learning": "inscription, cours, formation ou apprentissage",
    "library": "emprunt, réservation ou retour de documents",
    "equipment": "prêt, retour ou vérification de matériel",
    "community": "entraide, bénévolat ou coordination d'une association",
    "recreation": "sport, loisir ou pratique artistique",
    "unknown": "raison indéterminable à partir de la conversation",
}
INDEXED_SPAN_TASK = (
    "Return only a JSON array of {speaker,end} objects in order. "
    "For end, copy the displayed index of the last word of that turn. "
    "Use 1 for the first speaker and null whenever attribution is unclear. "
    "Cover the full transcript without gaps."
)


def indexed_transcript(text):
    words = " ".join(f"[{index}]{word}" for index, word in enumerate(text.split(), start=1))
    return {"transcript": text, "indexed_words": words}


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def write_jsonl(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def reconstruct_spans(text, spans):
    """Decode exclusive word offsets, preserving every character of the input."""
    if not isinstance(spans, list):
        raise ValueError("Expected a list of speaker spans")
    starts = [match.start() for match in re.finditer(r"\S+", text)]
    if not starts:
        if not spans and not text:
            return []
        raise ValueError("Nonempty spans require words")
    if not spans:
        raise ValueError("Expected a list of speaker spans")
    turns = []
    previous_end = 0
    for span in spans:
        if not isinstance(span, dict) or "speaker" not in span or "end" not in span:
            raise ValueError("Invalid speaker span")
        speaker, end = span.get("speaker"), span.get("end")
        if (speaker is not None and (type(speaker) is not int or speaker < 1)
                or type(end) is not int or not previous_end < end <= len(starts)):
            raise ValueError("Invalid speaker or word offset")
        left = starts[previous_end] if previous_end else 0
        right = starts[end] if end < len(starts) else len(text)
        turns.append({"speaker": speaker, "text": text[left:right]})
        previous_end = end
    if previous_end != len(starts):
        raise ValueError("Spans must cover the entire transcript")
    return turns


def align_dialogue(text, turns):
    """Align generated turn text to the source and reject changes to its words."""
    if not isinstance(turns, list):
        raise ValueError("Expected a list of dialogue turns")
    words = text.split()
    spans = []
    end = 0
    for turn in turns:
        if not isinstance(turn, dict) or "speaker" not in turn or not isinstance(turn.get("text"), str):
            raise ValueError("Invalid dialogue turn")
        fragment = turn["text"].split()
        next_end = end + len(fragment)
        if not fragment or fragment != words[end:next_end]:
            raise ValueError("Dialogue changes or reorders the transcript")
        spans.append({"speaker": turn["speaker"], "end": next_end})
        end = next_end
    return spans, reconstruct_spans(text, spans)


def make_examples(call, indexed_spans=False):
    rng = random.Random(call["id"])
    turns = call["turns"]
    original = " ".join(turn["text"] for turn in turns)
    noisy_turns = [
        {**turn, "text": re.sub(r"[؟?!]|(?<!\d)[،.,](?!\d)", "", turn["text"]).casefold()}
        for turn in turns
    ]
    noisy = " ".join(turn["text"] for turn in noisy_turns)
    spans = []
    end = 0
    for turn in noisy_turns:
        end += len(turn["text"].split())
        spans.append({"speaker": turn["speaker"], "end": end})
    if "asr_transcript" in call:
        noisy = call["asr_transcript"]
        spans = call["asr_spans"]
        noisy_turns = reconstruct_spans(noisy, spans)
    assert "".join(turn["text"] for turn in reconstruct_spans(noisy, spans)) == noisy
    category_definitions = TOPICS
    if call.get("taxonomy") == "everyday":
        category_definitions = EVERYDAY_TOPICS
    elif "country" in call:
        category_definitions = {**TOPICS, "unknown": "raison indéterminable à partir de l'appel"}
    candidates = [call["topic"], *rng.sample(
        sorted(set(category_definitions) - {call["topic"]}), rng.randint(2, 6)
    )]
    rng.shuffle(candidates)
    labels = rng.sample(range(10, 100), len(candidates))
    codes = dict(zip(candidates, [f"{'Z' if call['split'] == 'test' else 'C'}{i}" for i in labels]))
    options = "; ".join(f"{codes[topic]} = {category_definitions[topic]}" for topic in candidates)
    classify = rng.choice([
        "Retourne seulement le code correspondant à la raison de l'appel.",
        "اختار التصنيف الأنسب وأجب بالكود فقط.",
        "Match the call to one definition. Output only the code.",
    ])
    schema = "issue_code" if call["split"] == "test" else rng.choice(["sujet", "motif", "rubrique"])
    callback_key = "prior_report" if call["split"] == "test" else "rappel"
    intent_labels = "شكوى, سؤال, طلب, متابعة ou other" if "country" in call else "شكوى, سؤال, طلب ou متابعة"
    promise = [] if call["promise"] == "unknown" else [call["promise"]]
    examples = [
        ("topic", noisy, f"{classify} {options}", codes[call["topic"]]),
        ("intent", original,
         f"Quel est le but principal de l'appel ? Réponds seulement par {intent_labels}.",
         call["intent"]),
        ("dialogue", noisy,
         "Reconstitue les tours dans l'ordre en JSON [{speaker,text}]. Utilise 1 pour le premier locuteur et null si incertain. Garde exactement les mots.",
         noisy_turns),
        ("spans", noisy,
         "Segment the conversation in JSON [{speaker,end}]. end is the exclusive cumulative whitespace-word count. Start speaker IDs at 1. Use null if uncertain.",
         spans),
        ("summary", noisy, "لخّص المشكل الرئيسي في جملة عربية واحدة بلا إضافة تفاصيل.", call["summary"]),
        ("promise", original,
         "Retourne un tableau JSON des promesses explicites de l'agent, avec ses mots exacts. Si aucune, [].",
         promise),
        ("action_items", original,
         "List explicit future actions promised by the agent as JSON [{owner,action}]. owner is agent. Use the original quote as action.",
         [{"owner": "agent", "action": action} for action in promise]),
        ("evidence", original,
         "Copie exactement le premier tour de parole et retourne-le comme texte brut.",
         turns[0]["text"]),
        ("schema", noisy,
         f"Retourne seulement un objet JSON avec les clés {schema} et {callback_key}. {schema} contient le code parmi {options}. {callback_key} est vrai si le client appelle au sujet d'un dossier déjà signalé.",
         {schema: codes[call["topic"]], callback_key: call["intent"] == "متابعة"}),
        ("unknown", original,
         "Indique le numéro de téléphone du client, ou uniquement unknown si aucun numéro de téléphone n'est indiqué.",
         "unknown"),
    ]
    if indexed_spans:
        examples.append(("indexed_spans", indexed_transcript(noisy), INDEXED_SPAN_TASK, spans))
    if call["split"] == "test":
        choices = [
            ("K73", "L'agent s'engage explicitement à faire une action après le tour"),
            ("K19", "Aucune action future de l'agent n'est promise dans le texte"),
        ]
        rng.shuffle(choices)
        examples.append((
            "unseen_category", original,
            "Return only the code whose definition applies. "
            + " / ".join(f"{code}: {definition}" for code, definition in choices),
            "K73" if promise else "K19",
        ))
    for kind, annotation in call.get("annotations", {}).items():
        annotation_input = annotation.get("input", original)
        output = annotation["output"]
        if isinstance(annotation_input, str) and isinstance(output, dict):
            for key, value in output.items():
                if key == "commitment" or key == "quote" or key.endswith("_quote"):
                    if value is not None and (not isinstance(value, str) or value not in annotation_input):
                        raise ValueError(f"Annotation quote lacks source text: {call['id']} / {key}")
        examples.append((kind, annotation_input, annotation["task"], output))
    for kind, input_data, task, output in examples:
        row = {
            "conversation_id": call["id"], "split": call["split"], "kind": kind,
            "source": call["source"], "input": input_data, "task": task, "output": output,
        }
        if kind == "topic":
            row["categories"] = {code: topic for topic, code in codes.items()}
        for key in ("country", "scenario_family", "source_url"):
            if key in call:
                row[key] = call[key]
        yield row


def build(sources, target, indexed_spans=False):
    calls = [call for source in sources for call in read_jsonl(source)]
    ids, transcripts = set(), set()
    group_splits = {}
    for call in calls:
        if not call["turns"] or any(
            not turn["text"].strip()
            or (turn["speaker"] is not None and (type(turn["speaker"]) is not int or turn["speaker"] < 1))
            for turn in call["turns"]
        ):
            raise ValueError(f"Invalid ground-truth turns: {call['id']}")
        if call["promise"] != "unknown" and not any(
            turn["speaker"] == 2 and call["promise"] in turn["text"] for turn in call["turns"]
        ):
            raise ValueError(f"Agent commitment lacks a source quote: {call['id']}")
        transcript = " ".join(turn["text"] for turn in call["turns"])
        normalized = " ".join(re.findall(r"\w+", transcript.casefold()))
        if not normalized or call["id"] in ids or normalized in transcripts:
            raise ValueError(f"Duplicate or empty conversation: {call['id']}")
        if call["split"] not in {"train", "validation", "test"}:
            raise ValueError(f"Unknown split: {call['split']}")
        groups = [("speaker", speaker) for speaker in call.get("speaker_ids", [])]
        if call.get("scenario_family"):
            groups.append(("scenario", call["scenario_family"]))
        for group in groups:
            if group_splits.setdefault(group, call["split"]) != call["split"]:
                raise ValueError(f"Group {group!r} crosses dataset splits")
        ids.add(call["id"])
        transcripts.add(normalized)
    rows = [row for call in calls for row in make_examples(call, indexed_spans)]
    write_jsonl(target, rows)
    print(dict(Counter(row["split"] for row in rows)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--source", type=Path, action="append")
    parser.add_argument("--indexed-spans", action="store_true")
    args = parser.parse_args()
    build(args.source or [HERE / "conversations.jsonl"], args.target, args.indexed_spans)
