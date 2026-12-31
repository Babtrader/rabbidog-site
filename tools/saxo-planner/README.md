# Plan mensuel Saxo

Outil en lecture seule. Il analyse le portefeuille saisi dans `portfolio.json` et propose un plan pour le versement mensuel de 50 €.

Il ne se connecte pas encore à Saxo et ne passe aucun ordre.

## Règles actuelles

- Un seul achat par mois.
- Parts entières uniquement.
- Compte proposé : PEA, avec courtage plafonné à 0,5 % de l'ordre.
- Les lignes bloquées ou marquées à revoir sont exclues.
- Parmi les achats possibles, le plan renforce la poche la moins représentée.

## Lancer le plan

```bash
cd tools/saxo-planner
python3 planner.py
python3 -m unittest test_planner.py
```

Le premier appel affiche le plan et écrit `tools/saxo-planner/plan.html`.

Les cours datent du 31 décembre 2026. Ils doivent être mis à jour avant toute décision. Ce plan n'est pas un conseil en investissement personnalisé.
