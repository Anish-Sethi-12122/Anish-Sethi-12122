"""Original grid-routing engine for a GitHub contribution visualization.

All calculations happen at build time. The SVG contains only CSS animation;
no browser JavaScript, user tracking, or third-party service is required.
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from html import escape
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

Point = tuple[int, int]
Body = tuple[Point, ...]
START: Body = ((-1, 0), (-1, 1), (-1, 2), (-1, 3))
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
LEVELS = {
    "NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4,
}
LABELS = {
    "nearest": "Nearest First",
    "optimized": "Optimized",
    "sweep": "Sweep",
    "adaptive": "Adaptive",
    "rotation": "Daily Rotation",
}
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date weekday contributionCount contributionLevel
          }
        }
      }
    }
  }
}
"""


@dataclass(frozen=True)
class Cell:
    day: date
    count: int
    level: int


@dataclass(frozen=True)
class Calendar:
    width: int
    cells: dict[Point, Cell]

    @property
    def targets(self) -> set[Point]:
        return {point for point, cell in self.cells.items() if cell.count > 0}


@dataclass(frozen=True)
class Route:
    path: tuple[Point, ...]
    planner: str

    @property
    def moves(self) -> int:
        return len(self.path) - 1

    @property
    def turns(self) -> int:
        directions = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(self.path, self.path[1:])]
        return sum(a != b for a, b in zip(directions, directions[1:]))

    @property
    def score(self) -> tuple[int, int]:
        return self.moves, self.turns


def fetch_calendar(login: str, token: str) -> Calendar:
    data = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    request = Request("https://api.github.com/graphql", data=data, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "contribution-snake-router",
    })
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise RuntimeError("GitHub GraphQL returned errors: " + "; ".join(
            e.get("message", "unknown error") for e in payload["errors"]
        ))
    return parse_calendar(payload["data"]["user"]["contributionsCollection"]["contributionCalendar"])


def parse_calendar(data: dict) -> Calendar:
    weeks = data["weeks"]
    if not 1 <= len(weeks) <= 54:
        raise ValueError("Unexpected contribution calendar width")
    cells = {}
    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            y = int(day["weekday"])
            count = int(day["contributionCount"])
            level = LEVELS[day["contributionLevel"]]
            if not 0 <= y < 7 or count < 0 or bool(level) != bool(count):
                raise ValueError("Invalid contribution calendar cell")
            if (x, y) in cells:
                raise ValueError("Duplicate contribution calendar cell")
            cells[x, y] = Cell(date.fromisoformat(day["date"]), count, level)
    if not cells:
        raise ValueError("Empty contribution calendar response")
    return Calendar(len(weeks), cells)


def distance(a: Point, b: Point) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def initial_body(calendar: Calendar) -> Body:
    """Spawn at the border near the first active week, not across empty months."""
    if not calendar.targets:
        return START
    first_week = min(x for x, _ in calendar.targets)
    goals = [p for p in calendar.targets if p[0] == first_week]
    candidates = []
    for x, y in goals:
        for head, axes in [
            ((-1, y), ((0, 1), (0, -1))),
            ((calendar.width, y), ((0, 1), (0, -1))),
            ((x, -1), ((1, 0), (-1, 0))),
            ((x, 7), ((1, 0), (-1, 0))),
        ]:
            for dx, dy in axes:
                body = tuple((head[0] + i * dx, head[1] + i * dy) for i in range(4))
                if all(-1 <= a <= calendar.width and -1 <= b <= 7 for a, b in body):
                    candidates.append((distance(head, (x, y)), body))
    return min(candidates)[1]


def successors(body: Body, width: int):
    """Allow entry into the old tail cell because it vacates simultaneously."""
    x, y = body[0]
    for dx, dy in DIRECTIONS:
        point = x + dx, y + dy
        if (-1 <= point[0] <= width and -1 <= point[1] <= 7
                and point not in body[:-1]):
            yield (point,) + body[:-1]


