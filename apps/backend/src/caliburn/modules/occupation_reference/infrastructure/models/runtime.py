"""Keep dynamic Transformers values inside this local SDK boundary."""

from __future__ import annotations

import gc
import importlib
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, cast

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceUnavailableError,
)
from caliburn.modules.occupation_reference.application.models import QueryWindow

MAX_INPUT_TOKENS = 8192
"""BGE-M3 的輸入上限，含頭尾兩個特殊 token。"""

QUERY_OVERLAP_TOKENS = MAX_INPUT_TOKENS // 10
"""相鄰兩段重疊的 token 數；不超過這個長度的內容，必定完整落在某一段。"""


@dataclass
class ModelRuntime:
    # Transformers auto factories and ModelOutput intentionally have dynamic
    # signatures. No SDK value escapes this adapter into application models.
    tokenizer: Any
    encoder: Any
    torch: ModuleType
    device: str

    def close(self) -> None:
        self.encoder = None
        self.tokenizer = None
        gc.collect()
        if self.device.split(":", 1)[0] == "cuda":
            self.torch.cuda.empty_cache()

    def embed(self, texts: list[str]) -> list[list[float]]:
        encoded = self.tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=MAX_INPUT_TOKENS,
            return_tensors="pt",
        )
        vectors: list[list[float]] = self._encode(encoded).tolist()
        return vectors

    def embed_query(self, query: str) -> list[QueryWindow]:
        windows: list[list[int]] = self.tokenizer(
            query,
            truncation=True,
            max_length=MAX_INPUT_TOKENS,
            stride=QUERY_OVERLAP_TOKENS,
            return_overflowing_tokens=True,
        )["input_ids"]
        total = sum(map(len, windows))
        return [
            QueryWindow(self._embed_window(window), len(window) / total)
            for window in windows
        ]

    def _embed_window(self, window: list[int]) -> list[float]:
        tokens = self.torch.tensor([window])
        encoded = {"input_ids": tokens, "attention_mask": self.torch.ones_like(tokens)}
        [vector] = self._encode(encoded).tolist()
        return cast("list[float]", vector)

    def _encode(self, encoded: Any) -> Any:
        inputs = {key: value.to(self.device) for key, value in encoded.items()}
        with self.torch.inference_mode():
            output = self.encoder(**inputs, return_dict=True)
            # BGE-M3's dense head is normalized CLS, in the model's precision.
            dense = self.torch.nn.functional.normalize(
                output.last_hidden_state[:, 0], p=2, dim=-1
            )
            return dense.float().cpu()


def load_runtime(
    *,
    model: str,
    revision: str,
    path: Path | None,
    cache_dir: Path | None,
    device: str,
    use_fp16: bool,
) -> ModelRuntime:
    """Load only a fixed cached snapshot; never fetch code or model files."""
    if path is not None and (not path.is_dir() or path.name != revision):
        raise ReferenceUnavailableError(
            "model path must be an existing snapshot named by its fixed revision"
        )
    try:
        torch = importlib.import_module("torch")
        transformers = importlib.import_module("transformers")
        source = str(path) if path is not None else model
        options = {
            "revision": revision,
            "local_files_only": True,
            "trust_remote_code": False,
            "cache_dir": str(cache_dir) if cache_dir is not None else None,
        }
        tokenizer = transformers.AutoTokenizer.from_pretrained(source, **options)
        dtype = (
            torch.float16
            if use_fp16 and device.split(":", 1)[0] != "cpu"
            else torch.float32
        )
        encoder = transformers.AutoModel.from_pretrained(
            source, **options, dtype=dtype, attn_implementation="sdpa"
        )
        encoder = encoder.to(device).eval()
        return ModelRuntime(tokenizer, encoder, torch, device)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise ReferenceUnavailableError(
            "fixed local model could not be loaded"
        ) from exc
