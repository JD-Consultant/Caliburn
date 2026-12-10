"""Keep dynamic Transformers values inside this local SDK boundary."""

from __future__ import annotations

import gc
import importlib
import math
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceProviderError,
    ReferenceUnavailableError,
)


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
            texts, padding=True, truncation=True, max_length=8192, return_tensors="pt"
        )
        inputs = {key: value.to(self.device) for key, value in encoded.items()}
        with self.torch.inference_mode():
            output = self.encoder(**inputs, return_dict=True)
            # BGE-M3's dense head is normalized CLS, in the model's precision.
            dense = self.torch.nn.functional.normalize(
                output.last_hidden_state[:, 0], p=2, dim=-1
            )
            rows: object = dense.float().cpu().tolist()
        if not isinstance(rows, list) or len(rows) != len(texts):
            raise ReferenceProviderError("embedding count does not match input")
        result = []
        for row in rows:
            if not isinstance(row, list) or len(row) != 1024:
                raise ReferenceProviderError("embedding must have 1024 dimensions")
            if not all(
                isinstance(value, (float, int)) and math.isfinite(value)
                for value in row
            ):
                raise ReferenceProviderError("embedding contains non-finite values")
            result.append([float(value) for value in row])
        return result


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
