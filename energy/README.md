# Module Énergie (PL multi-période) : Zero-Waste B2B Dairy Micro-Hub

Module d'optimisation par **Programmation Linéaire continue (PL)**. Il décide, **heure par heure**, d'où vient l'électricité de l'usine (panneaux solaires, réseau ou batterie) pour couvrir le besoin **au moindre coût**.

C'est le « module solaire » prévu dans le README de MilkProduction : les jetons `ENERGY` consommés par la production ont un coût, et ce module dit lequel.

---

## 1. Problème traité

L'usine a besoin d'électricité chaque heure (pasteurisation, froid, fermentation…). Trois sources :

| Source | Avantage | Limite |
|---|---|---|
| Panneaux solaires | Gratuits | Seulement le jour, quantité fixée par le soleil |
| Réseau (STEG) | Toujours disponible | Prix qui change selon l'heure (pointe chère) |
| Batterie | Déplace l'énergie dans le temps | Capacité limitée, vitesse limitée, pertes (rendement η) |

**Question :** pour chaque heure *t*, combien acheter au réseau, combien charger et décharger la batterie, pour **minimiser le coût total** de la journée ?

Ce qui rend le problème intéressant : les heures sont **liées entre elles** par le niveau de la batterie. Ce que je charge à midi, je peux l'utiliser à 19 h, en heure de pointe. On ne peut donc pas décider heure par heure séparément : c'est un **PL multi-période** (comme un problème de gestion de stock, où le « stock » est l'énergie dans la batterie).

---

## 2. Modèle mathématique

**Ensemble**
- `T = {0, …, 23}` : les heures de la journée

**Paramètres**
- `S_t` : production solaire disponible à l'heure *t* (kWh)
- `d_t` : besoin de l'usine à l'heure *t* (kWh)
- `p_t` : prix du réseau à l'heure *t* (DT/kWh)
- `B` : capacité de la batterie (kWh)
- `Cmax` : énergie max chargée ou déchargée en une heure (kWh)
- `η` : rendement de la batterie (appliqué à la charge et à la décharge)
- `b_0` : niveau initial de la batterie
- `Gmax` : puissance max du contrat réseau (optionnel)
- `M` : pénalité par kWh non fourni

**Variables de décision (toutes ≥ 0)**
- `g_t` : énergie achetée au réseau
- `su_t` : énergie solaire utilisée (≤ S_t, le reste est perdu)
- `c_t` : énergie envoyée dans la batterie (charge)
- `u_t` : énergie prise dans la batterie (décharge)
- `b_t` : niveau de la batterie à la fin de l'heure *t*
- `sh_t` : besoin non satisfait (variable d'écart)

**Fonction objectif**

```
min  Σ_t p_t · g_t  +  M · Σ_t sh_t
```

**Contraintes**

```
su_t + g_t + u_t − c_t + sh_t = d_t        ∀t   (le besoin est couvert)
b_t = b_(t−1) + η·c_t − u_t / η            ∀t   (évolution de la batterie)
b_t ≤ B                                    ∀t   (capacité)
c_t ≤ Cmax ,  u_t ≤ Cmax                   ∀t   (vitesse de charge / décharge)
su_t ≤ S_t                                 ∀t   (solaire disponible)
g_t ≤ Gmax                                 ∀t   (contrat réseau, si donné)
b_23 ≥ b_0                                      (on rend la batterie au moins aussi pleine)
```

**Pourquoi ces choix :**
- **La contrainte de fin `b_23 ≥ b_0`** : sans elle, le solveur viderait la batterie à la fin de la journée « gratuitement », et le lendemain commencerait à vide. Elle rend la journée répétable.
- **La variable d'écart `sh_t`** (même idée que dans le module de mélange) : si le réseau est limité et qu'il n'y a pas assez d'énergie, le modèle reste réalisable et renvoie un **manque chiffré** au lieu d'échouer.
- **Une toute petite pénalité (10⁻⁴) sur `c_t + u_t`** dans le code : elle empêche le solveur de charger et décharger en même temps (une solution qui coûte pareil mais qui est illisible). Elle ne change pas le résultat.

Taille pour 24 h : 144 variables, environ 120 contraintes. C'est résolu en quelques millisecondes.

---

## 3. Lecture des résultats : les prix duaux

C'est la partie la plus intéressante à présenter.

- **`marginal_cost` (par heure)** : le prix dual de la contrainte de besoin de l'heure *t*, c'est-à-dire **combien coûte 1 kWh de besoin en plus à cette heure-là**.
  - En pleine journée, il vaut **0** : il y a du solaire en trop, un kWh de plus est gratuit.
  - La nuit, il vaut le **prix du réseau** (0,18).
  - Le matin, il vaut **0,18 / η² ≈ 0,20** : c'est l'énergie achetée la nuit, stockée, puis ressortie (on paie les pertes deux fois).
  - En pointe, il peut monter à 0,45.

  Ça dit à l'équipe production **à quelle heure lancer les opérations gourmandes en énergie**.
- **`battery_capacity`** : l'économie par jour si la batterie avait **1 kWh de plus**. On compare avec le prix d'un kWh de batterie pour savoir si ça vaut le coup de l'agrandir.
- **`battery_rate`** : la même chose pour la vitesse de charge et de décharge.
- **`grid_limit`** : la valeur d'1 kWh/h de contrat réseau en plus. Elle vaut 0 quand le contrat ne limite rien.

(Comme B apparaît dans toutes les contraintes `b_t ≤ B`, la dérivée du coût par rapport à B est la somme de leurs prix duaux.)

---

## 4. Structure du module

```
energy/
├── schema.py        # contrat JSON : EnergyInput / EnergyOutput (Pydantic)
├── model.py         # construction du modèle gurobipy (fonction pure, sans I/O)
├── solver.py        # résolution, lecture des résultats et des prix duaux, affichage console
├── scenarios.py     # scénarios prédéfinis et comparaison au cas de base
├── api.py           # routes FastAPI : /energy/solve, /energy/scenarios, /energy/sample
├── plot.py          # graphique 24 h (PNG) pour le rapport / la soutenance
├── data/
│   └── sample_input.json   # une journée type de 24 h
├── tests/
│   └── test_model.py       # cas simples dont on connaît la réponse à la main
└── README.md
```

La structure est la même que celle du module de mélange : `model.py` est **pur**, et l'API, les tests, les scénarios et les autres modules l'appellent de la même façon.

---

## 5. Contrat d'entrée / sortie (JSON)

**Entrée** (`POST /energy/solve`)

```json
{
  "hours": [
    {"hour": 0,  "solar_kwh": 0,     "demand_kwh": 40, "grid_price": 0.18},
    {"hour": 12, "solar_kwh": 109.2, "demand_kwh": 70, "grid_price": 0.27}
  ],
  "battery": {"capacity_kwh": 200, "max_rate_kwh": 50, "efficiency": 0.95, "initial_kwh": 50},
  "params":  {"grid_max_kwh": 120, "shortage_penalty": 10.0}
}
```

**Sortie**

```json
{
  "status": "optimal",
  "total_cost": 89.83,
  "grid_cost": 89.83,
  "shortage_cost": 0.0,
  "schedule": [
    {"hour": 19, "demand": 55, "solar_used": 0, "grid": 5, "charge": 0,
     "discharge": 50, "battery_level": 113.1, "shortage": 0, "marginal_cost": 0.45}
  ],
  "kpis": {"total_grid_kwh": 471.6, "solar_share": 0.643, "peak_grid_kwh": 90, "...": "..."},
  "shadow_prices": {"battery_capacity": 0.1895, "battery_rate": 0.6414, "grid_limit": 0.0}
}
```

**Lien avec la production :** dans MilkProduction, 1 jeton `ENERGY` = 0,1 kWh. Le besoin horaire de la production (en jetons) × 0,1 donne `demand_kwh`. En retour, `marginal_cost` donne le coût réel d'un jeton à chaque heure.

---

## 6. Données d'exemple (`data/sample_input.json`)

Une journée type. **Ce sont des valeurs d'exemple, à présenter comme hypothèses**, pas comme des tarifs officiels.
- **Solaire :** environ 150 kWc installés, production en cloche de 6 h à 19 h (pic d'environ 110 kWh à midi).
- **Besoin :** 40 kWh/h la nuit, 70 kWh/h pendant la production du matin (6 h–14 h), 55 kWh/h l'après-midi et le soir.
- **Prix :** nuit 0,18, jour 0,27, pointe 0,45 DT/kWh (17 h–21 h).
- **Batterie :** 200 kWh, 50 kWh/h, rendement 0,95, 50 kWh au départ.

**Résultat :** 89,83 DT par jour, avec 64 % du besoin couvert sans le réseau. La batterie se charge au solaire à midi, se vide en heure de pointe, puis se recharge la nuit au tarif bas.

---

## 7. Scénarios

| Scénario | Modification | Coût (DT) | Δ vs base |
|---|---|---|---|
| base | — | 89,83 | — |
| nuageux | solaire −60 % | 218,17 | +128,34 |
| sans_batterie | capacité = 0 | 172,42 | +82,59 |
| grande_batterie | capacité × 2 | 85,25 | −4,58 |
| pointe_x2 | prix 17 h–21 h × 2 | 94,33 | +4,50 |
| hausse_demande | besoin +30 % | 178,28 | +88,45 |
| contrat_reduit | réseau ≤ 30 kWh/h | 754,90 | +665,07 (66 kWh de manque) |

**Ce qu'il faut en retenir :**
- **La batterie fait économiser presque 50 %** (172 → 90 DT par jour).
- **Doubler la batterie ne rapporte que 4,6 DT par jour** : les rendements sont décroissants. Le prix dual de la capacité le montre aussi, il diminue quand B augmente.
- **Doubler le prix de pointe coûte seulement +4,5 DT** : la batterie protège déjà presque toute la pointe.

---

## 8. Installation et exécution

```bash
# Depuis la racine du dépôt
pip install -r requirements.txt

python -m energy.solver energy/data/sample_input.json     # résultat en console
python -m energy.scenarios                                         # tableau des scénarios
python -m energy.plot --out energy_plan.png                        # graphique 24 h
pytest energy/tests                                                # tests

uvicorn energy.api:app --reload --port 8005                        # API
# → http://127.0.0.1:8005/docs
```

Avec Docker :

```bash
docker build -t energy-api .
docker run -d --rm --name energy -p 8005:8005 energy-api
```

> `gurobipy` installé avec `pip` fournit une licence limitée en taille (environ 2000 variables), ce qui suffit largement ici (144 variables pour 24 h, environ 4300 pour un mois heure par heure, qui demanderait alors la licence académique).