def shortest_segment(body: Body, goals: set[Point], width: int) -> list[Point]:
    """BFS in (head + trailing body) state space, not just a point grid."""
    queue = deque([body])
    parent: dict[Body, Body | None] = {body: None}
    while queue:
        state = queue.popleft()
        if state[0] in goals:
            segment = []
            while parent[state] is not None:
                segment.append(state[0])
                state = parent[state]  # type: ignore[assignment]
            return segment[::-1]
        for next_body in successors(state, width):
            if next_body not in parent:
                parent[next_body] = state
                queue.append(next_body)
    raise RuntimeError("No collision-safe route to remaining contributions")


def travel(calendar: Calendar, planner: str, order: list[Point] | None = None) -> Route:
    remaining = calendar.targets
    body = initial_body(calendar)
    path = [body[0]]
    ordered = iter(order or ())
    while remaining:
        if order is None:
            goals = remaining
        else:
            goal = next((point for point in ordered if point in remaining), None)
            if goal is None:
                raise RuntimeError("Waypoint order omitted a contribution")
            goals = {goal}
        for point in shortest_segment(body, goals, calendar.width):
            body = (point,) + body[:-1]
            path.append(point)
            # Eat incidental contributions too, rather than revisiting them later.
            remaining.discard(point)
    route = Route(tuple(path), planner)
    validate_route(calendar, route)
    return route


def validate_route(calendar: Calendar, route: Route) -> None:
    body = initial_body(calendar)
    targets = calendar.targets
    eaten = set()
    if not route.path or route.path[0] != body[0]:
        raise ValueError("Route has the wrong starting point")
    for point in route.path[1:]:
        choices = list(successors(body, calendar.width))
        body = next((state for state in choices if state[0] == point), ())
        if not body:
            raise ValueError(f"Illegal move at {point}")
        if point in targets:
            eaten.add(point)
    if eaten != targets:
        raise ValueError("Route failed to eat every contribution cell")


def sweep_order(targets: set[Point]) -> list[Point]:
    return sorted(targets, key=lambda p: (p[0], p[1] if p[0] % 2 == 0 else -p[1]))


def greedy_order(targets: set[Point], alternate: bool = False, start: Point = START[0]) -> list[Point]:
    remaining = targets.copy()
    current = start
    order = []
    while remaining:
        current = min(remaining, key=lambda p: (distance(current, p),
                     (p[1], p[0]) if alternate else p))
        order.append(current)
        remaining.remove(current)
    return order


def two_opt(order: list[Point], start: Point = START[0]) -> list[Point]:
    """Open-path Manhattan 2-opt improvement (fixed start, free end)."""
    order = order.copy()
    n = len(order)
    for _ in range(60):
        best = (0, 0, 0)
        for i in range(n - 1):
            before = start if i == 0 else order[i - 1]
            for j in range(i + 1, n):
                delta = distance(before, order[j]) - distance(before, order[i])
                if j + 1 < n:
                    after = order[j + 1]
                    delta += distance(order[i], after) - distance(order[j], after)
                if delta < best[0]:
                    best = (delta, i, j)
        if best[0] >= 0:
            break
        _, i, j = best
        order[i:j + 1] = reversed(order[i:j + 1])
    return order


def exact_order(targets: set[Point], start: Point = START[0]) -> list[Point]:
    """Held-Karp DP: exact Manhattan waypoint order for at most 11 goals.

    The actual body-constrained route may differ from this abstract optimum.
    """
    points = sorted(targets)
    n = len(points)
    if n > 11:
        raise ValueError("Exact waypoint DP is limited to eleven goals")

    @lru_cache(maxsize=None)
    def cost(current: int, mask: int) -> int:
        if not mask:
            return 0
        here = start if current == n else points[current]
        return min(distance(here, points[j]) + cost(j, mask ^ (1 << j))
                   for j in range(n) if mask & (1 << j))

    mask = (1 << n) - 1
    current = n
    order = []
    while mask:
        here = start if current == n else points[current]
        current = min((j for j in range(n) if mask & (1 << j)),
                      key=lambda j: (distance(here, points[j]) + cost(j, mask ^ (1 << j)), j))
        order.append(points[current])
        mask ^= 1 << current
    return order


