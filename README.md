# Spectral

Call-center analytics for the SONELGAZ 3303 hotline, built for TechnoCraft 2026 (ENSIA x SONELGAZ).
Spectral transcribes customer calls in Algerian Darija, French and Arabic (including code-switching inside a sentence),
then analyses each call: sentiment, purpose, urgency, outcome, risks, entities, agent score and an English translation.
An assistant answers questions across all analysed calls, with links back to the calls it used.

## Models

Every model is open-weight and can run on your own hardware. Hosted endpoints are optional.

| Stage | Model | Where |
|---|---|---|
| Speech-to-text | Team fine-tune of `CohereLabs/cohere-transcribe-arabic-07-2026` (2B) for Darija/French telephone audio | `ASR/`, local |
| Darija -> English hints | Team fine-tune of `zakaCH/Algerian-Darija-Translator` (NLLB-200 1.3B fine-tune) | `ASR/translator/`, local |
| Analysis and assistant | Gemma 4 (`gemma-4-31b-it` by default) | any OpenAI-compatible endpoint: Ollama, vLLM, or a hosted provider |
| Semantic search (optional) | Qwen3-Embedding-0.6B (1024 dims) | any OpenAI-compatible `/embeddings` endpoint |

ASR word-error-rate results are in the model card that ships with the weights (`ASR/model/README.md`); the service itself is documented in [`ASR/README.md`](ASR/README.md).
Translator benchmark and limitations: [`ASR/translator/README.md`](ASR/translator/README.md).

## Layout

```text
ASR/          Speech-to-text + translation service (FastAPI, :9000, CPU or CUDA Docker)
backend/      API, call pipeline, analysis, assistant, public API and webhooks (FastAPI, Supabase)
frontend/     Web app, Arabic / English / French (Next.js)
simulator/    Fake PBX that uploads recordings and receives webhooks (:8766)
NLP/spectrum/ Evaluation set (160 cases, 16 capabilities) and earlier small-model experiments
translation/  Translator comparison scripts
compose.yaml  Backend + frontend
```

## How a call flows

1. A recording is uploaded (web app, public API, or the simulator acting as the phone system).
2. The backend stores the audio in Supabase and sends it to the ASR service.
3. ASR returns the Darija/French transcript, plus a per-segment English translation hint.
4. Gemma reads the transcript and returns structured JSON (sentiment, purpose, urgency, outcome, emotions, risks, entities, agent score, translations).
5. Results are saved, an optional embedding index is updated for the assistant, and a signed webhook is sent if one is configured.

## Run it

Requirements: Docker Desktop, a Supabase project, and a Gemma endpoint.

1. **Model weights** (not in git). Put the ASR checkpoint in `ASR/model/` and the translator in `ASR/translator/model/`:
   ```powershell
   huggingface-cli download zakaCH/Algerian-Darija-Translator --local-dir ASR/translator/model
   ```
2. **ASR service** (creates the shared Docker network):
   ```powershell
   cd ASR
   docker compose up -d --build                                    # CPU
   docker compose -f compose.yaml -f compose.cuda.yaml up -d --build  # NVIDIA GPU
   ```
3. **Backend settings:** copy `backend/.env.example` to `backend/.env` and fill in Supabase, `JWT_SECRET` and the Gemma endpoint.
   For a fully local setup, use Ollama: `LLM_BASE_URL=http://host.docker.internal:11434/v1`, `LLM_MODEL=gemma4:31b`.
   Apply `backend/sql/*.sql` in the Supabase SQL editor if you want semantic search.
4. **App:** from the repo root, `docker compose up -d --build`, then open http://localhost:3000.
5. **Phone-system demo (optional):** `uv run simulator/app.py`, then open http://localhost:8766.

### Without Docker

```powershell
cd backend;  uv sync;  uv run uvicorn app.main:app --reload --port 8000
cd frontend; pnpm install; pnpm dev
```
See [`ASR/README.md`](ASR/README.md) to run the ASR service directly.

## Tests

```powershell
cd backend; uv run pytest
```

## Notes

- `backend/.env` holds secrets and is git-ignored. Never commit it.
- The evaluation set in `NLP/spectrum/evaluation/` is used only for scoring, never for training.
- Speaker separation is not done yet: the ASR returns one text stream, and the analysis infers who is speaking.
