FROM python:3.13-slim
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
ARG TORCH_VERSION=2.13.0
ENV PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url "$TORCH_INDEX" "torch==$TORCH_VERSION" \
    && pip install --no-cache-dir -r requirements.txt
COPY asr_service ./asr_service
EXPOSE 9000
CMD ["python", "-m", "uvicorn", "asr_service.main:app", "--host", "0.0.0.0", "--port", "9000"]
