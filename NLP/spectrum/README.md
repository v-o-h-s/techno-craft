# Spectrum SLM

## Active Sonelgaz scope

Process the full ASR transcript as a single call. The demo does not require speaker diarization, speaker segmentation, or inferred caller and agent identities. Evaluate call-level tasks such as issue and intent, summary, resolution, timeline, and action items. Attribute a statement to a speaker only when the input itself identifies them. Without that evidence, keep the statement unattributed and treat speaker-specific sentiment as unknown.

The original dialogue experiments and acceptance suite remain available for historical comparisons.

## Offline instruction workbench

`local_workbench.py` runs caller-supplied instructions on a local checkpoint. The input JSONL has `input` and `task` fields. Set `format` to `json` for parsed JSON or `dialogue` for ordered speaker turns with exact input wording. Optionally provide `speaker_spans` from upstream acoustic attribution, `choices` for constrained label output, or `evidence: true` to ask the model to shortlist source excerpts before answering.

For timestamped input, provide `word_times` (one `{start,end}` interval per whitespace-delimited word) and `speaker_turns` (intervals with `{speaker,start,end}`). Times are in seconds, and speaker IDs are positive integers. Words with multiple candidate speakers or no candidate are flagged for review.

```powershell
.\.venv\Scripts\python.exe local_workbench.py requests.jsonl --model C:/path/to/local/checkpoint --output runs/answers.json
.\.venv\Scripts\python.exe local_workbench.py workbench_probe.jsonl --benchmark --model C:/path/to/local/checkpoint --output runs/workbench-benchmark.json
```

The benchmark compares the workbench against direct generation using the same model. `workbench_probe.jsonl` contains one authored smoke case per capability and is separate from the supplied acceptance suite. Exact match for free-form summaries and translations can undercount paraphrases. Parsed JSON confirms syntax. Semantic accuracy and arbitrary schema constraints still need evaluation. Speaker IDs inferred from text can be uncertain. An upstream diarizer can supply speaker spans for use without generation.

## CPU call triage

`../call_triage.py` predicts issue labels and returns batch counts. It fits a logistic regression model on `../train.csv` using character and word TF-IDF features.

Run from this directory with the local environment. For another environment, install scikit-learn first.

```powershell
.\.venv\Scripts\python.exe ../call_triage.py ../synthetic_check.csv --evaluate
```

For custom calls, omit `--evaluate` and give it a UTF-8 JSONL or CSV file with `call_id` and `transcript` fields. The evaluation command expects a `topic` field and compares the model to the earlier issue classifier.

### Topic transfer benchmark

`../benchmark_topic_transfer.py` compares the lexical classifier with a linear classifier on frozen, mean-pooled model embeddings. Both learn from the same 112 training rows. The probes use authored calls and exclude exact training matches and labels outside the training taxonomy.

```powershell
$checkpoint = Join-Path $env:USERPROFILE 'Qwen2.5-1.5B-Instruct'
.\.venv\Scripts\python.exe ../benchmark_topic_transfer.py $checkpoint --output runs/topic-transfer.json
# With locally cached multilingual E5 weights
.\.venv\Scripts\python.exe ../benchmark_topic_transfer.py intfloat/multilingual-e5-small --prefix 'query: ' --output runs/topic-transfer-e5.json
```

Frozen Qwen embeddings scored 14/28 on the short probe and 7/23 on the scenario-grounded calls. The lexical classifier scored 23/28 and 15/23. These probes measure transfer between authored datasets. Performance on human ASR calls remains unmeasured.

### Offline semantic triage

`../local_semantic_triage.py` compares a transcript with candidate label descriptions. It returns per-call labels, ranking scores, and batch counts. Supported tasks are `topic`, `intent`, and `resolution` (reported gas or electricity restoration). For categories defined at runtime, use `--labels labels.json` with a JSON object such as `{"C1": "The caller asks for a copy of their bill.", "C2": "The caller reports a gas outage."}`.

Both backends load local model files only. Run from this directory with a UTF-8 JSONL or CSV file containing `call_id` and `transcript`.

```powershell
# With the existing local Qwen checkpoint
$checkpoint = Join-Path $env:USERPROFILE 'Qwen2.5-1.5B-Instruct'
.\.venv\Scripts\python.exe ../local_semantic_triage.py ../synthetic_check.csv --checkpoint $checkpoint --backend causal --task topic --task intent --evaluate

# With locally cached multilingual DeBERTa NLI weights
.\.venv\Scripts\python.exe ../local_semantic_triage.py calls.jsonl --checkpoint MoritzLaurer/mDeBERTa-v3-base-mnli-xnli --device cpu
```

