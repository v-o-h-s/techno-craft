"""Run local Spectrum inference, benchmarks, and response-only LoRA training."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from time import perf_counter

if __package__:
    from .data import INDEXED_SPAN_TASK, align_dialogue, indexed_transcript, read_jsonl, reconstruct_spans, write_jsonl
else:
    from data import INDEXED_SPAN_TASK, align_dialogue, indexed_transcript, read_jsonl, reconstruct_spans, write_jsonl


DEFAULT_MODEL = "Qwen/Qwen3.5-0.8B"
PARAMETER_LIMIT = 1_700_000_000


def render(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class Spectrum:
    def __init__(self, model_name=DEFAULT_MODEL, device="cuda", adapter=None, offline=True):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.device = torch.device(device)
        if self.device.type == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA is unavailable. Check the PyTorch build or pass --device cpu.")
        dtype = torch.float32
        if self.device.type == "cuda":
            dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=offline)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_name, dtype=dtype, local_files_only=offline
        ).to(self.device)
        if adapter:
            from peft import PeftModel

            self.model = PeftModel.from_pretrained(self.model, adapter)
        self.check_size()
        self.model.eval()

    def check_size(self):
        self.parameter_count = sum(p.numel() for p in self.model.parameters())
        if self.parameter_count > PARAMETER_LIMIT:
            raise ValueError(f"{self.parameter_count:,} parameters exceed the project limit")

    def prompt_ids(self, input_data, task):
        instruction = "Follow the task using only the supplied input. Respect the requested output format."
        request = f"Task:\n{task}\n\nInput:\n{render(input_data)}"
        messages = [
            {"role": "system", "content": instruction},
            {"role": "user", "content": request},
        ]
        if self.model.config.model_type in {"gemma", "gemma2", "gemma3", "gemma3_text"}:
            messages = [{"role": "user", "content": f"{instruction}\n\n{request}"}]
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        return self.tokenizer.encode(prompt, add_special_tokens=False)

    def process(self, input_data, task, max_new_tokens=192, *, choices=None):
        ids = self.torch.tensor([self.prompt_ids(input_data, task)], device=self.device)
        constraints = {}
        if choices is not None:
            if not choices or any(not isinstance(choice, str) or not choice.strip() for choice in choices):
                raise ValueError("Choices must be nonempty strings")
            suffixes = [
                self.tokenizer.encode(choice, add_special_tokens=False) + [self.tokenizer.eos_token_id]
                for choice in choices
            ]
            if max(map(len, suffixes)) > max_new_tokens:
                raise ValueError("Generation budget is shorter than an allowed choice")

            def allowed_tokens(_, tokens):
                prefix = tokens[ids.shape[1]:].tolist()
                return sorted({suffix[len(prefix)] for suffix in suffixes
                               if len(suffix) > len(prefix) and suffix[:len(prefix)] == prefix})

            constraints["prefix_allowed_tokens_fn"] = allowed_tokens
        with self.torch.inference_mode():
            result = self.model.generate(
                ids, attention_mask=self.torch.ones_like(ids),
                max_new_tokens=max_new_tokens, do_sample=False,
                pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
                **constraints,
            )
        return self.tokenizer.decode(result[0, ids.shape[1]:], skip_special_tokens=True).strip()

    def process_batch(self, prompts, max_new_tokens=256):
        """Generate independent greedy responses for a batch of task/input pairs."""
        sequences = [self.prompt_ids(input_data, task) for input_data, task in prompts]
        width = max(map(len, sequences))
        pad = self.tokenizer.pad_token_id
        if pad is None:
            pad = self.tokenizer.eos_token_id
        ids = self.torch.tensor(
            [[pad] * (width - len(seq)) + seq for seq in sequences], device=self.device
        )
        masks = self.torch.tensor(
            [[0] * (width - len(seq)) + [1] * len(seq) for seq in sequences], device=self.device
        )
        with self.torch.inference_mode():
            output = self.model.generate(
                ids, attention_mask=masks, max_new_tokens=max_new_tokens,
                do_sample=False, pad_token_id=pad,
            )
        return [value.strip() for value in self.tokenizer.batch_decode(
            output[:, width:], skip_special_tokens=True
        )]

    def reconstruct(self, transcript, *, acoustic_spans=None, max_new_tokens=192):
        """Return ordered, source-preserving turns or a single unattributed turn."""
        if acoustic_spans is not None:
            return reconstruct_spans(transcript, acoustic_spans)
        if not transcript.strip():
            return [{"speaker": None, "text": transcript}] if transcript else []
        response = self.process(indexed_transcript(transcript), INDEXED_SPAN_TASK, max_new_tokens)
        try:
            return reconstruct_spans(transcript, json.loads(response))
        except ValueError:
            return [{"speaker": None, "text": transcript}]


def evaluate_row(row, response):
    output = row["output"]
    parsed = response
    if not isinstance(output, str):
        try:
            parsed = json.loads(response)
        except json.JSONDecodeError:
            parsed = None
    result = {"exact": parsed == output}
    if not isinstance(output, str):
        result["json_type_valid"] = type(parsed) is type(output)
    if row["kind"] == "schema":
        result["schema_valid"] = (
            isinstance(parsed, dict) and parsed.keys() == output.keys()
            and all(type(parsed[key]) is type(value) for key, value in output.items())
        )
    if row["kind"] in {"spans", "dialogue", "indexed_spans"}:
        source = row["input"]["transcript"] if row["kind"] == "indexed_spans" else row["input"]
        try:
            if row["kind"] == "dialogue":
                predicted_spans, turns = align_dialogue(source, parsed)
                expected_spans, _ = align_dialogue(source, output)
            else:
                predicted_spans, expected_spans = parsed, output
                turns = reconstruct_spans(source, predicted_spans)
        except ValueError:
            result["text_preserved"] = False
        else:
            result["text_preserved"] = "".join(turn["text"] for turn in turns) == source
        if result["text_preserved"]:
            predicted = {span["end"] for span in predicted_spans[:-1]}
            expected = {span["end"] for span in expected_spans[:-1]}
            result["boundary_f1"] = (
                2 * len(predicted & expected) / (len(predicted) + len(expected))
                if predicted or expected else 1.0
            )
            result["speaker_accuracy"] = speaker_accuracy(predicted_spans, expected_spans)
        else:
            result["boundary_f1"] = 0.0
            result["speaker_accuracy"] = 0.0
    return result


def speaker_accuracy(predicted, gold):
    def expand(spans):
        previous = 0
        for span in spans:
            yield from [span["speaker"]] * (span["end"] - previous)
            previous = span["end"]

    pairs = Counter(zip(expand(predicted), expand(gold)))
    pred_ids = {a for a, _ in pairs if a is not None}
    gold_ids = sorted({b for _, b in pairs if b is not None})
    # Each mask tracks which reference speakers are matched one-to-one.
    scores = {0: 0}
    for speaker in pred_ids:
        updated = scores.copy()
        for mask, score in scores.items():
            for index, reference in enumerate(gold_ids):
                bit = 1 << index
                overlap = pairs[speaker, reference]
                if overlap and not mask & bit:
                    updated[mask | bit] = max(updated.get(mask | bit, 0), score + overlap)
        scores = updated
    total = sum(pairs.values())
    return (max(scores.values()) + pairs[None, None]) / total if total else 1.0


def benchmark(spectrum, rows, prediction_path, max_new_tokens):
    if not rows:
        raise ValueError("No matching evaluation rows")
    predictions = []
    groups = defaultdict(lambda: defaultdict(list))
    classifications = defaultdict(Counter)
    torch = spectrum.torch
    if spectrum.device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()
    for row in rows:
        started = perf_counter()
        response = spectrum.process(row["input"], row["task"], max_new_tokens)
        metrics = {"latency_s": perf_counter() - started, **evaluate_row(row, response)}
        if row["kind"] in {"topic", "intent"}:
            codes = row.get("categories")
            actual = codes[row["output"]] if codes else row["output"]
            guess = codes.get(response, "__invalid__") if codes else response
            classifications[row["kind"]][actual, guess] += 1
        predictions.append({**row, "prediction": response, "metrics": metrics})
        for name, value in metrics.items():
            groups[row["kind"]][name].append(value)
    write_jsonl(prediction_path, predictions)
    metrics_by_task = {
        kind: {k: round(sum(v) / len(v), 4) for k, v in metrics.items()}
        for kind, metrics in groups.items()
    }
    for kind, counts in classifications.items():
        labels = {actual for actual, _ in counts}
        scores = []
        for label in labels:
            relevant = sum(n for (actual, guess), n in counts.items() if actual == label or guess == label)
            scores.append(2 * counts[label, label] / (relevant + counts[label, label]))
        metrics_by_task[kind]["macro_f1"] = round(sum(scores) / len(scores), 4)
    print(json.dumps({
        "parameters": spectrum.parameter_count,
        "peak_cuda_mib": round(torch.cuda.max_memory_allocated() / 2**20, 2) if spectrum.device.type == "cuda" else None,
        "rows": len(rows),
        "tasks": metrics_by_task,
    }, indent=2))


def compact_response_labels(batch):
    """Skip vocabulary projection at positions ignored by the causal loss."""
    labels = batch["labels"]
    shifted = labels.new_full(labels.shape, -100)
    shifted[:, :-1] = labels[:, 1:]
    keep = shifted.ne(-100).any(dim=0).nonzero(as_tuple=True)[0]
    batch["logits_to_keep"] = keep
    batch["shift_labels"] = shifted.index_select(1, keep).contiguous()
    return batch


def train(spectrum, rows, args):
    from peft import LoraConfig, PeftModel, TaskType, get_peft_model
    from transformers import DataCollatorForSeq2Seq, Trainer, TrainingArguments, set_seed

    if any("capability" in row for row in rows):
        raise ValueError("The supplied evaluation schema is accepted by evaluate.py only")
    if args.warm_start and args.all_linear:
        raise ValueError("An existing adapter already defines its target layers")
    set_seed(42)
    if args.compact_loss and spectrum.model.config.model_type not in {"qwen2", "qwen3_5", "qwen3_5_text"}:
        raise ValueError("Compact response loss is available for the tested Qwen variants only")
    train_rows, validation_rows = [], []
    for row in rows:
        if row["split"] not in {"train", "validation"}:
            continue
        prompt = spectrum.prompt_ids(row["input"], row["task"])
        response = spectrum.tokenizer.encode(render(row["output"]), add_special_tokens=False)
        ids = prompt + response + [spectrum.tokenizer.eos_token_id]
        if not response or len(ids) > args.max_length:
            raise ValueError(f"Empty or overlength example: {row['conversation_id']} / {row['kind']}")
        target = train_rows if row["split"] == "train" else validation_rows
        target.append({"input_ids": ids, "labels": [-100] * len(prompt) + ids[len(prompt):],
                       "attention_mask": [1] * len(ids)})
    if not train_rows or not validation_rows:
        raise ValueError("Training and validation both require examples")

    if args.warm_start:
        spectrum.model = PeftModel.from_pretrained(spectrum.model, args.warm_start, is_trainable=True)
    else:
        spectrum.model = get_peft_model(spectrum.model, LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            target_modules="all-linear" if args.all_linear else ["q_proj", "v_proj"],
            r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05,
        ))
    spectrum.check_size()
    spectrum.model.print_trainable_parameters()
    collator = DataCollatorForSeq2Seq(spectrum.tokenizer, label_pad_token_id=-100)

    def collate(features):
        batch = collator(features)
        return compact_response_labels(batch) if args.compact_loss else batch

    checkpoint_strategy = "steps" if args.checkpoint_steps else "epoch"
    trainer = Trainer(
        model=spectrum.model,
        train_dataset=train_rows,
        eval_dataset=validation_rows,
        data_collator=collate,
        args=TrainingArguments(
            output_dir=str(args.output), per_device_train_batch_size=args.batch_size,
            per_device_eval_batch_size=args.batch_size, gradient_accumulation_steps=args.accumulate,
            learning_rate=args.learning_rate, num_train_epochs=args.epochs, max_steps=args.max_steps,
            gradient_checkpointing=True,
            bf16=spectrum.device.type == "cuda" and spectrum.torch.cuda.is_bf16_supported(),
            use_cpu=spectrum.device.type == "cpu", report_to="none",
            eval_strategy=checkpoint_strategy, save_strategy=checkpoint_strategy, save_total_limit=2,
            eval_steps=args.checkpoint_steps, save_steps=args.checkpoint_steps or 500,
            torch_empty_cache_steps=args.clear_cache_steps,
            load_best_model_at_end=True, metric_for_best_model="eval_loss", greater_is_better=False,
            logging_steps=1, dataloader_pin_memory=False,
        ),
    )
    if spectrum.device.type == "cuda":
        spectrum.torch.cuda.reset_peak_memory_stats()
    result = trainer.train(resume_from_checkpoint=args.resume)
    if spectrum.device.type == "cuda":
        result.metrics["peak_cuda_mib"] = round(spectrum.torch.cuda.max_memory_allocated() / 2**20, 2)
    trainer.save_model()
    trainer.save_metrics("train", result.metrics)
    trainer.save_state()


def playground(spectrum, max_new_tokens):
    print("Spectrum is ready. Paste a transcript, then give it a task. Enter /quit to exit.")
    while True:
        try:
            transcript = input("\nTranscript> ").strip()
            if transcript == "/quit":
                return
            if not transcript:
                continue
            task = input("Task> ").strip()
            if task == "/quit":
                return
            if not task:
                print("Enter a task to run this test.")
                continue
            expected = input("Expected answer (optional)> ").strip()
            if expected == "/quit":
                return
        except (EOFError, KeyboardInterrupt):
            print()
            return

        answer = spectrum.process(transcript, task, max_new_tokens)
        print(f"\nSpectrum> {answer}")
        if expected:
            try:
                match = (
                    json.dumps(json.loads(answer), sort_keys=True)
                    == json.dumps(json.loads(expected), sort_keys=True)
                )
            except json.JSONDecodeError:
                match = answer.strip() == expected
            print("PASS" if match else f"MISMATCH. Expected {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--download", action="store_true")
    parts = parser.add_subparsers(dest="command", required=True)
    predict = parts.add_parser("process")
    predict.add_argument("input_file", type=Path)
    predict.add_argument("task")
    predict.add_argument("--input-json", action="store_true", help="Read structured input from the file")
    predict.add_argument("--choice", action="append", help="Constrain generation to an allowed output")
    interactive = parts.add_parser("playground", help="Run custom transcript tests in one local session")
    evaluate = parts.add_parser("benchmark")
    evaluate.add_argument("data", type=Path)
    evaluate.add_argument("output", type=Path)
    evaluate.add_argument("--split", default="test", choices=["validation", "test"])
    evaluate.add_argument("--kind", action="append")
    evaluate.add_argument("--limit", type=int)
    for command in (predict, evaluate, interactive):
        command.add_argument("--adapter", type=Path)
        command.add_argument("--max-new-tokens", type=int, default=192)
    fine_tune = parts.add_parser("train")
    fine_tune.add_argument("data", type=Path)
    fine_tune.add_argument("output", type=Path)
    fine_tune.add_argument("--rank", type=int, default=16)
    fine_tune.add_argument("--epochs", type=float, default=2)
    fine_tune.add_argument("--max-length", type=int, default=1024)
    fine_tune.add_argument("--accumulate", type=int, default=16)
    fine_tune.add_argument("--max-steps", type=int, default=-1)
    fine_tune.add_argument("--resume", type=str)
    fine_tune.add_argument("--warm-start", type=Path, help="Continue from an existing adapter")
    fine_tune.add_argument("--all-linear", action="store_true", help="Adapt all eligible linear layers of the base")
    fine_tune.add_argument("--batch-size", type=int, default=1)
    fine_tune.add_argument("--learning-rate", type=float, default=1e-4)
    fine_tune.add_argument("--compact-loss", action="store_true", help="Project only response-token logits")
    fine_tune.add_argument("--checkpoint-steps", type=int, help="Validate and checkpoint at this step interval")
    fine_tune.add_argument("--clear-cache-steps", type=int, help="Clear unused CUDA cache at this step interval")
    args = parser.parse_args()
    spectrum = Spectrum(args.model, args.device, getattr(args, "adapter", None), offline=not args.download)
    if args.command == "process":
        input_data = args.input_file.read_text(encoding="utf-8-sig")
        if args.input_json:
            input_data = json.loads(input_data)
        sys.stdout.reconfigure(encoding="utf-8")
        print(spectrum.process(input_data, args.task, args.max_new_tokens, choices=args.choice))
    elif args.command == "playground":
        if not sys.stdin.isatty():
            sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        playground(spectrum, args.max_new_tokens)
    elif args.command == "train":
        train(spectrum, read_jsonl(args.data), args)
    else:
        rows = [row for row in read_jsonl(args.data) if row["split"] == args.split
                and (not args.kind or row["kind"] in args.kind)]
        benchmark(spectrum, rows[:args.limit], args.output, args.max_new_tokens)


if __name__ == "__main__":
    main()
