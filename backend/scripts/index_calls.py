"""Builds assistant embeddings for calls that were analysed before indexing existed.

    uv run python -m scripts.index_calls              # calls with no embeddings yet
    uv run python -m scripts.index_calls --all        # rebuild every call
"""

import argparse

from app.db import get_db
from app.services import indexer


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="rebuild calls that already have embeddings")
    args = ap.parse_args()

    db = get_db()
    ids = [r["id"] for r in db.table("calls").select("id").eq("status", "done").order("created_at").limit(10000).execute().data]
    if not args.all:
        done: set[str] = set()
        for i in range(0, len(ids), 200):
            rows = db.table("call_embeddings").select("call_id").in_("call_id", ids[i : i + 200]).eq("kind", "summary").execute().data
            done.update(r["call_id"] for r in rows)
        ids = [i for i in ids if i not in done]

    total = 0
    for n, call_id in enumerate(ids, 1):
        total += indexer.index_call(call_id)
        if n % 20 == 0 or n == len(ids):
            print(f"{n}/{len(ids)} calls, {total} chunks")
    print(f"Indexed {len(ids)} calls into {total} chunks.")


if __name__ == "__main__":
    main()
