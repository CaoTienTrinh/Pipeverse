"""Unified Data Processing Package (Cleaning -> Transformation -> Validation)."""

from __future__ import annotations

from typing import Any


def __getattr__(name: str) -> Any:
    if name == "MultiSourcePipelineRunner":
        from .runner import MultiSourcePipelineRunner

        return MultiSourcePipelineRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["MultiSourcePipelineRunner"]
