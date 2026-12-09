"""Render profile cards from the public GitHub activity and repository listings."""

import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

OWNER = "tedy69"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
WIDTH = 800
PANEL = "#161d34"
BORDER = "#303b5a"
INK = "#f5f2fb"
MUTED = "#b7c2e0"
FONT = "Arial, Helvetica, sans-serif"
LEVELS = ("#2a3551", "#1e5147", "#28745c", "#55ab81", "#91d8a3")
ONE_DAY = timedelta(days=1)
YEAR_DAYS = 365


@dataclass(frozen=True)
class Day:
    date: date
    count: int
    level: int


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.tooltip = None
        self.tooltip_text = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "td" and "data-date" in attributes and "data-level" in attributes:
            self.cells[attributes["id"]] = (
                date.fromisoformat(attributes["data-date"]),
                int(attributes["data-level"]),
            )
        if tag == "tool-tip" and attributes.get("for", "").startswith("contribution-day-component-"):
            self.tooltip = attributes["for"]
            self.tooltip_text = []

    def handle_data(self, data):
        if self.tooltip:
            self.tooltip_text.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tooltip:
            match = re.match(r"(No|[0-9,]+) contributions? on ", "".join(self.tooltip_text).strip())
            if match:
                value = match.group(1)
                self.counts[self.tooltip] = 0 if value == "No" else int(value.replace(",", ""))
            self.tooltip = None


def fetch(url, headers=None):
    request = Request(url, headers={
        "User-Agent": f"{OWNER}-profile-readme",
        "Accept-Language": "en",
        **(headers or {}),
    })
    with urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8")


def load_calendar():
    parser = CalendarParser()
    parser.feed(fetch(f"https://github.com/users/{OWNER}/contributions"))
    # GitHub can include extra days to align the start of the graph to Sunday.
    cells = sorted((day, level, cell) for cell, (day, level) in parser.cells.items())[-YEAR_DAYS:]
    today = datetime.now(timezone.utc).date()
    if not (
        len(cells) == YEAR_DAYS
        and today - ONE_DAY <= cells[-1][0] <= today
        and all(right[0] - left[0] == ONE_DAY for left, right in zip(cells, cells[1:]))
        and all(0 <= level < len(LEVELS) and cell in parser.counts for _, level, cell in cells)
    ):
        raise ValueError("GitHub returned an incomplete or stale contribution calendar.")
    return [Day(day, parser.counts[cell], level) for day, level, cell in cells]


def load_repos():
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    repos = []
    page = 1
    while True:
        batch = json.loads(fetch(
            f"https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100&page={page}",
            headers,
        ))
        repos.extend(batch)
        if len(batch) < 100:
            return repos
        page += 1


def rect(x, y, width, height, fill, radius=0, stroke=None):
    attrs = f' stroke="{stroke}"' if stroke else ""
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}"'
        f' rx="{radius}" fill="{fill}"{attrs}/>'
    )


def label(x, y, value, size, *, fill=INK, bold=False, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-family="{FONT}" font-size="{size}"'
        f' font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(str(value))}</text>'
    )


def icon(x, y, path, color):
    return (
        f'<path transform="translate({x} {y})" d="{path}" fill="none" stroke="{color}"'
        ' stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def svg(title, description, height, elements):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}"'
        f' viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="title desc">',
        f"<title id=\"title\">{escape(title)}</title>",
        f"<desc id=\"desc\">{escape(description)}</desc>",
        rect(0.5, 0.5, WIDTH - 1, height - 1, PANEL, 17.5, BORDER),
        *elements,
        "</svg>",
        "",
    ])


