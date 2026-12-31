"""Evaluate Linux metrics and write reports with explicit evidence states."""

import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

from .collect import FIELDS, NUMBER_FIELDS, collect
from .reporting import write_reports

DEFAULTS = {
    "cpu_percent": [80, 95],
    "ram_percent": [85, 95],
    "disk_percent": [75, 90],
    "temperature_c": [75, 90],
    "ecc_uncorrected": [1, 2],
    "kernel_errors": [1, 10],
}
STATUSES = ("PASS", "WARNING", "FAIL", "UNKNOWN", "SKIP", "INFO")


def numeric(value: object) -> bool:
    return type(value) in {int, float} and math.isfinite(value)


def config(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("Thresholds must be a JSON object")
    for key, pair in raw.items():
        if (
            key not in NUMBER_FIELDS
            or not isinstance(pair, list)
            or len(pair) != 2
            or not all(numeric(x) for x in pair)
            or pair[0] >= pair[1]
        ):
            raise ValueError(f"Invalid warning/fail thresholds for {key}")
    return raw


def evaluate(
    values: dict, rules: dict, unavailable: dict, smart_requested: bool
) -> list[dict]:
    rows = []
    for key in FIELDS:
        value = values.get(key)
        detail = ""
        if key == "smart_status" and not smart_requested:
            status, detail = "SKIP", "No SMART device selected"
        elif key == "smart_status" and value in {"PASS", "FAIL"}:
            status, detail = value, "Reported by smartctl or the offline input"
        elif value is None:
            status, detail = "UNKNOWN", unavailable.get(key, "No evidence supplied")
        elif key in rules:
            warning, fail = rules[key]
            status = (
                "FAIL" if value >= fail else "WARNING" if value >= warning else "PASS"
            )
            detail = f"Warning >= {warning}; fail >= {fail}"
        else:
            status, detail = "INFO", "Inventory metric without a threshold"
        rows.append(
            {"metric": key, "value": value, "status": status, "evidence": detail}
        )
    return rows


def load_demo(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(
        key not in FIELDS
        or (not numeric(value) if key in NUMBER_FIELDS else not isinstance(value, str))
        for key, value in data.items()
    ):
        raise ValueError("Offline input contains an unsupported or malformed metric")
    if "smart_status" in data and data["smart_status"] not in {"PASS", "FAIL"}:
        raise ValueError("Offline SMART status must be PASS or FAIL")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Linux health evidence")
    parser.add_argument("--demo", type=Path, help="Evaluate offline JSON metrics")
    parser.add_argument("--thresholds", type=Path)
    parser.add_argument("--disk", type=Path, default=Path("/"))
    parser.add_argument(
        "--smart-device", help="Opt-in local device path for smartctl -H"
    )
    parser.add_argument(
        "--compare", type=Path, help="Previous report.json from the same mode"
    )
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--interval", type=float, default=5.0)
    args = parser.parse_args(argv)
    if not 1 <= args.samples <= 120 or not 0.2 <= args.interval <= 3600:
        parser.error("Choose 1–120 samples and an interval of 0.2–3600 seconds")
    mode = "offline-demo" if args.demo else "linux-live"
    try:
        rules = (
            DEFAULTS | config(json.loads(args.thresholds.read_text()))
            if args.thresholds
            else DEFAULTS
        )
        previous = json.loads(args.compare.read_text()) if args.compare else None
        if previous is not None and (
            not isinstance(previous, dict)
            or previous.get("mode") != mode
            or not isinstance(previous.get("rows"), list)
            or any(
                not isinstance(row, dict) or "metric" not in row
                for row in previous["rows"]
            )
        ):
            raise ValueError("Comparison requires a report from the same mode")
        for sample in range(args.samples):
            if sample:
                time.sleep(args.interval)
            if args.demo:
                values, unavailable = load_demo(args.demo), {}
                smart_requested = "smart_status" in values
            else:
                evidence = collect(args.disk, args.smart_device)
                values, unavailable = evidence["values"], evidence["unavailable"]
                smart_requested = bool(args.smart_device)
            rows = evaluate(values, rules, unavailable, smart_requested)
            counts = Counter(row["status"] for row in rows)
            if previous is not None:
                by_metric = {
                    row["metric"]: row.get("value") for row in previous["rows"]
                }
                for row in rows:
                    old = by_metric.get(row["metric"])
                    row["delta"] = (
                        round(row["value"] - old, 3)
                        if numeric(old) and numeric(row["value"])
                        else None
                    )
            result = {
                "mode": mode,
                "note": f"Evidence mode: {mode}. Live readings are limited to the current Linux environment. "
                "UNKNOWN means evidence unavailable. A PASS applies to its configured threshold.",
                "summary": {status: counts[status] for status in STATUSES},
                "rows": rows,
            }
            out = (
                args.out / f"sample-{sample + 1:03d}" if args.samples > 1 else args.out
            )
            write_reports(
                out,
                "Linux System Health Checker",
                result,
                ["metric", "value", "status", "evidence"]
                + (["delta"] if previous else []),
                rows,
            )
            previous = result
            print(f"{mode}: {out / 'index.html'}")
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        print(f"Health check failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