def plan_routes(calendar: Calendar, today: date) -> dict[str, Route]:
    nearest = travel(calendar, "nearest")
    sweep = travel(calendar, "sweep", sweep_order(calendar.targets))
    candidates = [nearest]
    start = initial_body(calendar)[0]
    orders = [
        two_opt(greedy_order(calendar.targets, start=start), start),
        two_opt(greedy_order(calendar.targets, alternate=True, start=start), start),
        two_opt(sweep_order(calendar.targets), start),
    ]
    if len(calendar.targets) <= 11:
        orders.append(exact_order(calendar.targets, start))
    seen = set()
    for order in orders:
        key = tuple(order)
        if key not in seen:
            seen.add(key)
            candidates.append(travel(calendar, "optimized", order))
    # Never regress from the nearest-first baseline. Select by measured moves,
    # then measured turns; a greedy result is a legitimate fallback.
    best = min(candidates, key=lambda route: route.score)
    optimized = Route(best.path, "optimized")
    modes = {"nearest": nearest, "optimized": optimized, "sweep": sweep}
    # Adaptive chooses the fewest actual moves, breaking ties by turns.
    # Rotate the tie preference daily so identical scores do not freeze variety.
    names = list(modes)
    offset = today.toordinal() % len(names)
    priority = names[offset:] + names[:offset]
    chosen = min(priority, key=lambda name: modes[name].score)
    modes["adaptive"] = Route(modes[chosen].path, chosen)
    rotating = names[offset]
    modes["rotation"] = Route(modes[rotating].path, rotating)
    return modes


PALETTES = {
    "light": {
        "box": "#ffffff", "border": "#dbe4ef", "text": "#0f172a", "muted": "#52647c",
        "levels": ["#e2e8f0", "#bfdbfe", "#60a5fa", "#2563eb", "#1e3a8a"],
        "head": "#0891b2", "body": ["#0ea5b4", "#20aebb", "#55c6c8"], "eye": "#ecfeff",
    },
    "dark": {
        "box": "#0d1117", "border": "#30363d", "text": "#e6edf3", "muted": "#8b9db5",
        "levels": ["#161b22", "#172554", "#1e40af", "#2563eb", "#60a5fa"],
        "head": "#67e8f9", "body": ["#40d9e9", "#20bcca", "#1099b2"], "eye": "#083344",
    },
}