The scores rank candidates within a call and are uncalibrated. The NLI backend uses up to 512 tokens per transcript–statement pair. Use the lexical baseline for comparisons and validate on actual ASR before using labels operationally.

The cached Qwen2.5 1.5B baseline scored 13/28 for short-call topic, 6/28 for short-call intent, 16/24 for longer scripted-call topic, and 5/12 for scripted restoration stress cases. These scores are from authored probes. The 160-case acceptance suite was not used.

Spectrum processes transcripts with one locally loaded causal language model. The caller supplies the instruction and any classification categories or output fields at inference time.

## Run locally

Install a Windows CUDA-enabled PyTorch build that supports Blackwell (SM 120), then install the Python dependencies in the same environment. The local GPU test used PyTorch 2.13.0+cu130. Use Python 3.13 for that wheel.

This workspace has a local `.venv` linked to compatible cached wheels. On this machine, run the commands below with `.venv\Scripts\python.exe` and skip installation. On another machine, create an environment and install the dependencies normally.

```powershell
python -m pip install -r requirements.txt
New-Item -ItemType Directory -Force runs
python data.py runs/dataset.jsonl
python run.py benchmark runs/dataset.jsonl runs/base.jsonl
python run.py train runs/dataset.jsonl runs/adapter
python run.py benchmark runs/dataset.jsonl runs/adapted.jsonl --adapter runs/adapter
```

Run from this directory. Models load from the local cache by default. With network access, add `--download` before the subcommand to populate the cache. Use `--model Qwen/Qwen3-0.6B` or `--model Qwen/Qwen2.5-0.5B-Instruct` before the subcommand for the corresponding comparison. Use the same held-out rows, generation budget, and evaluator for each model. The runner enforces the parameter cap after LoRA attachment and after adapter loading.

### Try your own calls

```powershell
.\.venv\Scripts\python.exe run.py playground --adapter runs/adapter
```

Paste a transcript, give it an instruction, and optionally enter the expected answer. The model stays loaded across tests. The playground compares plain text exactly and compares JSON by value, ignoring formatting and key order. Enter `/quit` at any prompt to exit. For a voice test, paste the text produced by your speech recognizer into the transcript prompt.