def render_stats(days, repos):
    streak = longest = 0
    for day in days:
        streak = streak + 1 if day.count else 0
        longest = max(streak, longest)
    if not days[-1].count:
        for day in reversed(days[:-1]):
            if not day.count:
                break
            streak += 1

    owned = [repo for repo in repos if not repo["fork"]]
    cards = [
        (sum(day.count for day in days), "Contributions", "Last year", "#233f6a", "#a9c7fd",
         "M2 4h15v13H2zM5 2v5m9-5v5M2 9h15"),
        (streak, "Current streak", "Days", "#214e48", "#a2e1c9",
         "M10 2c1 5 6 6 6 11a6 6 0 1 1-12 0c0-3 2-5 4-7v4c2-1 3-4 2-8z"),
        (longest, "Longest streak", "Days in the last year", "#5c432d", "#ffd39e",
         "M6 2h7v5a3.5 3.5 0 0 1-7 0zM6 4H2v2a4 4 0 0 0 4 4m7-6h4v2a4 4 0 0 1-4 4m-3.5 1v5m-4 1h8"),
        (sum(bool(day.count) for day in days), "Active days", "Last year", "#473869", "#d9c6ff",
         "M3 15V11m6 4V7m6 8V3M1 17h17"),
    ]
    totals = [
        (len(repos), "Public repos", "#25485d", "#a4dcef", "M2 5h6l2 2h7v9H2z"),
        (sum(repo["stargazers_count"] for repo in owned), "Stars earned", "#582f47", "#ffc1d7",
         "M9.5 2l2.4 5 5.6.8-4 4 .9 5.6-4.9-2.7-5 2.7 1-5.6-4-4 5.6-.8z"),
        (sum(repo["forks_count"] for repo in owned), "Forks received", "#244c43", "#a5e0b7",
         "M4 4h.01m11 0h.01M9.5 16h.01M4 6v2a3 3 0 0 0 3 3h5a3 3 0 0 0 3-3V6m-5.5 5v3"),
    ]
    latest = days[-1].date
    updated = f"Through {latest:%b} {latest.day}, {latest.year}"
    elements = [label(22, 43, "On GitHub", 30, bold=True), label(778, 42, updated, 16, fill=MUTED, anchor="end")]
    for column, (number, name, period, fill, accent, path) in enumerate(cards):
        x = 22 + 192 * column
        elements.extend([
            rect(x, 62, 180, 122, fill, 12),
            icon(x + 147, 76, path, accent),
            label(x + 14, 112, f"{number:,}", 38, bold=True),
            label(x + 15, 143, name, 18, bold=True),
            label(x + 15, 165, period, 15, fill=accent),
        ])
    for column, (number, name, fill, accent, path) in enumerate(totals):
        x = 22 + 256 * column
        value = f"{number:,}"
        value_size = min(28, 112 // len(value))
        name_x = x + 54 + round(len(value) * value_size * 0.55)
        elements.extend([
            rect(x, 197, 244, 52, fill, 10),
            icon(x + 14, 213, path, accent),
            label(x + 44, 232, value, value_size, bold=True),
            label(name_x, 229, name, 16, fill=accent),
        ])
    description = ", ".join(
        [f"{number:,} {name.lower()} ({period.lower()})" for number, name, period, *_ in cards]
        + [f"{number:,} {name.lower()}" for number, name, *_ in totals]
    )
    return svg("On GitHub", f"{description}. {updated}.", 271, elements)


def render_calendar(days):
    recent = days[-26 * 7:]
    count = sum(day.count for day in recent)
    elements = [
        label(24, 42, "Contribution activity", 30, bold=True),
        label(24, 72, f"{count:,} contributions in the last 26 weeks", 19, fill=MUTED),
    ]
    for row, name in [(0, "Sun"), (2, "Tue"), (4, "Thu"), (6, "Sat")]:
        elements.append(label(47, 131 + row * 24, name, 13, fill=MUTED, anchor="end"))

    offset = (recent[0].date.weekday() + 1) % 7
    last_month_label = -100
    for index, day in enumerate(recent):
        col, row = divmod(index + offset, 7)
        x, y = 57 + col * 27, 116 + row * 24
        if (index == 0 or day.date.day == 1) and last_month_label + 43 <= x <= 752:
            elements.append(label(x, 105, day.date.strftime("%b"), 15, fill=MUTED))
            last_month_label = x
        elements.extend([
            f"<g><title>{day.date.isoformat()}: {day.count:,} contributions</title>",
            rect(x, y, 23, 20, LEVELS[day.level], 4),
        ])
        if day.count:
            value = day.count if day.count < 1000 else "1k+"
            text_color = INK if day.level < 3 else "#142e26"
            elements.append(label(x + 11.5, y + 14, value, 11, fill=text_color, bold=True, anchor="middle"))
        elements.append("</g>")

    elements.append(label(24, 312, "Each square is one day", 15, fill=MUTED))
    elements.append(label(610, 312, "Less", 14, fill=MUTED, anchor="end"))
    for index, color in enumerate(LEVELS):
        elements.append(rect(620 + index * 24, 298, 19, 17, color, 4))
    elements.append(label(775, 312, "More", 14, fill=MUTED, anchor="end"))
    return svg(
        "Contribution activity",
        f"{count:,} contributions from {recent[0].date.isoformat()} through {recent[-1].date.isoformat()}.",
        336,
        elements,
    )


def main():
    days = load_calendar()
    repos = load_repos()
    stats, calendar = render_stats(days, repos), render_calendar(days)
    (ASSETS / "github-stats.svg").write_text(stats, encoding="utf-8")
    (ASSETS / "contributions.svg").write_text(calendar, encoding="utf-8")


if __name__ == "__main__":
    main()
