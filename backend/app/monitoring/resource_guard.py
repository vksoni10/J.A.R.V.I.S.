"""Report system memory and prevent a model load from exceeding physical RAM."""

from __future__ import annotations

from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class MemoryStatus:
    total_bytes: int
    available_bytes: int
    used_percent: float
    warning: bool
    warning_threshold_percent: int


class ModelLoadRefused(RuntimeError):
    """The requested model is estimated not to fit in available memory."""


class ResourceGuard:
    def __init__(self, warning_threshold_percent: int = 80) -> None:
        if not 50 <= warning_threshold_percent <= 99:
            raise ValueError("warning threshold must be between 50 and 99 percent")
        self.warning_threshold_percent = warning_threshold_percent

    def status(self) -> MemoryStatus:
        memory = psutil.virtual_memory()
        return MemoryStatus(
            total_bytes=memory.total,
            available_bytes=memory.available,
            used_percent=memory.percent,
            warning=memory.percent >= self.warning_threshold_percent,
            warning_threshold_percent=self.warning_threshold_percent,
        )

    def check_model_load(self, model_size_bytes: int) -> MemoryStatus:
        status = self.status()
        if model_size_bytes <= 0:
            return status  # a missing/unknown size cannot support a reliable preflight estimate
        # Ollama model files need runtime overhead; reserve 25% plus 512 MiB for it.
        estimate = int(model_size_bytes * 1.25) + 512 * 1024 * 1024
        if estimate > status.available_bytes:
            raise ModelLoadRefused(
                "This model may not fit in available RAM. Unload another model or choose a lighter one."
            )
        return status
