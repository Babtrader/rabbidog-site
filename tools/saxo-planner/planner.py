#!/usr/bin/env python3
"""Plan mensuel en lecture seule pour un versement Saxo.

Le script analyse le portefeuille et propose un seul achat compatible avec
le budget, les parts entières et les frais. Il ne passe aucun ordre.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_PORTFOLIO = ROOT / "portfolio.json"

SLEEVE_LABELS = {
    "us_index": "indices actions américaines",
    "world": "MSCI World",
    "europe_index": "indice actions Europe",
    "single_stock": "actions individuelles",
}


def commission(amount: float, account: str) -> float:
    """Courtage Saxo Classic Euronext : 0,08 %, minimum 2 €.

    Sur un PEA, la commission d'un ordre en ligne est plafonnée à 0,5 %
    du montant de l'ordre.
    """
    if amount <= 0:
        return 0.0
    classic = max(amount * 0.0008, 2.0)
    if account.upper() == "PEA":
        return round(min(classic, amount * 0.005), 2)
    return round(classic, 2)


def estimated_quantity(position: dict) -> int | None:
    price = position.get("price_eur")
    value = position.get("value_eur")
    if not price or not value:
        return None
    return max(1, round(value / price))


def load_portfolio(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def analyze(portfolio: dict) -> dict:
    positions = portfolio["positions"]
    total = sum(item["value_eur"] for item in positions)
    pnl = sum(item["pnl_eur"] for item in positions)
    sleeves: dict[str, float] = {}
    rows = []
    for item in positions:
        weight = item["value_eur"] / total if total else 0.0
        sleeves[item["sleeve"]] = sleeves.get(item["sleeve"], 0.0) + item["value_eur"]
        rows.append(
            {
                **item,
                "weight": weight,
                "estimated_quantity": estimated_quantity(item),
            }
        )
    rows.sort(key=lambda item: item["value_eur"], reverse=True)
    sleeve_rows = [
        {
            "sleeve": key,
            "label": SLEEVE_LABELS.get(key, key),
            "value_eur": value,
            "weight": value / total if total else 0.0,
        }
        for key, value in sorted(sleeves.items(), key=lambda pair: pair[1], reverse=True)
    ]
    return {
        "total_eur": total,
        "pnl_eur": pnl,
        "cost_eur": total - pnl,
        "positions": rows,
        "sleeves": sleeve_rows,
    }


def order_cost(quantity: int, price: float, account: str) -> tuple[float, float, float]:
    """Montant, courtage et total, tous arrondis au centime comme le plan affiché."""
    amount = round(quantity * price, 2)
    fee = commission(amount, account)
    return amount, fee, round(amount + fee, 2)


def max_affordable_quantity(price: float, budget: float, account: str) -> int:
    quantity = int(budget // price) if price > 0 else 0
    while quantity > 0:
        _, _, total = order_cost(quantity, price, account)
        if total <= budget + 1e-9:
            return quantity
        quantity -= 1
    return 0


def build_plan(portfolio: dict, analysis: dict) -> dict:
    budget = float(portfolio["monthly_deposit_eur"])
    account = portfolio.get("preferred_account") or "PEA"
    sleeve_weight = {row["sleeve"]: row["weight"] for row in analysis["sleeves"]}
    blocked = []
    candidates = []

    for item in analysis["positions"]:
        reasons = []
        if item.get("locked"):
            reasons.append("ligne non négociable")
        if item.get("review"):
            reasons.append("ligne à revoir avant tout nouvel achat")
        if account.upper() == "PEA" and not item.get("pea_eligible"):
            reasons.append("non éligible au PEA")
        quantity = max_affordable_quantity(item["price_eur"], budget, account)
        if quantity < 1:
            if item["price_eur"] > budget:
                reasons.append("prix d'une part entière supérieur au versement mensuel")
            else:
                reasons.append("courtage trop élevé pour acheter une part avec ce versement")
        if reasons:
            blocked.append({"symbol": item["symbol"], "name": item["name"], "reasons": reasons})
            continue
        amount, fee, total = order_cost(quantity, item["price_eur"], account)
        candidates.append(
            {
                "symbol": item["symbol"],
                "name": item["name"],
                "isin": item["isin"],
                "sleeve": item["sleeve"],
                "sleeve_label": SLEEVE_LABELS.get(item["sleeve"], item["sleeve"]),
                "sleeve_weight": sleeve_weight[item["sleeve"]],
                "quantity": quantity,
                "price_eur": item["price_eur"],
                "amount_eur": amount,
                "fee_eur": fee,
                "total_eur": total,
                "leftover_eur": round(budget - total, 2),
            }
        )

    candidates.sort(key=lambda item: (item["sleeve_weight"], item["symbol"]))
    chosen = candidates[0] if candidates else None
    return {
        "budget_eur": budget,
        "account": account,
        "cash_eur": portfolio.get("cash_eur"),
        "order": chosen,
        "alternatives": candidates[1:],
        "blocked": blocked,
        "execution": "proposition uniquement, aucun ordre n'est transmis à Saxo",
    }


def euro(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f} €".replace(",", " ").replace(".", ",")


def pct(value: float) -> str:
    return f"{value * 100:.1f} %".replace(".", ",")


def render_text(portfolio: dict, analysis: dict, plan: dict) -> str:
    lines = [
        "Plan mensuel Saxo — lecture seule",
        f"Date des cours : {portfolio['as_of']}",
        f"Versement : {euro(plan['budget_eur'])}",
        f"Compte proposé : {plan['account']}",
        "",
        "Portefeuille",
        f"- Valeur des positions : {euro(analysis['total_eur'])}",
        f"- Plus-value latente affichée : {euro(analysis['pnl_eur'])}",
        f"- Prix de revient implicite : {euro(analysis['cost_eur'])}",
        "",
        "Poids",
    ]
    for row in analysis["positions"]:
        qty = row["estimated_quantity"]
        qty_txt = f", environ {qty} titre(s)" if qty else ""
        lines.append(
            f"- {row['symbol']} : {euro(row['value_eur'])} ({pct(row['weight'])}){qty_txt}"
        )
    lines.append("")
    lines.append("Poches")
    for row in analysis["sleeves"]:
        lines.append(f"- {row['label']} : {euro(row['value_eur'])} ({pct(row['weight'])})")
    lines.append("")
    lines.append("Plan du mois")
    order = plan["order"]
    if order is None:
        lines.append("- Aucun achat compatible avec le versement et les règles actuelles.")
    else:
        lines.extend(
            [
                f"- Acheter {order['quantity']} {'part' if order['quantity'] == 1 else 'parts'} de {order['symbol']} ({order['name']})",
                f"- ISIN : {order['isin']}",
                f"- Motif : renforcer la poche la moins représentée parmi les achats possibles ({order['sleeve_label']}, {pct(order['sleeve_weight'])})",
                f"- Cours utilisé : {euro(order['price_eur'], 3)}",
                f"- Montant estimé : {euro(order['amount_eur'])}",
                f"- Courtage estimé sur {plan['account']} : {euro(order['fee_eur'])}",
                f"- Total estimé : {euro(order['total_eur'])}",
                f"- Reliquat estimé : {euro(order['leftover_eur'])}",
            ]
        )
    if plan["cash_eur"] is None:
        lines.append("- Cash : non visible sur la capture, à confirmer dans Saxo avant tout ordre.")
    else:
        lines.append(f"- Cash disponible : {euro(plan['cash_eur'])}.")
    lines.append(f"- Exécution : {plan['execution']}.")
    lines.append("")
    lines.append("Lignes écartées ce mois-ci")
    for item in plan["blocked"]:
        lines.append(f"- {item['symbol']} : {', '.join(item['reasons'])}")
    lines.append("")
    lines.append(
        "Ce plan est une règle de calcul, pas un conseil en investissement personnalisé. "
        "Les cours doivent être revérifiés avant toute décision. Tout investissement comporte un risque de perte en capital."
    )
    return "\n".join(lines) + "\n"


def render_html(portfolio: dict, analysis: dict, plan: dict) -> str:
    order = plan["order"]
    rows = "".join(
        "<tr>"
        f"<td>{item['symbol']}</td>"
        f"<td>{item['name']}</td>"
        f"<td><span class=\"label\">Valeur : </span>{euro(item['value_eur'])}</td>"
        f"<td><span class=\"label\">Poids : </span>{pct(item['weight'])}</td>"
        f"<td><span class=\"label\">Plus-value : </span>{euro(item['pnl_eur'])}</td>"
        "</tr>"
        for item in analysis["positions"]
    )
    if order is None:
        plan_html = "<p>Aucun achat compatible avec le versement et les règles actuelles.</p>"
    else:
        plan_html = (
            f"<p><strong>Acheter {order['quantity']} {'part' if order['quantity'] == 1 else 'parts'} de {order['symbol']}</strong> "
            f"({order['name']}, ISIN {order['isin']}) sur le compte {plan['account']}.</p>"
            f"<p>Poche renforcée : {order['sleeve_label']} ({pct(order['sleeve_weight'])}). "
            f"Montant estimé {euro(order['amount_eur'])}, courtage {euro(order['fee_eur'])}, "
            f"total {euro(order['total_eur'])}, reliquat {euro(order['leftover_eur'])}.</p>"
        )
    blocked = "".join(
        f"<li><strong>{item['symbol']}</strong> : {', '.join(item['reasons'])}</li>"
        for item in plan["blocked"]
    )
    if plan["cash_eur"] is None:
        cash_html = '<p class="note">Le cash n\'est pas visible sur la capture. Il doit être confirmé dans Saxo avant toute décision.</p>'
    else:
        cash_html = f'<p class="note">Cash disponible : {euro(plan["cash_eur"])}.</p>'
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Plan mensuel Saxo</title>
  <style>
    body {{ font-family: sans-serif; margin: 1rem; color: #1b1b1b; }}
    table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; }}
    th, td {{ border-bottom: 1px solid #ddd; text-align: left; padding: 0.4rem; vertical-align: top; }}
    td:nth-child(3), td:nth-child(4), td:nth-child(5),
    th:nth-child(3), th:nth-child(4), th:nth-child(5) {{ white-space: nowrap; }}
    .note {{ color: #444; }}
    .label {{ display: none; }}
    @media (max-width: 640px) {{
      body {{ margin: 0.75rem; }}
      table, thead, tbody, th, td, tr {{ display: block; }}
      thead {{ display: none; }}
      tr {{ border-bottom: 1px solid #ddd; padding: 0.6rem 0; }}
      td {{ border: 0; padding: 0.15rem 0; white-space: normal; }}
      td:nth-child(1) {{ font-weight: 700; }}
      .label {{ display: inline; font-weight: 700; }}
    }}
  </style>
</head>
<body>
  <h1>Plan mensuel Saxo</h1>
  <p>Lecture seule. Aucun ordre n'est transmis. Cours du {portfolio['as_of']}.</p>
  <p>Positions : {euro(analysis['total_eur'])}. Plus-value latente affichée : {euro(analysis['pnl_eur'])}.</p>
  <table>
    <thead><tr><th>Code</th><th>Nom</th><th>Valeur</th><th>Poids</th><th>Plus-value</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <h2>Plan pour {euro(plan['budget_eur'])}</h2>
  {plan_html}
  {cash_html}
  <h2>Lignes écartées</h2>
  <ul>{blocked}</ul>
  <p class="note">Règle de calcul, pas un conseil en investissement personnalisé. Risque de perte en capital.</p>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Produit un plan mensuel Saxo en lecture seule.")
    parser.add_argument("--portfolio", type=Path, default=DEFAULT_PORTFOLIO)
    parser.add_argument("--html", type=Path, default=ROOT / "plan.html")
    args = parser.parse_args()

    portfolio = load_portfolio(args.portfolio)
    analysis = analyze(portfolio)
    plan = build_plan(portfolio, analysis)
    text = render_text(portfolio, analysis, plan)
    args.html.write_text(render_html(portfolio, analysis, plan), encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
