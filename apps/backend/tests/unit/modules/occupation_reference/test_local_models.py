"""Public local-model identity and lifetime, independent of model downloads."""

import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any

import pytest

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceUnavailableError,
)
from caliburn.modules.occupation_reference.infrastructure.models.local import (
    LocalModels,
    embedding_signature,
)


def test_signature_identifies_actual_precision_without_loading_sdk() -> None:
    imported = set(sys.modules)
    cpu = embedding_signature(device="cpu", use_fp16=True)
    assert cpu == embedding_signature(device="cpu", use_fp16=False)
    assert cpu != embedding_signature(device="cuda", use_fp16=True)
    assert "torch" not in set(sys.modules) - imported
    assert "transformers" not in set(sys.modules) - imported


def test_embedding_uses_normalized_cls_and_keeps_every_window_of_a_long_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")

    class Tokenizer:
        def __call__(self, texts: Any, **options: object) -> dict[str, Any]:
            assert options["max_length"] == 8192
            assert options["truncation"] is True
            if options.get("return_overflowing_tokens"):
                assert options["stride"] == 819
                return {"input_ids": [[3, 3, 3], [2]]}
            assert options["padding"] is True
            assert options["return_tensors"] == "pt"
            return {"input_ids": torch.tensor([[len(text)] for text in texts])}

    class Encoder:
        def to(self, device: str) -> Encoder:
            return self

        def eval(self) -> Encoder:
            return self

        def __call__(self, **inputs: Any) -> SimpleNamespace:
            assert not torch.is_grad_enabled()
            rows = inputs["input_ids"][:, 0].tolist()
            states = torch.zeros((len(rows), 2, 1024))
            for index, length in enumerate(rows):
                pair = [3.0, 4.0] if length == 3 else [4.0, 3.0]
                states[index, 0, :2] = torch.tensor(pair)
                states[index, 1, :2] = torch.tensor([100.0, 0.0])
            return SimpleNamespace(last_hidden_state=states)

    def tokenizer_factory(*args: object, **options: object) -> Tokenizer:
        assert options["local_files_only"] is True
        assert options["trust_remote_code"] is False
        assert options["revision"] == "5617a9f61b028005a4858fdac845db406aefb181"
        return Tokenizer()

    def encoder_factory(*args: object, **options: object) -> Encoder:
        assert options["local_files_only"] is True
        assert options["trust_remote_code"] is False
        assert options["revision"] == "5617a9f61b028005a4858fdac845db406aefb181"
        return Encoder()

    monkeypatch.setattr(
        transformers.AutoTokenizer, "from_pretrained", tokenizer_factory
    )
    monkeypatch.setattr(transformers.AutoModel, "from_pretrained", encoder_factory)
    models = LocalModels(batch_size=1)
    try:
        embeddings = models.embed(["abc", "de"])
        assert len(embeddings) == 2
        assert len(embeddings[0]) == 1024
        assert embeddings[0][:3] == pytest.approx([0.6, 0.8, 0.0])
        assert embeddings[1][:3] == pytest.approx([0.8, 0.6, 0.0])
        assert models.embed(["abc"]) == [embeddings[0]]
        first, second = models.embed_query("long")
        assert (first.vector, first.token_count) == (embeddings[0], 3)
        assert (second.vector, second.token_count) == (embeddings[1], 1)
    finally:
        models.close()


def test_missing_snapshot_is_unavailable_and_owner_stays_closable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")

    def missing(*args: object, **options: object) -> None:
        raise OSError("fixed embedding snapshot is missing")

    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", missing)
    models = LocalModels()
    try:
        with pytest.raises(ReferenceUnavailableError, match="could not be loaded"):
            models.embed(["query"])
    finally:
        models.close()
    with pytest.raises(ReferenceUnavailableError, match="closed"):
        models.embed(["query"])


def test_close_waits_for_physical_inference_before_rejecting_new_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    started = threading.Event()
    release = threading.Event()
    closing = threading.Event()
    closed = threading.Event()

    class Tokenizer:
        def __call__(self, texts: list[str], **options: object) -> dict[str, Any]:
            return {"input_ids": torch.tensor([[1]])}

    class Encoder:
        def to(self, device: str) -> Encoder:
            return self

        def eval(self) -> Encoder:
            return self

        def __call__(self, **inputs: Any) -> SimpleNamespace:
            started.set()
            assert release.wait(3), "test did not release model inference"
            return SimpleNamespace(last_hidden_state=torch.ones((1, 1, 1024)))

    monkeypatch.setattr(
        transformers.AutoTokenizer,
        "from_pretrained",
        lambda *args, **kwargs: Tokenizer(),
    )
    monkeypatch.setattr(
        transformers.AutoModel, "from_pretrained", lambda *args, **kwargs: Encoder()
    )
    models = LocalModels()

    def close() -> None:
        closing.set()
        models.close()
        closed.set()

    with ThreadPoolExecutor(max_workers=2) as threads:
        inference = threads.submit(models.embed, ["query"])
        shutdown = None
        try:
            assert started.wait(3)
            shutdown = threads.submit(close)
            assert closing.wait(3)
            assert not closed.wait(0.05)
        finally:
            release.set()
            inference.result(timeout=3)
            if shutdown is not None:
                shutdown.result(timeout=3)
            models.close()
    with pytest.raises(ReferenceUnavailableError, match="closed"):
        models.embed(["query"])