The provisional base is the cached Qwen3.5-0.8B revision `2fc06364715b967f1860aea9cf38778875588b17`. Its checkpoint stores 873,438,784 values across all tensors. The text-only causal model instantiated by the runner has 752,393,024 parameters. Gemma 3 1B has approximately 999.89M parameters, leaving roughly 110,000 parameters for adapters. The default rank-16 Q/V adapter would exceed that allowance. [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-0.8B) · [Keras model parameter table](https://keras.io/keras_hub/presets/)

For a small training smoke test, add `--max-steps 2 --accumulate 2`. To continue an interrupted experiment, pass `--resume runs/adapter/checkpoint-N`. Keep the model, rank, and dataset consistent when resuming.

```python
from NLP.spectrum.run import Spectrum

model = Spectrum()
result = model.process(
    input_data="salam la coupure راهي من البارح",
    task="Give a one-sentence French summary.",
)
```

Pass a parsed object or array as the input to another operation to chain tasks. For dynamic label tasks, pass `choices=["A", "B"]` to constrain generation to the labels supplied by the caller. The benchmark uses unconstrained decoding to measure instruction following directly.

`model.reconstruct(transcript, acoustic_spans=spans)` uses acoustic speaker metadata when supplied. Otherwise it asks the model to choose numbered word boundaries and validates the result. A rejected prediction is returned as one turn with `speaker=null` and the complete source text. For direct dialogue generation, `align_dialogue` can reject edits or reordering and restore exactly the original spacing.

## Data and evaluation

`conversations.jsonl` contains independently authored mock scenarios with explicit split assignments. These are development fixtures. No volunteer recordings, ASR results, or teacher responses are included. Punctuation removal and case normalization simulate a limited subset of transcription noise.

Add consented recordings with verbatim speaker turns and human-verified task answers before reporting authentic performance. Use `asr_transcript` for the recognizer's unedited output and `asr_spans` for human-aligned speaker boundaries over that output. Use optional `annotations` to add tasks with explicit reference answers. Set anonymized `speaker_ids` and a shared `scenario_family` for related recordings. The generator rejects groups that cross splits, duplicate normalized transcripts, and duplicate conversation IDs. Review paraphrases before merging datasets.

The benchmark keeps each prediction and its reference in JSONL. Exact match is suitable for fixed labels and deterministic targets. Free-form summaries and translations need a separate human grounding rubric. Span metrics report complete text coverage, boundary F1, and token-level speaker attribution with permutation matching.

For a first recording benchmark, reserve mixed Darija–French calls from speakers absent from training. Have a bilingual reviewer listen back, check turn boundaries, and label what the caller reported, the location, any dates and case references, and what the agent actually promised. Mark uncertain speakers and missing details explicitly. Evaluate on both the human transcript and the unedited recognizer output to distinguish extraction errors from ASR errors. Include interruptions and pairs such as an outage already reported versus an outage being reported for the first time.

## Source-grounded scenario bank

`scenario_bank.jsonl` contains 32 fictional role-play cards, each tied to an official service source. The 24 Algerian cards cover billing and meter readings, service interruptions, connections, safety reports, and complaint follow-up. The four Tunisian and four Moroccan cards are candidates for a separate regional challenge set. Keep the country attached and have local speakers review the phrasing before using that set. [CREG consumer appeals](https://creg.gov.dz/fr/faire-un-recours/) · [CREG consumer FAQs](https://creg.gov.dz/fr/autres-faqs/) · [STEG customer service](https://www.steg.com.tn/page/r%C3%A9clamations-et-d%C3%A9pannage?menu=professionnel) · [ONEE billing](https://www.one.org.ma/FR/pages/interne.asp?esp=1&id1=3&id2=45&t2=1)

`grounded_conversations.jsonl` contains 24 original Algerian scripts based on those cards. The source URLs establish the service context. The wording, incidents, and outcomes were authored, with no actual customer data. The scripts include corrected numbers, a dispute over the scope of an outage, conflicting appointment days, unresolved hazards, repeated turns by the same speaker, and unknown speakers in noisy calls.

```powershell
python data.py runs/grounded-v1.jsonl --source conversations.jsonl --source grounded_conversations.jsonl
```

That export has 58 conversations and 639 instruction rows, with 391 training, 97 validation, and 151 test rows. Five of the instructions use deliberately corrupted ASR-like input to teach repair or abstention. The first LoRA run uses the older seed. Compare future seed and grounded training runs on the same frozen evaluation set.

To scale the grounded dataset, give each volunteer the relevant role brief and let them improvise in their everyday speech. Assign speaker groups and scenario families to splits before recording. A recording based on a scripted training card belongs in training. For a final audio test, reserve new families and speakers. Collect the human transcript and the ASR output from the same recording, align known speaker changes, and keep annotations of who reported or promised each fact. The first target of 2,000–3,000 instructions at 12–15 useful tasks per call takes roughly 135–250 distinct calls. Add more calls and speakers before adding prompt rewrites. Audit a sample with a second bilingual reviewer and keep data provenance in the export.

## First local benchmark

The first run used 34 authored calls and a fixed seed export with 205 training, 51 validation, and 100 test instructions. Dataset SHA-256 is `fd76d28072120f99f7b60665207cfb9942a08464df9c5f3f938a014d8316db88`. The first scorecard used nine test calls and three tasks per call with a 112-token generation limit.

```powershell
python run.py benchmark runs/dataset.jsonl runs/base-v2.jsonl --kind topic --kind schema --kind spans --max-new-tokens 112
```

| Stock Qwen3.5-0.8B task | Measured result |
|---|---|
| Dynamic topic classification | 3/9 exact, 0.3095 macro F1 |
| Unseen JSON keys and values | 9/9 correct keys and types, 2/9 exact values |
| Speaker spans | 0/9 valid complete spans. Stripping Markdown fences yielded four JSON arrays and zero complete spans. |
| Peak allocated GPU memory | 1,540.28 MiB |

These results are from authored fixtures. The span decoder preserved all reference inputs exactly, while the model's predicted spans failed validation. To test explicit word indexes, generate another export with `python data.py runs/indexed.jsonl --indexed-spans`. Use `--kind dialogue --kind spans --kind indexed_spans` to compare all three approaches on matching conversations. If acoustic speaker labels are available, pass them through to the output and use them as evidence rather than inferring speakers from text alone.

A separate stock-model probe compared direct dialogue and numbered spans on two of the same authored calls. None of the four responses yielded a validated, complete reconstruction. That small probe supports prioritizing ASR speaker metadata for the demo.

The first LoRA checkpoint reloaded locally with 753,032,000 total parameters. On a matched six-prompt check, stock and LoRA each got one of two topics and one of two JSON records exactly right. Both failed to produce complete speaker spans. This check establishes that the adapter loads and runs. It does not establish a quality gain. The two-epoch seed experiment uses rank 16, alpha 32, gradient accumulation 8, and a 1,024-token sequence limit.

The final two-epoch adapter completed in approximately 18 minutes on the RTX 5050. On the same 27 held-out prompts, it scored 4/9 topic labels (0.4048 macro F1), 5/9 exact JSON records, and 0/9 valid complete speaker-span reconstructions. Peak allocated inference memory was 1,574.72 MiB. The benchmark used the original 356-row seed and evaluates authored transcripts. Both prediction sets and the adapter are in the local `runs` directory.

## Independent training and the supplied evaluation

The current parameter limit is 1,700,000,000, including adapters. Training uses the earlier utility corpus and `everyday_conversations.jsonl`, an independently authored set of library, event, equipment, learning, recreation, and volunteer scenarios. Split by conversation and select checkpoints on the independent development prompts. Use `prepare_darja.py` to add a bounded rehearsal sample from the CC BY 4.0 Algerian Darja Corpus by Kamel Touati and the Algerian NLP Collective. This raw corpus provides language exposure. The supervised examples provide the task labels. [Corpus and provenance](https://huggingface.co/datasets/algerian-nlp/algerian-darja-corpus)

Use the frozen checkpoint with `evaluate.py` on `evaluation/spectrum_eval.jsonl`. The evaluator gives the model just the input and instruction, then compares the response to the reference. Report exact text match for strings and exact JSON values for objects and arrays. Keep free-form semantic review separate. Report raw capability labels, including both NER prefixes, as well as the combined NER score.

The original Spectrum adapter scored 6/160 exact matches. The downloaded stock Qwen2.5-1.5B-Instruct checkpoint scored 4/160, all in dynamic classification. Neither baseline reached 8/10 on any capability. Both runs used the same file, a 256-token generation budget, and greedy decoding. Predictions and summaries are under `runs/supplied-original*` and `runs/supplied-qwen25-base*`.

The longer Qwen2.5 run uses `runs/generalization-v3-data.jsonl` with 535 independent supervised examples, 128 rehearsal windows from distinct public corpus documents, and 169 independent validation examples. It uses rank-16 LoRA for three epochs and selects the final adapter by minimum validation loss. The supplied suite is excluded.

```powershell
$checkpoint = Join-Path $env:USERPROFILE 'Qwen2.5-1.5B-Instruct'
.\.venv\Scripts\python.exe run.py --model $checkpoint train runs/generalization-v3-data.jsonl runs/qwen25-generalization-long --epochs 3 --batch-size 2 --accumulate 4 --rank 16 --learning-rate 0.00007
```

The run took 36 minutes. Independent validation loss was 0.7787, 0.6998, and 0.6764 across the three epochs, so the trainer exported epoch three. The adapted model has 1,545,893,376 parameters. It scored 11/160 exact matches on the supplied set, with 6/10 in dynamic classification and 5/10 in resolution status. It scored 11/42 on the independent exact-match probe, compared with the original adapter's 16/42. No supplied task reached 8/10.

`augment_instructions.py` adds independently generated structure and evidence exercises, plus optional human-authored labels for selected public corpus excerpts. `make_curriculum.py` extends that data with explicitly labeled fictional coordination dialogues. Keep both extensions in the training partition and use the unchanged independent probe to select the next candidate.

The original adapter scored 16/42 on the independent probe. The additional supervised 0.8B adapter scored 15/42, and inference with one independently retrieved demonstration scored 10/42. On a separate 19-instruction probe from ten public Darija documents absent from training, the original adapter scored 5/19 and the long Qwen2.5 adapter scored 2/19. These comparisons selected the original 0.8B adapter for the next continuation. The acceptance suite did not supply examples to any candidate.

The four-example GPU batch failed at step 144 of the expanded curriculum. The retry uses two-example GPU batches, response-only vocabulary projection, and checkpointing every 40 optimizer steps. `--compact-loss` preserves the original masked causal loss. Local checks compared both loss and gradients and verified the forward path through Qwen and PEFT.
