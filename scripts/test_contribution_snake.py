from datetime import date, timedelta
from itertools import permutations
import random
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from contribution_snake import (
    Calendar, Cell, START, distance, exact_order, parse_calendar, plan_routes,
    render_svg, validate_route, write_comparison, output_name,
)

TODAY = date(2026, 12, 31)


def grid(width, targets):
    return Calendar(width, {
        (x, y): Cell(date(2025, 12, 28) + timedelta(days=x * 7 + y),
                    2 if (x, y) in targets else 0,
                    1 if (x, y) in targets else 0)
        for x in range(width) for y in range(7)
    })


class RouteTest(unittest.TestCase):
    def assert_routes(self, calendar):
        routes = plan_routes(calendar, TODAY)
        for route in routes.values():
            validate_route(calendar, route)
        self.assertLessEqual(routes["optimized"].score, routes["nearest"].score)
        self.assertEqual(routes["adaptive"].score,
                         min(routes[name].score for name in ("nearest", "optimized", "sweep")))
        return routes

    def test_zero_contributions(self):
        routes = self.assert_routes(grid(53, set()))
        self.assertTrue(all(route.moves == 0 for route in routes.values()))

    def test_single_corner(self):
        routes = self.assert_routes(grid(53, {(52, 6)}))
        self.assertEqual(routes["nearest"].moves, 1)

    def test_clusters_sparse_and_dense(self):
        rng = random.Random(804)
        positions = [(x, y) for x in range(53) for y in range(7)]
        for n in (8, 60, 180, 371):
            with self.subTest(n=n):
                self.assert_routes(grid(53, set(rng.sample(positions, n))))

    def test_daily_rotation_and_determinism(self):
        cal = grid(10, {(0, 0), (9, 6), (5, 4), (2, 3)})
        chosen = {plan_routes(cal, TODAY + timedelta(days=i))["rotation"].planner for i in range(3)}
        self.assertEqual(chosen, {"nearest", "optimized", "sweep"})
        self.assertEqual(plan_routes(cal, TODAY), plan_routes(cal, TODAY))

    def test_exact_waypoint_order(self):
        points = {(1, 1), (4, 6), (3, 3), (9, 2), (2, 6), (7, 4)}
        def length(order):
            return sum(distance(a, b) for a, b in zip([START[0]] + list(order), order))
        self.assertEqual(length(exact_order(points)), min(length(p) for p in permutations(points)))

    def test_parse_partial_calendar(self):
        cal = parse_calendar({"weeks": [{"contributionDays": [
            {"date": "2026-12-31", "weekday": 4, "contributionCount": 2,
             "contributionLevel": "SECOND_QUARTILE"},
        ]}]})
        self.assertEqual(cal.targets, {(0, 4)})

    def test_svg_and_comparison(self):
        cal = grid(8, {(0,0), (4,2), (7,6)})
        routes = self.assert_routes(cal)
        for mode, route in routes.items():
            for theme in ("light", "dark"):
                svg = render_svg(cal, route, mode, theme)
                root = ElementTree.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))
                self.assertIn("@keyframes move0", svg)
                self.assertIn("@keyframes look", svg)
                self.assertIn("prefers-reduced-motion", svg)
                self.assertNotIn("<script", svg)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            write_comparison(directory, cal, routes, "user/user", TODAY)
            page = (directory / "routes.md").read_text()
            for mode in routes:
                for theme in ("light", "dark"):
                    self.assertIn(output_name(mode, theme), page)


if __name__ == "__main__":
    unittest.main()
