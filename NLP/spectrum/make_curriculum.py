"""Generate independently labeled coordination dialogues from explicit scene facts."""

import argparse
from collections import Counter
from pathlib import Path
import random

from data import read_jsonl, write_jsonl


SCENES = [
    ("the rehearsal", "la répétition", "salle Azur"),
    ("the library visit", "la visite de la bibliothèque", "salle des cartes"),
    ("the painting class", "l'atelier peinture", "atelier Indigo"),
    ("the equipment return", "le retour du matériel", "local des bénévoles"),
    ("the gardening session", "la séance de jardinage", "jardin des Amandiers"),
    ("the tutoring session", "le cours de soutien", "salle Jasmin"),
    ("the choir practice", "la chorale", "salle du balcon"),
    ("the photo workshop", "l'atelier photo", "studio Clair"),
    ("the sports meeting", "la réunion sportive", "salle Atlas"),
    ("the book exchange", "l'échange de livres", "salle Corail"),
]
DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
NOT_STATED = "unknown"


def make_dialogue(event, location, earlier, current, confirmed, callback, format_number):
    if format_number % 2:
        speaker1 = f"سلام، في le message تاع {event} شفت {earlier}، هنا معاكم نفس النهار؟"
        speaker2 = f"والله فالprogramme الجديد راه {current} اللي مكتوب، في {location}."
        follow_up = "تصحّح تبديل النهار؟ نقدر نبرمجي روحي عليه ولا مزال؟"
    else:
        speaker1 = f"salam, 3la {event}, fel message ktebtouli {earlier}. Mazal pareil?"
        speaker2 = f"Le nouveau planning يقول {current}, في {location}."
        follow_up = "d'accord, est-ce que c'est confirmé maintenant?"
    status = (
        "إيه، نأكدلك le créneau الجديد، تقدر تعتمد عليه."
        if confirmed else "مازال ما نقدرش نأكد، راه مجرد créneau مقترح."
    )
    promise = (
        "Je te rappellerai demain."
        if callback else "Tu peux rappeler si tu veux, mais je ne peux pas promettre un appel."
    )
    return [speaker1, speaker2, follow_up, status, promise]


def make_examples(rng, number):
    english_event, event, location = SCENES[number % len(SCENES)]
    earlier, current = rng.sample(DAYS, 2)
    confirmed, callback = rng.choice([True, False]), rng.choice([True, False])
    turns = make_dialogue(event, location, earlier, current, confirmed, callback, number)
    speakers = ("A", "B", "A", "B", "B")
    transcript = "\n".join(f"{speaker}: {text}" for speaker, text in zip(speakers, turns, strict=True))
    accepted, pending, irrelevant = rng.sample(range(10, 99), 3)
    codes = [
        (accepted, "the proposed date was explicitly confirmed"),
        (pending, "the proposed date is still unconfirmed"),
        (irrelevant, "the dialogue gives no proposed date"),
    ]
    rng.shuffle(codes)
    definition = ", ".join(f"D{code} means {meaning}" for code, meaning in codes)
    earlier_key, newer_key, confirmation_key = rng.choice([
        ("from_message", "from_schedule", "confirmed"),
        ("ancienne_date", "nouveau_jour", "valide"),
        ("notice_day", "current_day", "approved"),
    ])
    examples = [
        ("dynamic_schedule", f"Classify this exchange. {definition}. Return the matching code only.",
         f"D{accepted if confirmed else pending}"),
        ("revised_date_schema",
         f"Return only JSON. {earlier_key} is the day in the message, {newer_key} the day in the new schedule, "
         f"and {confirmation_key} a boolean saying whether the agent confirmed that day.",
         {earlier_key: earlier, newer_key: current, confirmation_key: confirmed}),
        ("status_evidence",
         "Return an object with decision and exact_quote. decision is confirmed or pending. "
         "exact_quote is the entire line where B states that decision, without the speaker label.",
         {"decision": "confirmed" if confirmed else "pending", "exact_quote": turns[3]}),
        ("conditional_commitment",
         "L'agent s'engage-t-il personnellement à rappeler ? Retourne une liste contenant "
         "son engagement exact s'il existe. Retourne [] si l'appel est seulement une possibilité.",
         [turns[4]] if callback else []),
        ("source_discrepancy",
         "Compare the two sources of schedule information. Return an array with the weekday "
         "from the message followed by the weekday from the new schedule, in French.",
         [earlier, current]),
        ("unavailable_field",
         "Give the caller's full name. If the name is not stated, return only unknown.",
         NOT_STATED),
        ("attributed_quote",
         "Return JSON with author and line. Take the last turn, preserve the speaker label "
         "in author, and put the exact words without that label in line.",
         {"author": "B", "line": turns[-1]}),
        ("schedule_brief",
         "Summarize the issue in one English sentence with the prior day, proposed day "
         "and whether the proposed day is confirmed. Keep weekday names in French.",
         f"For {english_event}, the message says {earlier} and the schedule says {current}, "
         f"which the agent {'confirms' if confirmed else 'does not confirm'}."),
    ]
    for kind, task, output in examples:
        yield {"conversation_id": f"curriculum-{number}", "split": "train", "kind": kind,
               "source": "independent_coordination_curriculum",
               "input": transcript, "task": task, "output": output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instructions", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scenes", type=int, default=96)
    args = parser.parse_args()
    possible = len(SCENES) * len(DAYS) * (len(DAYS) - 1) * 4
    if not 0 < args.scenes <= possible:
        parser.error(f"Scene count must be between 1 and {possible}")
    rng = random.Random(184485)
    rows = read_jsonl(args.instructions)
    seen = set()
    candidate = 0
    while len(seen) < args.scenes:
        batch = list(make_examples(rng, candidate))
        candidate += 1
        transcript = batch[0]["input"]
        if transcript in seen:
            continue
        seen.add(transcript)
        rows.extend(batch)
    write_jsonl(args.output, rows)
    print(dict(Counter(row["split"] for row in rows)))


if __name__ == "__main__":
    main()
