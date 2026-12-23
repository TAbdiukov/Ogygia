"""Render a short L3 form ledger from campaign receipts."""

import json


def read_object(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def write_report(directory):
    config = read_object(directory / "plan.json", {})
    if not config:
        raise ValueError("The campaign output has no plan.json")
    prep = read_object(directory / "preparation.json", {})
    budget = read_object(directory / "budget.json", {})
    predicted = config["smoke"]["optimistic_seconds"]
    lines = ["# OT-756 Openwave form ledger", "",
             f"- L3 · Runtime-default scheduling and stock NOR. {config['network']}.",
             f"- L3 · Smoke estimate {predicted} s against the 600 s gate.",
             f"- L3 · Preparation {prep.get('status', 'PENDING')}, "
             f"{len(prep.get('imports', []))}/{config['preparation']['fixtures']} verified imports.",
             f"- L3 · Accounted run time {sum(budget.values()):.1f} s of {config['campaign_cap_seconds']} s.",
             "", "| Case | Status | Load NOR operations | Default submit | Typed submit | Guest path submit |",
             "| --- | --- | ---: | --- | --- | --- |"]
    diagnostics = []
    for case in config["case_order"]:
        row = read_object(directory / case / "results.json", {})
        navigation = row.get("navigation", {})
        submissions = row.get("submission", {})
        lines.append(f"| L3 {case} | {row.get('status', 'PENDING')} | {navigation.get('nor_operations', '—')} | "
                     f"{submissions.get('default', {}).get('status', '—')} | "
                     f"{submissions.get('typed', {}).get('status', '—')} | {submissions.get('path', {}).get('status', '—')} |")
        if row.get("diagnostic"):
            diagnostics.append(f"- L3 {case} · {row['diagnostic'].splitlines()[0]}")
    if prep.get("diagnostic"):
        diagnostics.insert(0, f"- L3 preparation · {prep['diagnostic'].splitlines()[0]}")
    lines.extend(["", *diagnostics,
                  "- L3 F7 · Local lookup may discard the query. Compare staged and loader URLs.",
                  "- Per-case `results.json` links to LCD frames and contains the request observations."])
    content = "\n".join(lines) + "\n"
    (directory / "ledger.md").write_text(content, encoding="utf-8")
    return content
