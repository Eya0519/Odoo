# ShiftSmart

Projet académique (ITBS, cycle ingénieur Business Intelligence) réalisé par Eya Guizani et Dorra Trabelsi.

Après une panne de machine, Odoo 17 ne replanifie pas les ordres de travail. **ShiftSmart** replanifie automatiquement les ordres restants avec un score qui combine la priorité, l'urgence de l'échéance et la durée, et peut déplacer un ordre vers un poste alternatif.

## Contenu du dépôt

| Dossier | Contenu |
|---|---|
| `shiftsmart_results/` | Module Odoo 17 : bouton « Replan with ShiftSmart » sur la demande de maintenance, écran de résultat avant/après, tableau de bord KPI du gain cumulé par semaine |
| `simulator/` | Scripts Python des expériences (méthodes B1, EDD, ATC, ShiftSmart v1 et v2, test de Wilcoxon) et graphiques de résultats |
| `report/` | Sources LaTeX du rapport (chapitres 1 à 4, introduction, conclusion, annexe, bibliographie, figures) |
| `docs/` | Cahier des charges et plan du rapport |

## Installer le module Odoo

1. Copier le dossier `shiftsmart_results` dans le dossier d'extensions d'Odoo (par exemple `C:\odoo_custom`), déclaré dans `addons_path`.
2. Redémarrer le service Odoo, puis Apps, mettre à jour la liste des applications.
3. Installer ou mettre à jour **ShiftSmart Results** (dépend de `mrp` et `maintenance`).
4. Sur chaque poste de charge, remplir le champ *ShiftSmart machine* et définir un poste alternatif.
5. Créer une demande de maintenance corrective sur la machine, puis cliquer sur **Replan with ShiftSmart**.
6. Menu *ShiftSmart* : **KPI dashboard** (courbe du retard évité cumulé), **Weekly gain**. L'action *Generate demo data* crée des données de démonstration (marquées `[DEMO]`), *Delete demo data* les supprime.

## Lancer les expériences

```bash
pip install matplotlib scipy
cd simulator
python shiftsmart_v2.py
```

Les scénarios sont générés à partir de graines fixes : 101 à 130 pour le réglage, 1 à 30 pour l'évaluation.

> **À compléter :** `simulator.py` (génération des scénarios, B1 et EDD) n'est pas encore dans le dépôt ; les scripts l'importent.

## Résultats (30 scénarios de test, un ordre urgent à l'instant de la panne)

ShiftSmart v2 réduit d'environ 57 % les commandes en retard par rapport au décalage simple et d'environ 20 % par rapport à EDD, avec un coût du retard inférieur d'environ 30 % à EDD. Il est comparable à la règle ATC de la littérature. Les pénalités (1, 3, 10) sont une hypothèse de modélisation et les scénarios sont synthétiques.

## Rapport

Le rapport est rédigé en LaTeX sur TeXPage. `report/` contient les chapitres ; `rapport.tex` (modèle de l'école) et les images du projet restent dans le projet TeXPage. Les figures de `report/figures/` sont celles utilisées dans les chapitres.
