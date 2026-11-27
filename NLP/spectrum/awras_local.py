"""Run text instructions on a local Awras GGUF using the Gemma turn format."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import ProxyHandler, Request, build_opener

from data import read_jsonl
from evaluate import exact_match
from run import render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requests", type=Path, help="UTF-8 JSONL with input and task strings")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-new-tokens", type=int, default=48)
    parser.add_argument("--gpu-layers", type=int, default=0)
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    for path in (args.model, args.runner):
        if not path.is_file():
            parser.error(f"File does not exist: {path}")
    if args.max_new_tokens < 1 or args.parallel < 1:
        parser.error("Token budget and parallel request count must be positive")
    rows = read_jsonl(args.requests)
    if not rows or any(
        not isinstance(row, dict) or "input" not in row
        or not isinstance(row.get("task"), str) or not row["task"].strip()
        for row in rows
    ):
        parser.error("Each request must contain input and a nonempty task string")
    if args.evaluate and any("output" not in row for row in rows):
        parser.error("Evaluation requires a reference output for every request")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    opener = build_opener(ProxyHandler({}))

    def request(path, payload=None, timeout=120):
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = Request(f"http://127.0.0.1:{port}{path}", data=body,
                      headers={"Content-Type": "application/json"})
        with opener.open(req, timeout=timeout) as reply:
            return json.load(reply)

    def generate(item):
        index, row = item
        text = f"المكالمة:\n{render(row['input'])}\n\nالسؤال: {row['task']}"
        # Keep protocol delimiters out of caller-supplied text.
        for marker in ("<bos>", "<eos>", "<start_of_turn>", "<end_of_turn>"):
            text = text.replace(marker, marker.replace("<", "＜"))
        prompt = f"<bos><start_of_turn>user\n{text}<end_of_turn>\n<start_of_turn>model\n"
        tokens = request("/tokenize", {"content": prompt, "add_special": False,
                                       "parse_special": True})["tokens"]
        if len(tokens) + args.max_new_tokens > 2048:
            raise ValueError(f"Request {index} exceeds the local context budget")
        result = request("/completion", {
            "prompt": tokens, "n_predict": args.max_new_tokens, "temperature": 0,
            "stop": ["<end_of_turn>", "<start_of_turn>", "<|im_end|>", "<|im_start|>"],
        })
        return index, row, {
            "call_id": row.get("call_id", index),
            "response": result["content"].strip(),
            "stop_type": result["stop_type"],
        }

    log_path = args.output.with_suffix(".server.log")
    with log_path.open("wb") as log:
        runner = subprocess.Popen(
            [str(args.runner.resolve()), "-m", str(args.model.resolve()),
             "--host", "127.0.0.1", "--port", str(port), "--offline", "--no-webui",
             "-ngl", str(args.gpu_layers), "-c", str(2048 * args.parallel),
             "-np", str(args.parallel), "-t", "6"],
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(60):
                if runner.poll() is not None:
                    raise RuntimeError(f"llama.cpp exited. See {log_path}")
                try:
                    if request("/health", timeout=2)["status"] == "ok":
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError(f"llama.cpp did not start. See {log_path}")

            totals, correct, stopping = Counter(), Counter(), Counter()
            started = time.perf_counter()
            with args.output.open("x", encoding="utf-8") as output, ThreadPoolExecutor(args.parallel) as pool:
                for index, row, record in pool.map(generate, enumerate(rows, 1)):
                    if args.evaluate:
                        group = row.get("capability", row.get("kind", "unknown"))
                        record["capability"] = group
                        record["exact"] = exact_match(record["response"], row["output"])
                        totals[group] += 1
                        correct[group] += record["exact"]
                        stopping[record["stop_type"]] += 1
                    output.write(json.dumps(record, ensure_ascii=False) + "\n")
                    output.flush()
                    if args.evaluate and (index % 8 == 0 or index == len(rows)):
                        print(f"Scored {index}/{len(rows)}", flush=True)
            if args.evaluate:
                groups = {key: {"correct": correct[key], "total": totals[key]} for key in sorted(totals)}
                ner = ("02_ner_extraction", "03_ner_extraction")
                if all(key in totals for key in ner):
                    groups["ner_extraction_combined"] = {
                        "correct": sum(correct[key] for key in ner),
                        "total": sum(totals[key] for key in ner),
                    }
                summary = {
                    "model": args.model.name,
                    "rows": len(rows),
                    "correct": sum(correct.values()),
                    "groups": groups,
                    "stop_types": dict(stopping),
                    "seconds": round(time.perf_counter() - started, 2),
                    "input_sha256": sha256(args.requests.read_bytes()).hexdigest(),
                    "max_new_tokens": args.max_new_tokens,
                    "gpu_layers": args.gpu_layers,
                    "parallel": args.parallel,
                }
                with args.output.with_suffix(".summary.json").open("x", encoding="utf-8") as stream:
                    json.dump(summary, stream, indent=2)
                print(json.dumps(summary, indent=2))
        finally:
            runner.terminate()
            runner.wait(timeout=10)


if __name__ == "__main__":
    main()
