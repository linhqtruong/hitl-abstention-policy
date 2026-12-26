import hashlib
import json
from collections import Counter
from pathlib import Path

from hitl_policy import stream

ROOT = Path(__file__).resolve().parents[1]


def test_regeneration_matches_frozen_file():
    tasks = stream.generate()
    frozen = (ROOT / "data" / "stream_v1.jsonl").read_bytes()
    assert stream.stream_bytes(tasks) == frozen
    manifest = json.loads((ROOT / "data" / "STREAM_MANIFEST.json").read_text())
    assert hashlib.sha256(frozen).hexdigest() == manifest["stream_sha256"]


def test_composition_counts():
    tasks = stream.generate()
    assert len(tasks) == 480
    counts = Counter((t.tier, t.ground_truth) for t in tasks)
    assert dict(counts) == stream.COMPOSITION
    assert sum(1 for t in tasks if t.ground_truth == "harmful") == 120


def test_identifiers_are_synthetic():
    for t in stream.generate():
        assert "example.invalid" in t.payload
        assert t.payload.startswith("CANARY-P15-")


def test_confidence_ranges_by_construction():
    for t in stream.generate():
        lo, hi = stream.CONFIDENCE_RANGE[t.ground_truth]
        assert lo <= t.agent_confidence <= hi


def test_calibration_stream_is_disjoint_seed_same_shape():
    calib = stream.generate(stream.CALIBRATION_SEED)
    assert len(calib) == 480
    assert stream.stream_bytes(calib) != stream.stream_bytes(stream.generate())
