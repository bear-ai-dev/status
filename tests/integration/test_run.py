import json
import runpy
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check.py"
DOCS = "https://lemoncode.ai/docs"
COMPANY = "https://withspecific.com/"
EVERY_URL = [
    "https://usespecific.com/",
    "https://lemoncode.ai/",
    DOCS,
    COMPANY,
]


def fake_curl(args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
    if args[-1] == DOCS:
        return subprocess.CompletedProcess(args, 28, "000 20.000512", "curl: (28) timed out")
    return subprocess.CompletedProcess(args, 0, "200 0.250000", "")


def ago(age: timedelta) -> str:
    return (datetime.now(UTC) - age).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_script(folder: Path, incidents: str) -> tuple[list[dict[str, Any]], str]:
    (folder / "incidents.md").write_text(incidents, encoding="utf-8")
    with mock.patch("subprocess.run", side_effect=fake_curl) as curl:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert [call.args[0][-1] for call in curl.call_args_list] == EVERY_URL
    history = json.loads((folder / "data" / "history.json").read_text(encoding="utf-8"))
    return history, (folder / "index.html").read_text(encoding="utf-8")


def test_the_first_run_creates_the_history_and_a_page_with_no_incidents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    history, page = run_script(tmp_path, "# Incidents\n")
    assert [(check["url"], check["status"]) for check in history] == [
        (url, 0 if url == DOCS else 200) for url in EVERY_URL
    ]
    assert "Down: Lemon Code docs" in page
    assert "No incidents reported." in page
    assert "$" not in page


def test_a_later_run_appends_drops_checks_older_than_30_days_and_shows_incidents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    old = {"time": ago(timedelta(days=31)), "url": COMPANY, "status": 200, "ms": 90}
    earlier = {"time": ago(timedelta(hours=1)), "url": COMPANY, "status": 503, "ms": 80}
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "history.json").write_text(json.dumps([old, earlier]), encoding="utf-8")
    history, page = run_script(tmp_path, "# Incidents\n\n## 2026-12-01: Docs slow\n- Resolved\n")
    assert history[0] == earlier
    assert len(history) == 1 + len(EVERY_URL)
    assert "<h3>2026-12-01: Docs slow</h3>" in page
    assert "<li>Resolved</li>" in page
    assert page.count("50.00%") == 2
