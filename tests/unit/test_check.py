import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import check
import pytest

AT = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
DOCS = "https://lemoncode.ai/docs"
COMPANY = "https://withspecific.com/"


def record(url: str = DOCS, status: int = 200, age: timedelta = timedelta(0)) -> check.Check:
    return check.Check(time=check.stamp(AT - age), url=url, status=status, ms=120)


def curl_result(stdout: str, stderr: str = "", code: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=["curl"], returncode=code, stdout=stdout, stderr=stderr)


def page(records: list[check.Check], incidents: str = "") -> str:
    return check.render(records, incidents, AT, check.TEMPLATE.read_text(encoding="utf-8"))


def every_service_up() -> list[check.Check]:
    return [record(url) for _, url in check.SERVICES]


def test_probe_records_the_http_status_and_the_response_time_in_milliseconds() -> None:
    with mock.patch("subprocess.run", return_value=curl_result("200 0.211580")):
        result = check.probe(DOCS, AT)
    assert result == {"time": "2026-12-01T12:00:00Z", "url": DOCS, "status": 200, "ms": 212}


def test_probe_asks_curl_for_that_one_url_with_a_20_second_limit_and_no_redirects() -> None:
    with mock.patch("subprocess.run", return_value=curl_result("200 0.1")) as run:
        check.probe(DOCS, AT)
    args = run.call_args.args[0]
    assert args[0] == "curl"
    assert args[args.index("--max-time") + 1] == "20"
    assert args[-2:] == ["--url", DOCS]
    assert not {"-L", "--location", "--location-trusted"} & set(args)


def test_a_url_that_never_answers_is_recorded_as_down_and_the_curl_error_is_logged(
    capsys: pytest.CaptureFixture[str],
) -> None:
    timeout = curl_result("000 20.001234", "curl: (28) Operation timed out after 20001 ms", 28)
    with mock.patch("subprocess.run", return_value=timeout):
        result = check.probe(DOCS, AT)
    assert (result["status"], result["ms"]) == (0, 20001)
    assert not check.is_up(result)
    assert "Operation timed out" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("status", "up"),
    [(200, True), (204, True), (299, True), (301, False), (404, False), (503, False), (0, False)],
)
def test_only_an_http_2xx_answer_counts_as_up(status: int, up: bool) -> None:
    assert check.is_up(record(status=status)) is up


def test_history_keeps_30_days_and_drops_anything_older() -> None:
    kept = [record(age=timedelta(days=29, hours=23)), record()]
    assert check.keep_recent([record(age=timedelta(days=30)), *kept], AT) == kept


def test_history_is_written_one_check_per_line_and_reads_back_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    records = [record(), record(status=503)]
    path.write_text(check.dump(records), encoding="utf-8")
    assert check.load(path) == records
    assert path.read_text(encoding="utf-8").splitlines()[1] == (
        '{"time": "2026-12-01T12:00:00Z", "url": "https://lemoncode.ai/docs", "status": 200, '
        '"ms": 120},'
    )


def test_a_missing_history_file_starts_an_empty_history(tmp_path: Path) -> None:
    assert check.load(tmp_path / "history.json") == []


def test_uptime_is_the_share_of_up_checks_inside_each_window() -> None:
    checks = [
        record(status=503, age=timedelta(days=3)),
        record(status=503, age=timedelta(hours=2)),
        record(age=timedelta(hours=1)),
        record(age=timedelta(minutes=30)),
        record(),
    ]
    assert check.uptime(checks, AT, timedelta(hours=24)) == "75.00%"
    assert check.uptime(checks, AT, timedelta(days=7)) == "60.00%"


def test_the_page_says_all_systems_operational_when_every_service_is_up() -> None:
    html = page(every_service_up())
    assert '<p class="banner up">All systems operational</p>' in html
    assert html.count("<strong>Up</strong>") == len(check.SERVICES)
    assert "Updated 2026-12-01 12:00 UTC" in html
    assert "2026-12-01T12:00:00Z" in html


def test_the_page_names_every_service_that_is_down_and_why() -> None:
    html = page([*every_service_up(), record(DOCS, 503), record(COMPANY, 0)])
    assert '<p class="banner down">Down: Lemon Code docs, Specific Labs website</p>' in html
    assert html.count("<strong>Down</strong>") == 2
    assert "HTTP 503, 120 ms" in html
    assert "No response" in html
    assert html.count("50.00%") == 4


def test_incidents_show_headings_updates_and_text_but_not_comments() -> None:
    markdown = (
        "# Incidents\n\n<!--\n## Example that must stay hidden\n-->\n\n"
        "## 2026-12-01 14:20 UTC: Lemon Code docs unavailable\n"
        "- 15:05 UTC Resolved\n- 14:20 UTC Investigating\nNo data was affected.\n"
    )
    assert check.incidents_html(markdown) == (
        "<h3>2026-12-01 14:20 UTC: Lemon Code docs unavailable</h3>\n"
        "<ul>\n<li>15:05 UTC Resolved</li>\n<li>14:20 UTC Investigating</li>\n</ul>\n"
        "<p>No data was affected.</p>"
    )


@pytest.mark.parametrize(
    "markdown",
    ["## <script>alert(1)</script>", "- <img src=x onerror=alert(1)>", '<a href="x">link</a>'],
)
def test_incident_text_is_shown_as_text_and_never_as_html(markdown: str) -> None:
    rendered = check.incidents_html(markdown)
    assert "<script" not in rendered and "<img" not in rendered and "<a " not in rendered
    assert "&lt;" in rendered


def test_an_incident_file_with_no_entries_says_no_incidents_reported() -> None:
    assert check.incidents_html("# Incidents\n\n<!--\nNewest first.\n-->\n") == check.NO_INCIDENTS
