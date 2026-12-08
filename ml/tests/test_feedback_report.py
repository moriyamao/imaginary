"""Offline feedback report (ml/feedback_report.py), written before the implementation."""
import json

import pytest
from fastapi.testclient import TestClient

from ml.feedback_report import format_report, main, summarize

SECRET = "my card 4111111111111111 was stolen, my name is Ana"


def rec(predicted, correct, version="v1", ts="2026-12-08T10:00:00+00:00", **extra):
    return json.dumps({"ts": ts, "model_version": version, "predicted": predicted, "correct": correct, **extra})


GOOD = [
    rec("card_arrival", "card_arrival"),
    rec("card_arrival", "card_delivery_estimate", ts="2026-12-08T11:00:00+00:00"),
    rec("card_arrival", "card_delivery_estimate", ts="2026-12-07T09:00:00+00:00"),
    rec("lost_or_stolen_card", "lost_or_stolen_card", version="v2", text=SECRET),
    rec("top_up_failed", "top_up_reverted", version="v2", ts="2026-12-09T08:30:00+00:00"),
]


def test_counts_agreement_and_corrections():
    s = summarize(GOOD)
    assert s["records"] == 5 and s["skipped"] == 0 and s["with_text"] == 1
    assert s["agreed"] == 2
    assert s["first_ts"] == "2026-12-07T09:00:00+00:00"
    assert s["last_ts"] == "2026-12-09T08:30:00+00:00"
    assert s["versions"] == [
        {"model_version": "v1", "records": 3, "agreed": 1},
        {"model_version": "v2", "records": 2, "agreed": 1},
    ]
    assert s["corrections"] == [
        {"predicted": "card_arrival", "correct": "card_delivery_estimate", "count": 2},
        {"predicted": "top_up_failed", "correct": "top_up_reverted", "count": 1},
    ]


@pytest.mark.parametrize("line", [
    "{not json",
    "[1, 2]",
    '"a string"',
    json.dumps({"model_version": "v1", "predicted": "card_arrival", "correct": "card_arrival"}),  # no ts
    rec("card_arrival", "not_a_label"),
    rec("Card_Arrival", "card_arrival"),
    rec("card_arrival", "card_arrival", version=""),
    rec("card_arrival", "card_arrival", version="x" * 101),
    rec("card_arrival", "card_arrival", ts="yesterday"),
    json.dumps({"ts": "2026-12-08T10:00:00+00:00", "model_version": 3, "predicted": "card_arrival", "correct": "card_arrival"}),
    rec("card_arrival", "card_arrival", text=5),
])
def test_malformed_lines_are_skipped_and_counted(line):
    s = summarize([GOOD[0], line, GOOD[1]])
    assert s["records"] == 2 and s["skipped"] == 1


def test_blank_lines_are_ignored():
    s = summarize(["", GOOD[0], "   ", "\n"])
    assert s["records"] == 1 and s["skipped"] == 0


def test_empty_input():
    s = summarize([])
    assert s["records"] == 0 and s["agreed"] == 0 and s["versions"] == [] and s["corrections"] == []
    assert s["first_ts"] is None and s["last_ts"] is None
    assert "records: 0" in format_report(s)  # no division by zero


def test_report_text_never_includes_customer_text():
    out = format_report(summarize(GOOD))
    assert "4111111111111111" not in out and "Ana" not in out
    assert "records: 5" in out
    assert "with stored text: 1" in out
    assert "card_arrival -> card_delivery_estimate" in out
    assert "40.0%" in out  # 2 of 5 agreed


def test_json_output_never_includes_customer_text(tmp_path, capsys):
    path = tmp_path / "fb.jsonl"
    path.write_text("\n".join(GOOD) + "\n", encoding="utf-8")
    assert main(["--path", str(path), "--json"]) == 0
    out = capsys.readouterr().out
    assert "4111111111111111" not in out
    assert json.loads(out)["records"] == 5


def test_model_version_control_characters_are_escaped():
    evil = "v1\x1b[2J\x1b]0;pwned\x07\r\nFAKE LINE"
    out = format_report(summarize([rec("card_arrival", "card_arrival", version=evil)]))
    assert "\x1b" not in out and "\x07" not in out and "\r" not in out
    assert "FAKE LINE" in out and "\nFAKE LINE" not in out


def test_top_limits_correction_rows():
    lines = [rec("card_arrival", c) for c in ("card_delivery_estimate", "top_up_failed", "top_up_reverted")]
    assert len(summarize(lines, top=2)["corrections"]) == 2


def test_ties_are_ordered_by_name():
    lines = [rec("top_up_failed", "top_up_reverted"), rec("card_arrival", "top_up_failed")]
    assert [c["predicted"] for c in summarize(lines)["corrections"]] == ["card_arrival", "top_up_failed"]


def test_many_versions_are_capped_with_an_other_row():
    lines = [rec("card_arrival", "card_arrival", version=f"v{i:02d}") for i in range(15)]
    lines += [rec("card_arrival", "card_arrival", version="v14")] * 3
    s = summarize(lines, top=10)
    assert len(s["versions"]) == 10
    assert s["versions"][0] == {"model_version": "v14", "records": 4, "agreed": 4}
    assert s["other_versions"] == {"versions": 5, "records": 5}
    assert "5 other versions" in format_report(s)


def test_invalid_utf8_line_is_skipped(tmp_path, capsys):
    path = tmp_path / "fb.jsonl"
    path.write_bytes(GOOD[0].encode() + b"\n\xff\xfe broken\n" + GOOD[1].encode() + b"\n")
    assert main(["--path", str(path), "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["records"] == 2 and s["skipped"] == 1


def test_missing_file_is_an_error(tmp_path, capsys):
    assert main(["--path", str(tmp_path / "nope.jsonl")]) == 1
    assert "no feedback file" in capsys.readouterr().err


def test_reads_what_the_api_writes(tmp_path, monkeypatch, capsys):
    path = tmp_path / "feedback.jsonl"
    monkeypatch.setenv("FEEDBACK_PATH", str(path))
    monkeypatch.setenv("FEEDBACK_STORE_TEXT", "1")
    for name in ("API_KEY", "FEEDBACK_MAX_BYTES", "RATE_LIMIT_PER_MINUTE"):
        monkeypatch.delenv(name, raising=False)
    from api.main import create_app

    c = TestClient(create_app(backend="stub"))
    body = {"predicted": "card_arrival", "correct": "card_delivery_estimate", "model_version": "stub-0"}
    assert c.post("/feedback", json={**body, "text": SECRET}).status_code == 201
    assert c.post("/feedback", json={**body, "correct": "card_arrival"}).status_code == 201
    assert main(["--path", str(path)]) == 0
    out = capsys.readouterr().out
    assert "records: 2" in out and "skipped malformed lines: 0" in out
    assert "with stored text: 1" in out
    assert "stub-0" in out
    assert "4111111111111111" not in out
