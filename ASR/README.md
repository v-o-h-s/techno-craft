# Sonelgaz ASR

This service loads the Cohere ASR and Algerian Darija-to-English checkpoints at startup. Inference is local. Compose mounts both sets of weights read-only and the image contains only code and dependencies.

```text
ASR/
  asr_service/        HTTP API, audio decoding, and model inference
  model/              Local Cohere checkpoint and processor
  translator/model/   Local translator checkpoint and tokenizer
  tests/              Test audio and verification
  compose.yaml        CPU deployment
  compose.cuda.yaml   Optional NVIDIA GPU deployment
```

## Run with Docker

Run from this folder with Docker Desktop running.

```powershell
docker compose up -d --build
docker compose logs -f asr
```

For NVIDIA GPU inference, use Docker Desktop's WSL 2 backend and the CUDA Compose override.

```powershell
docker compose -f compose.yaml -f compose.cuda.yaml up -d --build
```

The host URL is `http://127.0.0.1:9000`. A caller on the same Compose network can use `http://asr:9000`. `GET /health` reports readiness and the device. `GET /docs` shows the interactive API.

## Transcribe audio

Send WAV, MP3, FLAC, Ogg, M4A, AAC, or audio in a WebM/MP4 container. The service detects the container and decodes the first audio track to mono 16 kHz. It accepts files up to 50 MiB and 600 seconds by default. Set `ASR_MAX_UPLOAD_MB` or `ASR_MAX_SECONDS` to change those limits.

```powershell
curl.exe -F "file=@call.wav" "http://127.0.0.1:9000/transcribe?language=ar"
curl.exe --data-binary "@call.mp3" -H "Content-Type: audio/mpeg" "http://127.0.0.1:9000/transcribe?language=fr"
```

Both requests return the model's original `transcript`, `language`, `duration_seconds`, and optional English `translation` with `translation_language`. Each translated segment has a `translation_en` hint. Known audio chunk boundaries are preserved. Untimed segments have null start and end times. The fields `translation_status` and `translation_language` report whether translation ran.

Append `&translate=false` to skip translation. The raw transcript is also returned if translation fails or the checkpoint is absent. On Spectral, the workspace owner can switch off **Local English translation** in `/dev` and activate the preset.

The CPU Compose profile defaults to CPU translation. The CUDA profile defaults to `cuda_swap`. ASR stays on CUDA between requests. While a translation runs, it moves its weights back to CPU and loads the full translator onto CUDA. After translation, it restores ASR to CUDA. This uses the original precision for both models. Translation-disabled requests skip the swap. Set `ASR_TRANSLATOR_ENABLED=false` before starting Compose to skip loading it entirely. With enough VRAM for both checkpoints and inference, `ASR_TRANSLATOR_DEVICE=cuda` keeps both on the GPU. Set it to `cpu` to keep translation on CPU. `GET /health` reports both devices and readiness. The weights under `translator/model/` are git-ignored and must be supplied separately when deploying the project.

The default language hint is `ar`. You can also use `fr` or `en`, among the supported language codes, and set `punctuation=false`. The response contains transcript text for the supplied recording. Code-switching accuracy depends on the checkpoint and the audio.

For a fresh Spectral deployment, start the ASR Compose project first so it creates the shared network. Set the database and model credentials in the ignored `backend/.env.local` using `backend/.env.example` as a template. Then run `docker compose up -d --build` from the project root and open `http://localhost:3000`. See [the translator model notes](translator/README.md) for attribution and limitations.

By default the API passes the full decoded waveform to the checkpoint's processor, which handles long recordings with its built-in overlapping chunks. The response contains the model's transcription without text postprocessing.

## Run directly

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn asr_service.main:app --host 127.0.0.1 --port 9000
```

The local server selects CUDA when PyTorch detects it. Use `ASR_DEVICE=cpu` to force CPU, or `ASR_DEVICE=cuda` to require CUDA. Set `ASR_MODEL_DIR` to point to another compatible local checkpoint.
