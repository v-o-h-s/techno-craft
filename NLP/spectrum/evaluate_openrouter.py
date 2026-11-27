"""Evaluate an OpenRouter model with the Spectrum exact-match scorer."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from hashlib import sha256
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from data import read_jsonl
from evaluate import score
from run import render


class OpenRouter:
    parameter_count = None

    def __init__(self, key, model):
        self.key = key
        self.model = model
        self.providers = set()

    def request(self, path, payload=None):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            "https://openrouter.ai/api/v1/" + path,
            data=body,
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
        )
        for attempt in range(4):
            try:
                with urlopen(request, timeout=90) as response:
                    return json.load(response)
            except HTTPError as exc:
                if exc.code not in (429, 502, 503, 504) or attempt == 3:
                    raise RuntimeError(f"OpenRouter {path} returned HTTP {exc.code}.") from None
            except (URLError, TimeoutError):
                if attempt == 3:
                    raise RuntimeError(f"Could not reach OpenRouter {path}.") from None
            time.sleep(2 ** attempt)

    def process_batch(self, prompts, max_new_tokens):
        def generate(pair):
            input_data, task = pair
            result = self.request("chat/completions", {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": "Follow the task using only the supplied input. Respect the requested output format."},
                    {"role": "user", "content": f"Task:\n{task}\n\nInput:\n{render(input_data)}"},
                ],
                "temperature": 0,
                "max_tokens": max_new_tokens,
                "reasoning": {"enabled": False},
                "provider": {"data_collection": "deny"},
            })
            choices = result.get("choices") or []
            if not choices or choices[0].get("error") or choices[0].get("finish_reason") == "error":
                raise RuntimeError("OpenRouter returned an inference error.")
            content = choices[0]["message"]["content"]
            return content or "", result.get("provider")

        with ThreadPoolExecutor(max_workers=len(prompts)) as pool:
            responses = list(pool.map(generate, prompts))
        self.providers.update(provider for _, provider in responses if provider)
        return [response for response, _ in responses]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("predictions", nargs="?", type=Path)
    parser.add_argument("--model", default="google/gemma-4-26b-a4b-it")
    parser.add_argument("--check-key", action="store_true")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    args = parser.parse_args()
    if not args.check_key and (args.input is None or args.predictions is None):
        parser.error("provide input and predictions paths, or use --check-key")
    client = OpenRouter(os.environ.get("OPENROUTER_API_KEY") or getpass("OpenRouter key: "), args.model)
    try:
        client.request("key")
        print("OpenRouter accepted the key.", flush=True)
        if args.check_key:
            return
        rows = read_jsonl(args.input)
        result = score(client, rows, args.predictions, args.batch_size, args.max_new_tokens)
    except RuntimeError as exc:
        parser.exit(1, f"{exc}\n")
    result.update(model=args.model, providers=sorted(client.providers), reasoning_requested=False,
                  max_new_tokens=args.max_new_tokens, input_sha256=sha256(args.input.read_bytes()).hexdigest())
    with args.predictions.with_suffix(".summary.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
