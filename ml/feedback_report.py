"""Summarize the feedback file written by POST /feedback (contract v1.5 section 1b).

Prints totals, agreement per model version and the most common corrections. It never prints
or returns stored customer text, only whether a record had any. Lines that do not match the
record format are skipped and counted, so a damaged or hand-edited file still gives a report.

    python -m ml.feedback_report
    python -m ml.feedback_report --path data/feedback/feedback.jsonl --top 20
    python -m ml.feedback_report --json
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = REPO_ROOT / "data/feedback/feedback.jsonl"
LABELS = frozenset(json.loads((REPO_ROOT / "docs/contract-labels.json").read_text(encoding="utf-8")))
REQUIRED = {"ts", "model_version", "predicted", "correct"}
MAX_MODEL_VERSION_CHARS = 100


def _parse(line: str):
    """Return (record, aware timestamp) for a valid line, else None."""
    try:
        record = json.loads(line)
    except ValueError:
        return None
    if not isinstance(record, dict) or not REQUIRED <= set(record) <= REQUIRED | {"text"}:
        return None
    if not all(isinstance(record[k], str) for k in REQUIRED):
        return None
    if "text" in record and not isinstance(record["text"], str):
        return None
    if record["predicted"] not in LABELS or record["correct"] not in LABELS:
        return None
    if not 1 <= len(record["model_version"]) <= MAX_MODEL_VERSION_CHARS:
        return None
    try:
        ts = datetime.fromisoformat(record["ts"])
    except ValueError:
        return None
    if ts.utcoffset() is None:
        return None
    return record, ts


def summarize(lines: Iterable[str], top: int = 10) -> dict:
    """Aggregate feedback lines. The result holds counts, labels and versions, never text."""
    records = skipped = agreed = with_text = 0
    first = last = None
    per_version: Counter = Counter()
    agreed_per_version: Counter = Counter()
    corrections: Counter = Counter()
    for line in lines:
        if not line.strip():
            continue
        parsed = _parse(line)
        if parsed is None:
            skipped += 1
            continue
        record, ts = parsed
        records += 1
        with_text += "text" in record
        version = record["model_version"]
        per_version[version] += 1
        if record["predicted"] == record["correct"]:
            agreed += 1
            agreed_per_version[version] += 1
        else:
            corrections[(record["predicted"], record["correct"])] += 1
        if first is None or ts < first[0]:
            first = (ts, record["ts"])
        if last is None or ts > last[0]:
            last = (ts, record["ts"])

    by_count = sorted(per_version.items(), key=lambda kv: (-kv[1], kv[0]))
    shown, rest = by_count[:top], by_count[top:]
    return {
        "records": records,
        "skipped": skipped,
        "with_text": with_text,
        "agreed": agreed,
        "first_ts": first[1] if first else None,
        "last_ts": last[1] if last else None,
        "versions": [{"model_version": v, "records": n, "agreed": agreed_per_version[v]} for v, n in shown],
        "other_versions": {"versions": len(rest), "records": sum(n for _, n in rest)} if rest else None,
        "corrections": [
            {"predicted": p, "correct": c, "count": n}
            for (p, c), n in sorted(corrections.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
        ],
    }


def _safe(value: str) -> str:
    """Model versions come from clients; escape control characters before printing them."""
    return json.dumps(value, ensure_ascii=False)[1:-1]


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def format_report(s: dict) -> str:
    out = [
        "Feedback report",
        f"records: {s['records']}",
        f"skipped malformed lines: {s['skipped']}",
        f"with stored text: {s['with_text']}",
    ]
    if s["first_ts"]:
        out.append(f"period: {s['first_ts']} to {s['last_ts']}")
    out.append(f"agreement: {s['agreed']} of {s['records']} ({_pct(s['agreed'], s['records'])})")
    if s["versions"]:
        out += ["", "By model version", "  records  agreed  agreement  model_version"]
        for v in s["versions"]:
            out.append(
                f"  {v['records']:>7}  {v['agreed']:>6}  {_pct(v['agreed'], v['records']):>9}  {_safe(v['model_version'])}"
            )
        if s["other_versions"]:
            o = s["other_versions"]
            out.append(f"  ({o['versions']} other versions, {o['records']} records)")
    if s["corrections"]:
        out += ["", "Most common corrections (predicted -> correct)"]
        width = len(str(s["corrections"][0]["count"]))
        for c in s["corrections"]:
            out.append(f"  {c['count']:>{width}}  {c['predicted']} -> {c['correct']}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize the feedback file (never prints customer text).")
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH, help="feedback JSONL file")
    parser.add_argument("--top", type=int, default=10, help="rows to show per table (default 10)")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = parser.parse_args(argv)
    if args.top < 1:
        parser.error("--top must be at least 1")
    if not args.path.is_file():
        print(f"no feedback file at {args.path}", file=sys.stderr)
        return 1
    with args.path.open(encoding="utf-8", errors="replace") as f:
        summary = summarize(f, top=args.top)
    print(json.dumps(summary, indent=2) if args.json else format_report(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
