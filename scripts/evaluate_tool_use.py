"""Run a small, repeatable local tool-selection evaluation against Axion."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from axion_agent.config import Settings
from axion_agent.model import create_model, default_system_prompt, parse_tool_calls


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="benchmarks/tool_use_v0.json")
    parser.add_argument("--output", default="axion_tool_use_eval.json")
    args = parser.parse_args()
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    model = create_model(Settings.from_environment())
    rows = []
    durations = []
    for case in cases:
        started = time.perf_counter()
        response = model.generate([
            {"role": "system", "content": default_system_prompt()},
            {"role": "user", "content": case["task"]},
        ])
        elapsed_ms = (time.perf_counter() - started) * 1000
        durations.append(elapsed_ms)
        calls = parse_tool_calls(response)
        observed = [call["name"] for call in calls]
        expected = case["expected_tool"]
        valid_choice = observed[0] if observed else None
        rows.append({
            "id": case["id"],
            "expected_tool": expected,
            "observed_tools": observed,
            "first_choice_correct": valid_choice == expected,
            "latency_ms": round(elapsed_ms, 1),
            "raw_response": response,
        })
        print(f"{case['id']}: expected={expected!r} observed={valid_choice!r}")

    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "adapter": Settings.from_environment().adapter_id,
        "backend": Settings.from_environment().backend,
        "case_count": len(rows),
        "first_choice_accuracy": sum(row["first_choice_correct"] for row in rows) / max(len(rows), 1),
        "required_tool_accuracy": sum(
            bool(row["observed_tools"]) and row["expected_tool"] == row["observed_tools"][0]
            for row in rows if row["expected_tool"] is not None
        ) / max(sum(row["expected_tool"] is not None for row in rows), 1),
        "false_tool_calls_on_no_tool_cases": sum(
            row["expected_tool"] is None and bool(row["observed_tools"]) for row in rows
        ),
        "mean_latency_ms": round(sum(durations) / max(len(durations), 1), 1),
        "cases": rows,
        "limitations": "Small smoke benchmark; not a broad capability, safety, or model-comparison claim.",
    }
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nFirst-choice accuracy: {report['first_choice_accuracy']:.1%} ({len(rows)} cases)")
    print(f"Local report: {destination.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
