"""Run the pilot's answer model locally with no hosted API."""

import logging
from threading import Lock
from time import perf_counter

from tourism_chatbot.settings import GENERATION_FILES, GENERATION_MODEL, GENERATION_REVISION, model_directory


logger = logging.getLogger(__name__)


class LocalGenerator:
    def __init__(self, device: str = "auto"):
        if device not in {"auto", "cpu", "cuda"}:
            raise ValueError("Choose auto, cpu, or cuda for the Qwen device.")
        import torch
        from transformers import AutoTokenizer

        self.torch = torch
        self.lock = Lock()
        path = model_directory(GENERATION_MODEL, GENERATION_REVISION, GENERATION_FILES)
        self.model_path = path
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        use_cuda = torch.cuda.is_available() and device != "cpu"
        if device == "cuda" and not use_cuda:
            raise RuntimeError("CUDA is unavailable in this PyTorch environment.")
        if use_cuda:
            try:
                self._load(path, torch.device("cuda:0"))
                return
            except torch.cuda.OutOfMemoryError:
                if device == "cuda":
                    raise
                logger.warning("GPU memory was insufficient to load Qwen. Using CPU inference.")
            torch.cuda.empty_cache()
        self._load(path, torch.device("cpu"))

    def _load(self, path, device):
        from transformers import AutoModelForCausalLM

        torch = self.torch
        dtype = torch.float16 if device.type == "cuda" and not torch.cuda.is_bf16_supported() else "auto"
        model = AutoModelForCausalLM.from_pretrained(
            path, local_files_only=True, use_safetensors=True, dtype=dtype, attn_implementation="sdpa",
        )
        model.to(device)
        self.model = model.eval()
        self.device = model.get_input_embeddings().weight.device

    def generate(self, system: str, request: str, *, max_new_tokens: int = 24, measurements=None) -> str:
        with self.lock, self.torch.inference_mode():
            return self._generate(system, request, max_new_tokens, measurements)

    def _generate(self, system, request, max_new_tokens, measurements):
        cuda = self.torch.cuda if self.device.type == "cuda" else None
        if cuda:
            cuda.synchronize(self.device)
            cuda.reset_peak_memory_stats(self.device)
        start = perf_counter()
        messages = [{"role": "system", "content": system}, {"role": "user", "content": request}]
        inputs = self.tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
        ).to(self.device)
        tokens = self.model.generate(
            **inputs, max_new_tokens=max_new_tokens, do_sample=False, temperature=None, top_p=None, top_k=None,
        )
        new_tokens = tokens[0, inputs["input_ids"].shape[-1]:]
        answer = self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
        if cuda:
            cuda.synchronize(self.device)
        if measurements is not None:
            measurements.append({
                "seconds": perf_counter() - start, "new_tokens": len(new_tokens),
                "input_device": str(inputs["input_ids"].device),
                "peak_allocated_mib": cuda.max_memory_allocated(self.device) / 2**20 if cuda else None,
                "peak_reserved_mib": cuda.max_memory_reserved(self.device) / 2**20 if cuda else None,
            })
        return answer
