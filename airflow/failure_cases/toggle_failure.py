from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR.parent))

try:
    from .scenarios import (
        DEFAULT_FLAGS_JSON,
        DEFAULT_SALES_CSV,
        ENV_FLAG_MAP,
        write_sales_csv,
    )
except ImportError:
    from failure_cases.scenarios import (  # type: ignore[no-redef]
        DEFAULT_FLAGS_JSON,
        DEFAULT_SALES_CSV,
        ENV_FLAG_MAP,
        write_sales_csv,
    )


def _read_flags(flags_path: Path) -> dict[str, bool]:
    if flags_path.exists():
        try:
            data = json.loads(flags_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {k: bool(v) for k, v in data.items()}
        except (OSError, json.JSONDecodeError):
            pass
    return {code: False for code in ENV_FLAG_MAP}


def _save_flags(flags: dict[str, bool], flags_path: Path) -> None:
    flags_path.parent.mkdir(parents=True, exist_ok=True)
    flags_path.write_text(json.dumps(flags, indent=2, sort_keys=True), encoding="utf-8")


def set_scenario_state(
    code: str,
    enabled: bool,
    *,
    flags_path: Path = DEFAULT_FLAGS_JSON,
    csv_path: Path = DEFAULT_SALES_CSV,
) -> dict[str, bool]:
    norm = code.strip().upper()
    if norm not in ENV_FLAG_MAP:
        raise ValueError(f"Unsupported scenario '{code}'. Valid codes: {sorted(ENV_FLAG_MAP)}")

    flags = _read_flags(flags_path)
    flags[norm] = enabled
    _save_flags(flags, flags_path)

    if norm == "E-01":
        write_sales_csv(corrupt_e01=enabled, csv_path=csv_path)

    return flags


def reset_all_scenarios(
    *,
    flags_path: Path = DEFAULT_FLAGS_JSON,
    csv_path: Path = DEFAULT_SALES_CSV,
) -> dict[str, bool]:
    flags = {code: False for code in ENV_FLAG_MAP}
    _save_flags(flags, flags_path)
    write_sales_csv(corrupt_e01=False, csv_path=csv_path)
    return flags


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Toggle Pipeverse Demo Failure Scenarios (E-01 .. E-04) without restarting Docker."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="Show active failure flags")
    group.add_argument("--enable", metavar="CODE", help="Enable failure scenario (E-01..E-04)")
    group.add_argument("--fix", metavar="CODE", help="Disable/fix failure scenario (E-01..E-04)")
    group.add_argument("--reset-all", action="store_true", help="Disable all failures and restore clean CSV")

    args = parser.parse_args()
    if args.status:
        print(json.dumps(_read_flags(DEFAULT_FLAGS_JSON), indent=2))
    elif args.enable:
        updated = set_scenario_state(args.enable, True)
        print(f"Enabled {args.enable.upper()}: {json.dumps(updated)}")
    elif args.fix:
        updated = set_scenario_state(args.fix, False)
        print(f"Fixed/Disabled {args.fix.upper()} (Retry ready): {json.dumps(updated)}")
    elif args.reset_all:
        updated = reset_all_scenarios()
        print(f"Reset all scenarios to clean state: {json.dumps(updated)}")


if __name__ == "__main__":
    main()
