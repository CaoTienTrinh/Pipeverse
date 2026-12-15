from __future__ import annotations

import argparse
from pathlib import Path

from b1_manifest import run_manifest
from b3_key_validation import run_key_validation
from b4_coverage import run_coverage
from gate_b_common import DEFAULT_DATA_DIR, DEFAULT_EVIDENCE_DIR, DEFAULT_MANIFEST_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Gate B read-only audit pipeline (B1, B3, B4).")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--manifest-dir", type=Path, default=DEFAULT_MANIFEST_DIR)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument(
        "--only",
        nargs="+",
        choices=["b1", "b3", "b4"],
        default=["b1", "b3", "b4"],
        help="Select specific Gate B steps to run",
    )
    parser.add_argument("--sample", type=int, default=None, help="Row limit per source for B3/B4 dry-run")
    parser.add_argument("--skip-pkl-shape", action="store_true", help="Skip .pkl.xz row count in B1")
    args = parser.parse_args()

    if "b1" in args.only:
        run_manifest(args.data_dir, args.manifest_dir, args.skip_pkl_shape)
    if "b3" in args.only:
        run_key_validation(args.data_dir, args.evidence_dir / "b3_key_validation.json", args.sample)
    if "b4" in args.only:
        run_coverage(
            args.data_dir,
            args.evidence_dir / "b4_coverage.csv",
            args.evidence_dir / "b4_coverage.json",
            args.sample,
        )


if __name__ == "__main__":
    main()