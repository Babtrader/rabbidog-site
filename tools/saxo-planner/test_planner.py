import unittest

from planner import (
    analyze,
    build_plan,
    commission,
    load_portfolio,
    max_affordable_quantity,
    order_cost,
    render_html,
)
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

    def test_affordability_uses_rounded_order_cost(self) -> None:
        # 3 × 16,0014 = 48,0042, arrondi à 48,00 €. Sur un CTO, le courtage est de 2 €.
        price = 16.0014
        self.assertEqual(order_cost(3, price, "CTO"), (48.0, 2.0, 50.0))
        self.assertEqual(max_affordable_quantity(price, 50, "CTO"), 3)

    def test_fee_block_reason_is_not_the_share_price(self) -> None:
        portfolio = {
            "monthly_deposit_eur": 50,
            "preferred_account": "CTO",
            "cash_eur": None,
            "positions": [
                {
                    "symbol": "FEE",
                    "name": "Titre sous le versement",
                    "isin": "FR0000000000",
                    "sleeve": "europe_index",
                    "pea_eligible": True,
                    "locked": False,
                    "review": False,
                    "value_eur": 49,
                    "pnl_eur": 0,
                    "price_eur": 49.0,
                }
            ],
        }
        plan = build_plan(portfolio, analyze(portfolio))
        self.assertIsNone(plan["order"])
        self.assertEqual(
            plan["blocked"][0]["reasons"],
            ["courtage trop élevé pour acheter une part avec ce versement"],
        )

    def test_html_shows_known_cash(self) -> None:
        portfolio = dict(self.portfolio)
        portfolio["cash_eur"] = 50
        plan = build_plan(portfolio, self.analysis)
        html = render_html(portfolio, self.analysis, plan)
        self.assertIn("Cash disponible : 50,00 €.", html)
        self.assertNotIn("Le cash n'est pas visible", html)


if __name__ == "__main__":
    unittest.main()
