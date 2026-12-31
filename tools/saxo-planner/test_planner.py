import unittest

from planner import analyze, build_plan, commission, load_portfolio, max_affordable_quantity
from pathlib import Path


PORTFOLIO = Path(__file__).resolve().parent / "portfolio.json"


class PlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.portfolio = load_portfolio(PORTFOLIO)
        self.analysis = analyze(self.portfolio)
        self.plan = build_plan(self.portfolio, self.analysis)

    def test_portfolio_totals_match_screenshot(self) -> None:
        self.assertEqual(self.analysis["total_eur"], 1251)
        self.assertEqual(self.analysis["pnl_eur"], 454)

    def test_pea_fee_is_capped(self) -> None:
        self.assertEqual(commission(43.73, "PEA"), 0.22)
        self.assertEqual(commission(43.73, "CTO"), 2.0)

    def test_monthly_budget_cannot_buy_pust(self) -> None:
        self.assertEqual(max_affordable_quantity(103.70, 50, "PEA"), 0)

    def test_plan_buys_europe_sleeve(self) -> None:
        order = self.plan["order"]
        self.assertIsNotNone(order)
        self.assertEqual(order["symbol"], "ETZ")
        self.assertEqual(order["quantity"], 2)
        self.assertEqual(self.plan["account"], "PEA")
        self.assertLessEqual(order["total_eur"], 50)

    def test_locked_and_review_lines_are_blocked(self) -> None:
        blocked = {item["symbol"] for item in self.plan["blocked"]}
        self.assertIn("LOCK-2650", blocked)
        self.assertIn("STLAP", blocked)
        self.assertIn("PUST", blocked)


if __name__ == "__main__":
    unittest.main()
