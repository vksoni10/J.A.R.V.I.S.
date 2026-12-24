"""Lazy, local CPU embeddings; the model is downloaded once and then runs offline."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from app.exceptions import ServiceUnavailableError


class LocalEmbeddings:
    def __init__(self, model_name: str, cache_directory: Path | None = None) -> None:
        self.model_name = model_name
        self.cache_directory = cache_directory
        self._model: Any | None = None
        self._lock = threading.Lock()

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            with self._lock:
                if self._model is None:
                    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
                    os.environ.setdefault("DISABLE_TELEMETRY", "1")
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(
                        self.model_name,
                        device="cpu",
                        cache_folder=str(self.cache_directory) if self.cache_directory else None,
                        local_files_only=True,
                    )
                vectors = self._model.encode(
                    texts,
                    batch_size=32,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                )
            return vectors.tolist()
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Install sentence-transformers to enable local document embeddings."
            ) from exc
        except OSError as exc:
            raise ServiceUnavailableError(
                "The local embedding model is missing. Download it with the Step 16 setup command."
            ) from exc
