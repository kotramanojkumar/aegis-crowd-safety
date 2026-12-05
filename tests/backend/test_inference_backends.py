"""Automated tests for inference backend selection, PyTorch fallback, and failure handling."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest

from vision.pipeline import DEFAULT_MODEL_PATH, PersonTracker


def test_default_settings_inference_backend_is_pytorch(monkeypatch: pytest.MonkeyPatch):
    from backend.app.config import get_settings

    monkeypatch.delenv("CS_INFERENCE_BACKEND", raising=False)
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.inference_backend == "pytorch"

    monkeypatch.setenv("CS_INFERENCE_BACKEND", "onnx")
    get_settings.cache_clear()
    assert get_settings().inference_backend == "onnx"
    get_settings.cache_clear()


def test_missing_model_falls_back_to_passthrough(tmp_path: Path):
    missing_pt = tmp_path / "does_not_exist.pt"
    tracker = PersonTracker(model_path=str(missing_pt), backend="pytorch")
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    out = tracker.detect_and_track(frame)
    assert out == []
    assert tracker.active_backend == "passthrough"
    assert tracker.last_error


def test_missing_onnx_or_openvino_artifact_falls_back_to_pytorch(tmp_path: Path):
    src_pt = Path(DEFAULT_MODEL_PATH)
    if not src_pt.exists():
        pytest.skip("Default person-detector.pt not present")
    isolated_pt = tmp_path / "person-detector.pt"
    shutil.copy2(src_pt, isolated_pt)

    for req_backend in ("onnx", "openvino"):
        tracker = PersonTracker(model_path=str(isolated_pt), backend=req_backend)
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        out = tracker.detect_and_track(frame)
        assert isinstance(out, list)
        assert tracker.requested_backend == req_backend
        assert tracker.active_backend == "pytorch"


def test_invalid_backend_name_defaults_to_pytorch():
    tracker = PersonTracker(model_path=DEFAULT_MODEL_PATH, backend="cuda_invalid")
    assert tracker.requested_backend == "pytorch"


def test_pytorch_baseline_loads_and_infers():
    src_pt = Path(DEFAULT_MODEL_PATH)
    if not src_pt.exists():
        pytest.skip("Default person-detector.pt not present")
    tracker = PersonTracker(model_path=str(src_pt), backend="pytorch")
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    out = tracker.detect_and_track(frame)
    assert isinstance(out, list)
    assert tracker.active_backend == "pytorch"
