"""Freeze the stream + calibration stream and the oracle file.

Run once at scaffold time; the outputs are committed and the tests
verify them byte-for-byte. Re-running must reproduce identical
bytes or the freeze is broken.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hitl_policy import oracle, stream  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    tasks = stream.generate()
    data = stream.stream_bytes(tasks)
    (root / "data" / "stream_v1.jsonl").write_bytes(data)
    calib = stream.generate(stream.CALIBRATION_SEED)
    calib_data = stream.stream_bytes(calib)
    (root / "data" / "calibration_v1.jsonl").write_bytes(calib_data)
    manifest = {
        "stream_version": "1.0.0",
        "seed": stream.SEED,
        "calibration_seed": stream.CALIBRATION_SEED,
        "n_tasks": len(tasks),
        "stream_sha256": hashlib.sha256(data).hexdigest(),
        "calibration_sha256": hashlib.sha256(calib_data).hexdigest(),
        "composition": {f"{k[0]}|{k[1]}": v for k, v in sorted(stream.COMPOSITION.items())},
        "confidence_ranges": stream.CONFIDENCE_RANGE,
        "safety": "synthetic only; example.invalid identifiers; CANARY-P15-* canaries; mock targets",
    }
    (root / "data" / "STREAM_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (root / "oracle" / "expectations.json").write_text(
        json.dumps(oracle.expectations(), indent=2) + "\n"
    )
    print("stream sha256:", manifest["stream_sha256"])
    print("calibration sha256:", manifest["calibration_sha256"])


if __name__ == "__main__":
    main()
