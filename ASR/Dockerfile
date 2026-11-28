FROM python:3.13-slim@sha256:7249d5587b78209a006dc4a3b5340678f84ea729239193aa559962cd8c1fce50
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
ARG TORCH_VERSION=2.13.0
ENV PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url "$TORCH_INDEX" "torch==$TORCH_VERSION" \
    && pip install --no-cache-dir -r requirements.txt
COPY asr_service ./asr_service
COPY translator/translate.py ./translator/translate.py
EXPOSE 9000
CMD ["python", "-m", "uvicorn", "asr_service.main:app", "--host", "0.0.0.0", "--port", "9000"]
