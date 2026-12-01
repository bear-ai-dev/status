import html
import json
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from string import Template
from typing import TypedDict

SERVICES = (
    ("Specific Marketplace", "https://usespecific.com/"),
    ("Lemon Code website", "https://lemoncode.ai/"),
    ("Lemon Code docs", "https://lemoncode.ai/docs"),
    ("Specific Labs website", "https://withspecific.com/"),
)
TIMEOUT_SECONDS = 20
KEEP = timedelta(days=30)
HISTORY = Path("data/history.json")
PAGE = Path("index.html")
INCIDENTS = Path("incidents.md")
TEMPLATE = Path(__file__).resolve().with_name("template.html")
NO_INCIDENTS = '<p class="muted">No incidents reported.</p>'
ROW = Template(
    '<tr><th scope="row"><a href="$url">$name</a></th>'
    '<td class="$state"><strong>$label</strong><span class="muted">$detail</span></td>'
    '<td data-label="Last check">$checked</td><td data-label="24 h uptime">$day</td>'
    '<td data-label="7 d uptime">$week</td></tr>'
)


class Check(TypedDict):
    time: str
    url: str
    status: int
    ms: int


def stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def readable(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def checked_at(check: Check) -> datetime:
    return datetime.fromisoformat(check["time"])


def is_up(check: Check) -> bool:
    return 200 <= check["status"] < 300


def probe(url: str, at: datetime) -> Check:
    result = subprocess.run(
        [
            "curl",
            "--silent",
            "--show-error",
            "--proto",
            "=https",
            "--max-time",
            str(TIMEOUT_SECONDS),
            "--output",
            "/dev/null",
            "--write-out",
            "%{http_code} %{time_total}",
            "--url",
            url,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    code, seconds = result.stdout.split()
    print(f"{url} {code} {seconds}s {result.stderr.strip()}".rstrip())
    return Check(time=stamp(at), url=url, status=int(code), ms=round(float(seconds) * 1000))


def load(path: Path) -> list[Check]:
    records: list[Check] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return records


def dump(records: list[Check]) -> str:
    return "[\n" + ",\n".join(json.dumps(record) for record in records) + "\n]\n"


def keep_recent(records: list[Check], at: datetime) -> list[Check]:
    return [record for record in records if checked_at(record) > at - KEEP]


def uptime(checks: list[Check], at: datetime, window: timedelta) -> str:
    inside = [is_up(check) for check in checks if checked_at(check) > at - window]
    return f"{100 * sum(inside) / len(inside):.2f}%"


def row(name: str, url: str, checks: list[Check], at: datetime) -> str:
    last = checks[-1]
    up = is_up(last)
    return ROW.substitute(
        url=html.escape(url),
        name=html.escape(name),
        state="up" if up else "down",
        label="Up" if up else "Down",
        detail=f"HTTP {last['status']}, {last['ms']} ms" if last["status"] else "No response",
        checked=readable(checked_at(last)),
        day=uptime(checks, at, timedelta(hours=24)),
        week=uptime(checks, at, timedelta(days=7)),
    )


def incident_line(line: str) -> str:
    if line.startswith("## "):
        return f"<h3>{html.escape(line[3:])}</h3>"
    if line.startswith("- "):
        return f"<li>{html.escape(line[2:])}</li>"
    return f"<p>{html.escape(line)}</p>"


def incidents_html(markdown: str) -> str:
    text = re.sub(r"<!--.*?-->", "", markdown, flags=re.DOTALL)
    lines = [line.strip() for line in text.splitlines()]
    body = "\n".join(incident_line(line) for line in lines if line and not line.startswith("# "))
    return re.sub(r"(?:<li>.*</li>\n?)+", r"<ul>\n\g<0></ul>\n", body) or NO_INCIDENTS


def render(records: list[Check], incidents: str, at: datetime, template: str) -> str:
    checks = {url: [record for record in records if record["url"] == url] for _, url in SERVICES}
    down = [name for name, url in SERVICES if not is_up(checks[url][-1])]
    return Template(template).substitute(
        state="down" if down else "up",
        headline=f"Down: {', '.join(down)}" if down else "All systems operational",
        rows="\n".join(row(name, url, checks[url], at) for name, url in SERVICES),
        incidents=incidents_html(incidents),
        updated=readable(at),
        updated_iso=stamp(at),
    )


def main() -> None:
    at = datetime.now(UTC).replace(microsecond=0)
    template = TEMPLATE.read_text(encoding="utf-8")
    incidents = INCIDENTS.read_text(encoding="utf-8")
    records = keep_recent(load(HISTORY) + [probe(url, at) for _, url in SERVICES], at)
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(dump(records), encoding="utf-8")
    PAGE.write_text(render(records, incidents, at, template), encoding="utf-8")


if __name__ == "__main__":
    main()