def render_svg(calendar: Calendar, route: Route, mode: str, theme: str) -> str:
    """Render constant-speed orthogonal movement with CSS-only animation."""
    palette = PALETTES[theme]
    pitch = 16
    width = max(540, (calendar.width + 2) * pitch + 30)
    height = 190
    ox = (width - calendar.width * pitch) // 2 + pitch // 2
    oy = 59

    def xy(point: Point) -> tuple[int, int]:
        return ox + point[0] * pitch, oy + point[1] * pitch

    def translate(point: Point) -> str:
        x, y = xy(point)
        return f"translate({x}px,{y}px)"

    def pct(t: float) -> str:
        return f"{100 * t / duration:.5f}%"

    # At most 16 moves/second, with a short pause and fade before the loop resets.
    interval = 1 / 16
    motion = route.moves * interval
    duration = max(5.0, motion + 2.2)
    duration_css = f"{duration:.4f}s"
    fade_start, fade_end = duration - 0.8, duration - 0.15
    initial = initial_body(calendar)
    prefix = list(reversed(initial))
    history = prefix + list(route.path[1:])
    eaten_at = {}
    target_cells = calendar.targets
    for i, point in enumerate(route.path):
        if point in target_cells:
            eaten_at.setdefault(point, i)

    css = [
        f"text{{font-family:Arial,sans-serif;fill:{palette['text']}}}",
        f".muted{{fill:{palette['muted']}}}",
        f".snake{{animation:snake-visibility {duration_css} linear infinite}}",
        f"@keyframes snake-visibility{{0%,{pct(fade_start)}{{opacity:1}}"
        f"{pct(fade_end)},100%{{opacity:0}}}}",
    ]
    for segment in range(len(START)):
        positions = [history[len(START) - 1 - segment + i] for i in range(len(route.path))]
        keyframes = [f"{pct(i * interval)}{{transform:{translate(point)}}}"
                     for i, point in enumerate(positions)]
        keyframes.append(f"100%{{transform:{translate(positions[-1])}}}")
        css.append(f".segment{segment}{{animation:move{segment} {duration_css} linear infinite}}"
                   f"@keyframes move{segment}{{{''.join(keyframes)}}}")
    # Eyes look toward the next orthogonal movement; snap at corners.
    angles = {(1, 0): 0, (0, 1): 90, (-1, 0): 180, (0, -1): 270}
    looks = []
    previous_angle = 0
    for i, a in enumerate(route.path):
        if i + 1 < len(route.path):
            b = route.path[i + 1]
            previous_angle = angles[b[0] - a[0], b[1] - a[1]]
        looks.append(f"{pct(i * interval)}{{transform:rotate({previous_angle}deg)}}")
    looks.append(f"100%{{transform:rotate({previous_angle}deg)}}")
    css.append(f".eyes{{animation:look {duration_css} steps(1,end) infinite}}"
               f"@keyframes look{{{''.join(looks)}}}")
    for step in sorted(set(eaten_at.values())):
        t = step * interval
        css.append(f".eat{step}{{animation:eat{step} {duration_css} linear infinite}}"
                   f"@keyframes eat{step}{{0%,{pct(max(0, t - interval * 0.25))}{{opacity:1}}"
                   f"{pct(t)},100%{{opacity:0}}}}")
    css.append("@media(prefers-reduced-motion:reduce){.snake,.eyes,[class^=segment],[class^=eat]"
               "{animation:none!important}}")

    chosen = LABELS[route.planner]
    title = LABELS[mode] if mode in ("nearest", "sweep", "optimized") else f"{LABELS[mode]} / {chosen}"
    metrics = f"{route.moves} moves  ·  {route.turns} turns  ·  {len(target_cells)} days"
    description = f"{title}: collision-safe snake consumes {len(target_cells)} contribution days in {route.moves} grid moves."
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)} contribution snake</title>',
        f'<desc id="desc">{escape(description)}</desc>',
        "<style>" + "".join(css) + "</style>",
        f'<rect x=".5" y=".5" width="{width-1}" height="{height-1}" rx="12" '
        f'fill="{palette["box"]}" stroke="{palette["border"]}"/>',
        f'<text x="18" y="23" font-size="13" font-weight="700">{escape(title.upper())}</text>',
        f'<text x="{width-18}" y="23" font-size="12" text-anchor="end" class="muted">{escape(metrics)}</text>',
    ]
    last_label = -10
    for (x, y), cell in sorted(calendar.cells.items()):
        if cell.day.day <= 7 and x - last_label >= 4:
            # Show month labels only near that month's beginning, one per column.
            if cell.day.day == 1 or x == 0:
                parts.append(f'<text x="{xy((x,0))[0]-6}" y="41" font-size="10" class="muted">'
                             f'{cell.day.strftime("%b")}</text>')
                last_label = x
    for point, cell in sorted(calendar.cells.items()):
        x, y = xy(point)
        parts.append(f'<rect x="{x-6}" y="{y-6}" width="12" height="12" rx="3" '
                     f'fill="{palette["levels"][0]}"/>')
        if cell.count:
            step = eaten_at[point]
            parts.append(f'<rect class="eat{step}" x="{x-6}" y="{y-6}" width="12" height="12" rx="3" '
                         f'fill="{palette["levels"][cell.level]}"/>')
    parts.append('<g class="snake">')
    for segment in reversed(range(len(START))):
        # Inline presentation transform is the static/reduced-motion fallback.
        x, y = xy(initial[segment])
        color = palette["head"] if segment == 0 else palette["body"][segment-1]
        radius = [8.1, 7.8, 7.2, 6.0][segment]
        parts.append(f'<g class="segment{segment}" transform="translate({x} {y})">'
                     f'<circle r="{radius}" fill="{color}"/>')
        if segment == 0:
            parts.extend(['<g class="eyes">', f'<circle cx="2" cy="-3" r="1.4" fill="{palette["eye"]}"/>',
                          f'<circle cx="2" cy="3" r="1.4" fill="{palette["eye"]}"/>', '</g>'])
        parts.append("</g>")
    parts.extend(["</g>", "</svg>"])
    return "\n".join(parts) + "\n"


