# Module Mélange du lait (PL) : Zero-Waste B2B Dairy Micro-Hub

Module d'optimisation par **Programmation Linéaire continue (PL)** du projet de TP de Recherche Opérationnelle (INSAT). Il décide **quels laits mélanger, et en quelle quantité**, pour alimenter les lignes de produits du micro-hub laitier au moindre coût, en respectant les normes de qualité et de fraîcheur.

---

## 1. Problème traité

Le lait arrive de plusieurs fermes avec des qualités différentes (matière grasse, protéines, âge). Chaque produit a ses propres exigences :

| Produit | Exigences principales |
|---|---|
| Lait en bouteille (cafés) | Lait très frais (classe `P1`, 0-3 h), norme de matière grasse |
| Raïb / yaourt (épiceries, restaurants) | Lait de classe `P1` ou `P2` (0-6 h) |
| Lait à fromage (Jben) | Absorbe le lait plus ancien (classe `P3`, 6-10 h) |

Le module répond à la question : **pour chaque ferme (et classe d'âge) et chaque produit, combien de litres affecter ?**, de façon à satisfaire la demande au coût minimal, sans dépasser les volumes disponibles.

Idée clé du mélange : une norme de teneur (par exemple « au moins 3,5 % de gras ») est un rapport. On la linéarise en multipliant par le volume total, ce qui donne des contraintes linéaires.

---

## 2. Modèle mathématique

**Ensembles**
- `I` : sources de lait (ferme × classe d'âge)
- `J` : produits (bouteille, raïb, lait à fromage)

**Paramètres**
- `aᵢ` : volume disponible de la source *i* (L)
- `cᵢ` : coût du lait de la source *i* (D/L)
- `fᵢ`, `pᵢ` : teneurs en matière grasse et en protéines de la source *i* (%)
- `Dⱼ` : demande du produit *j* (L)
- `fⱼ^min`, `fⱼ^max`, `pⱼ^min` : normes de qualité du produit *j* (%)
- `Aᵢⱼ ∈ {0,1}` : 1 si la source *i* est assez fraîche pour le produit *j*
- `M` : pénalité par litre de demande non satisfaite

**Variables de décision**
- `xᵢⱼ ≥ 0` : litres de la source *i* affectés au produit *j*
- `sⱼ ≥ 0` : litres de demande non satisfaite pour le produit *j* (variable d'écart)

**Fonction objectif**

```
min  Σᵢ Σⱼ cᵢ·xᵢⱼ  +  M · Σⱼ sⱼ
```

**Contraintes**

```
Σⱼ xᵢⱼ ≤ aᵢ                                   ∀ i   (disponibilité)
Σᵢ xᵢⱼ + sⱼ ≥ Dⱼ                              ∀ j   (demande)
Σᵢ (fᵢ − fⱼ^min) · xᵢⱼ ≥ 0                    ∀ j   (gras minimal)
Σᵢ (fᵢ − fⱼ^max) · xᵢⱼ ≤ 0                    ∀ j   (gras maximal)
Σᵢ (pᵢ − pⱼ^min) · xᵢⱼ ≥ 0                    ∀ j   (protéines minimales)
xᵢⱼ = 0 si Aᵢⱼ = 0                                 (fraîcheur)
xᵢⱼ ≥ 0, sⱼ ≥ 0
```

La variable d'écart `sⱼ` garde le modèle **réalisable** dans les scénarios de pénurie : le solveur renvoie une réponse avec un manque chiffré, au lieu d'échouer.

---

## 3. Structure du module

```
modules/blending/
├── schema.py        # contrat JSON : BlendingInput / BlendingOutput
├── loader.py        # import CSV / Excel / JSON -> BlendingInput
├── model.py         # construction du modèle gurobipy (fonction pure, sans I/O)
├── solver.py        # résolution, gestion de l'infaisabilité, prix duaux
├── scenarios.py     # application d'un scénario et comparaison des résultats
├── api.py           # routes : /blending/solve, /blending/scenarios
├── data/
│   ├── sources.csv        # fermes : volume, coût, gras, protéines, classe d'âge
│   ├── products.csv       # produits : demande, normes, classes d'âge acceptées
│   └── sample_input.json
├── tests/
│   └── test_model.py      # cas simple dont la réponse est connue
└── README.md
```

`model.py` est volontairement **pur** : il reçoit une entrée et renvoie un résultat, sans lire de fichier ni rien afficher. Le loader, l'API, les tests et les autres modules l'appellent de la même façon.

---

## 4. Contrat d'entrée / sortie (JSON)

**Entrée**

```json
{
  "sources": [
    {"id": "ferme_A_P1", "available_l": 5000, "cost": 0.9,
     "fat": 3.8, "protein": 3.2, "age_class": "P1"}
  ],
  "products": [
    {"id": "bouteille", "demand_l": 3000,
     "fat_min": 3.0, "fat_max": 3.8, "protein_min": 3.0,
     "allowed_age": ["P1"]}
  ],
  "params": {"shortage_penalty": 5.0}
}
```

**Sortie**

```json
{
  "status": "optimal",
  "total_cost": 4210.5,
  "allocation": [
    {"source": "ferme_A_P1", "product": "bouteille", "liters": 3000}
  ],
  "blend_quality": {"bouteille": {"fat": 3.4, "protein": 3.1}},
  "shortage": {"bouteille": 0},
  "shadow_prices": {"ferme_A_P1": 0.35}
}
```

Les valeurs ci-dessus sont des exemples de format, pas des résultats réels.

- `allocation` : litres affectés à chaque produit, à transmettre au module de production.
- `shadow_prices` : prix duaux, c'est-à-dire la valeur d'un litre supplémentaire de chaque source (utile pour l'analyse de scénarios).

---

## 5. Données

Les données sont **chargées dynamiquement** (CSV, Excel ou JSON), jamais codées en dur. Les fichiers de `data/` servent d'exemple de format.

| Fichier | Colonnes attendues |
|---|---|
| `sources.csv` | `id, available_l, cost, fat, protein, age_class` |
| `products.csv` | `id, demand_l, fat_min, fat_max, protein_min, allowed_age` |

---

## 6. Scénarios

Chaque scénario modifie l'entrée, relance le solveur et compare le coût, le manque et l'allocation avec le cas de base.

| Scénario | Modification |
|---|---|
| Baisse d'approvisionnement | Volume d'une ferme réduit (par exemple −30 %) |
| Hausse du prix du lait | Coût d'une ou plusieurs sources augmenté |
| Hausse de la demande | `Dⱼ` augmenté |
| Panne d'une source | Source retirée (volume = 0) |

---

## 🚀 How to Run

#### 1. For Simplex mode (Example for 15 hours)
```bash
python -m MilkProduction.main --mode simplex --time 15
```

Watch the console trace for `[AUTO FIRED]` aging clock jumps and `[SIMPLEX ACTION]` optimal routing decisions.

> Note that the simplex goal is to take a certain petri net configuration about capacities and how much each opration costs in terms of units of energy and balance a certain tradeoff to know how much to dispatch


# Timed Resource-based Petri Net Example


![Alt text](pics/diagram1.svg)
![Alt text](pics/diagram2.svg)

