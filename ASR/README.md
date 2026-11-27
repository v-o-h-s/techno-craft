# Sonelgaz ASR

This service loads the supplied Cohere ASR weights from `model/` at startup and transcribes audio locally. The Docker image excludes the weights. Compose mounts them read-only.

```text
ASR/
  asr_service/        HTTP API, audio decoding, and model inference
  model/              Local checkpoint and tokenizer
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

Both requests return `transcript`, `language`, and `duration_seconds`. The default language hint is `ar`. You can also use `fr` or `en`, among the supported language codes, and set `punctuation=false`. The response contains transcript text for the supplied recording. Code-switching accuracy depends on the checkpoint and the audio.

The API passes the full decoded waveform to the checkpoint's processor, which handles long recordings with its built-in overlapping chunks. The response contains the model's transcription without text postprocessing.

## Run directly

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn asr_service.main:app --host 127.0.0.1 --port 9000
```

The local server selects CUDA when PyTorch detects it. Use `ASR_DEVICE=cpu` to force CPU, or `ASR_DEVICE=cuda` to require CUDA. Set `ASR_MODEL_DIR` to point to another compatible local checkpoint.