def output_name(mode: str, theme: str) -> str:
    stem = "github-contribution-grid-snake" if mode == "adaptive" else f"snake-{mode}"
    return stem + ("-dark" if theme == "dark" else "") + ".svg"


def write_comparison(directory: Path, calendar: Calendar, modes: dict[str, Route],
                     repository: str, today: date) -> None:
    base = f"https://raw.githubusercontent.com/{repository}/contribution-snake"
    notes = {
        "adaptive": "Compares complete collision-safe routes, minimizing actual grid moves and then turns. Equal scores use a rotating daily tie-break.",
        "nearest": "Breadth-first search over head and tail position finds the nearest reachable contribution on every step.",
        "optimized": "Tests Manhattan waypoint orders improved by 2-opt, plus Held–Karp exact waypoint ordering on sparse calendars (up to 11 active days). Falls back to the greedy route if it scores better. This is not a proof of global optimality for a moving snake.",
        "sweep": "Visits contribution days column by column in a serpentine order, skipping any cells already eaten en route.",
        "rotation": "Alternates daily between Nearest First, Optimized and Sweep, independently of which route wins.",
    }
    lines = ["# Contribution Snake Lab", "",
             "Choose an algorithm below. These are separate animated previews; GitHub READMEs do not run interactive JavaScript.", "",
             f"Calendar: **{len(calendar.targets)} active days** · generated {today.isoformat()} (UTC).", "",
             "| Strategy | Moves | Turns |", "| :--- | ---: | ---: |"]
    for mode in ("adaptive", "nearest", "optimized", "sweep", "rotation"):
        route = modes[mode]
        suffix = f" ({LABELS[route.planner]})" if mode in ("adaptive", "rotation") else ""
        anchor = LABELS[mode].lower().replace(" ", "-")
        lines.append(f"| [{LABELS[mode]}](#{anchor}){suffix} | {route.moves} | {route.turns} |")
    lines += ["", "Moves count orthogonal steps from the same border spawn near the first active week, so the snake skips long empty months. A contribution is eaten once per active day, not once per commit.", ""]
    for mode in ("adaptive", "nearest", "optimized", "sweep", "rotation"):
        lines.extend([
            f"## {LABELS[mode]}", "", notes[mode], "", "<picture>",
            f'  <source media="(prefers-color-scheme: dark)" srcset="{base}/{output_name(mode, "dark")}">',
            f'  <source media="(prefers-color-scheme: light)" srcset="{base}/{output_name(mode, "light")}">',
            f'  <img alt="{LABELS[mode]} snake" src="{base}/{output_name(mode, "light")}" width="100%">',
            "</picture>", "",
        ])
    lines += [f"[Read the Python routing engine](https://github.com/{repository}/blob/main/scripts/contribution_snake.py)", ""]
    (directory / "routes.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--out", type=Path, default=Path("dist"))
    parser.add_argument("--fixture", type=Path, help="Local calendar JSON for offline testing")
    args = parser.parse_args()
    if args.fixture:
        calendar = parse_calendar(json.loads(args.fixture.read_text(encoding="utf-8")))
    else:
        calendar = fetch_calendar(args.username, os.environ["GITHUB_TOKEN"])
    today = datetime.now(timezone.utc).date()
    routes = plan_routes(calendar, today)
    args.out.mkdir(parents=True, exist_ok=True)
    for mode, route in routes.items():
        for theme in PALETTES:
            (args.out / output_name(mode, theme)).write_text(
                render_svg(calendar, route, mode, theme), encoding="utf-8")
    write_comparison(args.out, calendar, routes, args.repository, today)
    for mode, route in routes.items():
        print(f"{mode}: {route.moves} moves, {route.turns} turns ({route.planner})")


if __name__ == "__main__":
    main()
