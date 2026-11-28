"""Load and run the supplied Cohere ASR checkpoint once per service process."""

from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory


LANGUAGES = frozenset("ar de el en es fr it ja ko nl pl pt vi zh".split())


@contextmanager
def model_path(source: Path):
    """Expose the single weights file under Transformers' standard name."""
    if (source / "model.safetensors").is_file() or (source / "model.safetensors.index.json").is_file():
        yield source
        return
    weights = list(source.glob("*.safetensors"))
    if len(weights) != 1:
        raise FileNotFoundError(f"Expected one weights file or a Transformers index in {source}")
    with TemporaryDirectory(prefix="asr-checkpoint-") as directory:
        staged = Path(directory)
        for config in source.glob("*.json"):
            (staged / config.name).write_bytes(config.read_bytes())
        destination = staged / "model.safetensors"
        if os.name == "nt":
            os.link(weights[0], destination)
        else:
            destination.symlink_to(weights[0])
        yield staged


class CudaWeights:
    """Keep the original CPU tensors available without copying GPU weights back."""

    def __init__(self, model):
        self.model = model
        self.cpu_weights = model.state_dict()

    def load(self):
        self.model.to("cuda")

    def offload(self):
        self.model.load_state_dict(self.cpu_weights, assign=True)
        self.model.to("cpu")


class Transcriber:
    def __init__(self, checkpoint: Path, requested_device: str, stage_on_cpu: bool = False):
        import torch
        from transformers import CohereAsrForConditionalGeneration, CohereAsrProcessor

        if requested_device == "auto":
            requested_device = "cuda" if torch.cuda.is_available() else "cpu"
        if requested_device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("ASR_DEVICE=cuda requires an available PyTorch CUDA device.")
        self.device = requested_device
        self.torch = torch
        if self.device == "cpu":
            torch.set_num_threads(int(os.getenv("ASR_CPU_THREADS", "6")))
        # Keep the supplied BF16 weights compact on CPU as well as CUDA.
        self.dtype = torch.bfloat16
        if self.device == "cuda":
            self.dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        staged = stage_on_cpu and self.device == "cuda"
        with model_path(checkpoint.resolve()) as path:
            self.processor = CohereAsrProcessor.from_pretrained(path, local_files_only=True)
            self.model, loading = CohereAsrForConditionalGeneration.from_pretrained(
                path, local_files_only=True, dtype=self.dtype, device_map="cpu" if staged else self.device,
                output_loading_info=True,
            )
        if loading.get("missing_keys") or loading.get("mismatched_keys"):
            raise RuntimeError(f"Checkpoint weights do not match the model: {loading}")
        self.model.eval()
        self.cuda_weights = CudaWeights(self.model) if staged else None
        if self.cuda_weights:
            self.cuda_weights.load()

    def warm_up(self, sampling_rate: int) -> None:
        samples = self.torch.zeros(sampling_rate, dtype=self.torch.float32).numpy()
        self.transcribe(samples, language="ar", punctuation=True, sampling_rate=sampling_rate)
        self.torch.cuda.synchronize()

    def transcribe(self, samples, *, language: str, punctuation: bool, sampling_rate: int) -> str:
        inputs = self.processor(
            samples, language=language, punctuation=punctuation,
            sampling_rate=sampling_rate, return_tensors="pt",
        )
        chunk_index = inputs.pop("audio_chunk_index", None)
        generated = []
        with self.torch.inference_mode():
            for index in range(inputs["input_features"].shape[0]):
                chunk = {
                    key: value[index:index + 1].to(
                        device=self.device, dtype=self.dtype if value.is_floating_point() else value.dtype,
                    )
                    for key, value in inputs.items()
                }
                output = self.model.generate(**chunk, max_new_tokens=256, do_sample=False)
                generated.append(output[0].cpu())
        ids = self.torch.nn.utils.rnn.pad_sequence(
            generated, batch_first=True, padding_value=self.model.config.pad_token_id,
        )
        text = self.processor.decode(
            ids, skip_special_tokens=True, audio_chunk_index=chunk_index, language=language,
        )
        return (text[0] if isinstance(text, list) else text).strip()
