# Module Collecte fraîcheur (PLM + horizon glissant) : Zero-Waste B2B Dairy Micro-Hub

Autre approche de la collecte, à côté du module CVRP (`optimisation du collecte du lait/`) qui minimise
les kilomètres. Ce modèle maximise la valeur du lait arrivé au hub, qui dépend de son âge (classes P1/P2/P3
de la production), moins le carburant, l'entretien, les chauffeurs, les camions utilisés et une pénalité
pour le lait laissé à la ferme. Une journée simulée rejoue ensuite le plan avec
des imprévus et relance le solveur quand la réalité s'en écarte.

---

## 1. Problème traité

15 à 30 fermes finissent leur traite entre 5 h et 7 h 30. Sans tank réfrigéré, le lait vieillit dès la
fin de la traite. À l'arrivée au hub, il est classé avec les seuils de `MilkProduction/Utils/config.json` :

| Âge à l'arrivée | Classe | Usage |
|---|---|---|
| moins de 3 h | P1 | lait en bouteille |
| 3 à 6 h | P2 | raïb, yaourt |
| 6 à 10 h | P3 | fromage |
| plus de 10 h | P4 | gâché, part à la pollution |

Le hub dispose de K citernes de capacité Q. Un camion peut faire deux tournées : il repasse au hub vider
sa citerne puis repart. Tout le lait doit être arrivé avant la fermeture de la réception.

**Question :** quelles fermes collecter, dans quel ordre, avec quels camions et à quelle heure, pour
maximiser la valeur du lait livré moins les coûts ?

Un camion de plus coûte des kilomètres et un coût fixe, mais il peut faire passer du lait de P2 à P1
(0,20 DT/L de plus, alors que le transport coûte environ 0,02 DT/L). Quand la flotte ne suffit pas, le
modèle choisit le lait à laisser, là où le CVRP devient infaisable.

---

## 2. Modèle mathématique

**Ensembles**
- `N` : fermes ; `0` : le hub
- `S` : départs (camions vides au hub ; dans la simulation, aussi les camions déjà en route)
- `R` : passages intermédiaires au hub (une copie du hub par deuxième tournée possible)
- `A` : arcs ; entre fermes, seulement vers les k plus proches voisines (`road.neighbours`)
- `C = {P1, P2, P3}`

**Paramètres**
- `a_j` : lait prêt à la ferme j (L) ; `r_j` : fin de traite ; `l_j` : collecte au plus tard (optionnel)
- `p_j` : prix payé à l'éleveur ; `π_c` : valeur d'un litre arrivé en classe c (DT/L)
- `U_c` : âge maximal de la classe c (3, 6, 10 h) ; `μ` : marge de sécurité (15 min)
- `Q`, `K` : capacité d'une citerne, nombre de camions ; `F` : coût fixe d'un camion utilisé
- `d_ij`, `τ_ij` : distance (km) et temps de trajet (h) ; `c_ij` : coût d'un trajet (gasoil, entretien, chauffeur)
- `s_j` : temps de service (branchement + pompage) ; `δ` : déchargement au hub ; `h` : coût horaire du chauffeur
- `H` : fermeture de la réception ; `λ` : pénalité par litre laissé
- `T_s`, `L_s`, `m_s` : heure de départ, charge à bord et nombre de camions du départ s

**Variables**
- `x_ij ∈ {0,1}` : un camion prend l'arc i → j ; `y_j ∈ {0,1}` : la ferme j est collectée
- `w_jc ∈ {0,1}` : le lait de j arrive en classe c ; `z_r ∈ {0,1}` : le passage r est utilisé
- `b_j ∈ {0,1}` : j est sur la dernière tournée permise de son camion
- `u_j` : charge après j ; `t_j` : arrivée à la ferme j ; `t_r` : arrivée au passage r
- `e_j` : heure d'arrivée au hub du lait de j (son âge à l'arrivée vaut `e_j − r_j`)

**Fonction objectif**

```
max  Σ_j Σ_c (π_c − p_j)·a_j·w_jc − Σ_(i,j) c_ij·x_ij − h·(Σ_j s_j·y_j + δ·Σ_r z_r)
     − F·Σ_(s,j) x_sj − λ·Σ_j a_j·(1 − y_j)
```

**Contraintes**

```
(1)  Σ_i x_ij = Σ_k x_jk = y_j            ∀j ;   Σ_i x_ir = Σ_k x_rk = z_r   ∀r
(2)  Σ_j x_sj ≤ m_s  (camions au hub)  ;  = 1  (camion déjà en route)
(3)  u_j ≥ L_s + a_j − Q(1 − x_sj) ,  u_j ≥ u_i + a_j − Q(1 − x_ij) ,  a_j·y_j ≤ u_j ≤ Q
(4)  t_j ≥ T_s + τ_sj − M(1 − x_sj) ,  t_j ≥ t_i + s_i + τ_ij − M(1 − x_ij) ,
     t_r ≥ t_i + s_i + τ_i0 − M(1 − x_ir) ,  t_j ≥ t_r + δ + τ_0j − M(1 − x_rj)
(5)  r_j·y_j ≤ t_j ≤ l_j
(6)  e_j ≥ t_j + s_j + τ_j0 − M(1 − x_j0 − Σ_r x_jr) ,  e_i ≥ e_j − M(1 − x_ij) ,  e_j ≤ H
(7)  Σ_c w_jc = y_j ,  e_j − r_j ≤ U_c − μ + M(1 − w_jc)
(8)  Σ_j a_j·y_j ≤ Σ_s (Q − L_s)·Σ_j x_sj + Q·Σ_r z_r
(9)  b_j ≥ Σ_(i ∈ R ∪ S⁰) x_ij ,  b_j ≥ b_i + x_ij − 1 ,  Σ_r x_jr ≤ 1 − b_j
```

(1) une visite au plus par ferme ; (2) flotte ; (3) charge, remise à zéro après un passage au hub ;
(4) temps, qui éliminent aussi les sous-tours ; (5) on collecte après la traite ; (6) heure d'arrivée au
hub, partagée par toutes les fermes d'une tournée ; (7) classe de fraîcheur ; (8) coupe de capacité ;
(9) deux tournées au plus par camion (`S⁰` : départs qui n'ont plus droit à un passage).

**Pourquoi ces choix**
- Classes binaires plutôt qu'un produit âge × litres : chaque ferme est collectée en entier ou pas du tout,
  donc la valeur `π_c·a_j` est une constante et le modèle reste linéaire, avec les mêmes paliers que la production.
- Formulation à deux indices : `e_j` propagé le long de la tournée évite d'indicer les variables par camion.
- Marge μ : un plan calé pile sur 3 h bascule en P2 au moindre retard. Le plan vise 2 h 45 ; le classement
  réel à l'arrivée utilise les vrais seuils.
- Graphe des k plus proches voisins : plus réaliste, et c'est ce qui fait tenir le modèle dans la licence pip
  de Gurobi (2 000 variables, 2 000 contraintes) utilisée dans Docker. Avec un graphe complet, la limite est
  dépassée dès 25 fermes.

  | Instance (8 voisins) | Variables | Contraintes |
  |---|---|---|
  | 20 fermes, 4 camions | 568 | 1 233 |
  | 25 fermes, 5 camions | 756 | 1 575 |
  | 30 fermes, 6 camions | 972 | 1 969 |

- Grands M calculés contrainte par contrainte et coupe (8) : sur le prototype à 30 fermes, la coupe seule a
  fait passer l'écart d'optimalité de 80 % à 2 % en 20 s.
- Limite de calcul en unités de travail Gurobi (`WorkLimit`) et nombre de threads fixé (2, un par scénario
  en parallèle) : mêmes données, même résultat sur toutes les machines, seule la durée change.
  `MIPFocus = 1` a donné la meilleure solution sur tous les scénarios testés.
- Arrêt anticipé : un calcul s'arrête quand la meilleure solution n'a pas progressé depuis 2,5 unités de
  travail. Sur l'exemple, la solution finale arrive après 1,2 unité sur 20 : le plan passe de 30 s à 6 s
  pour le même résultat. Les scénarios, indépendants, sont résolus en parallèle.
- Objectif `distance` (approche classique, pour comparer) : objectif hiérarchique, d'abord le plus de litres
  collectés, ensuite le moins de km. Les résultats sont évalués avec la même comptabilité.

---

## 3. Journée simulée

`engine.py` avance d'un événement au suivant : fin de traite, arrivée d'un camion, fin de pompage,
déchargement au hub (le lait est classé), lait gâté à la ferme (10 h après la traite), bouchons annoncés
(`road.traffic`), accident imprévu, panne, retard de traite. Les temps de trajet ont un bruit (`noise`)
à graine fixe.

Quand un camion est libre, la décision vient de l'utilisateur (mode `simulation`, action `T2>F05`,
`T2>HUB` ou `WAIT`), du solveur (`simplex`) ou des deux (`hybrid`, bouton `SIMPLEX`). Les modes et les
types d'événements sont ceux de MilkProduction (`CLOCK_JUMP`, `AUTO_FIRED`, `ACTION_FIRED`, `WAIT`,
`DECISION_REQUIRED`, `TIME_REACHED`), plus `REPLAN`.

Le solveur reçoit l'état courant : camions au hub, camions en route avec leur charge et le lait à bord
(classé P1 à P4 selon leur heure de retour), fermes restantes. Le poids des arcs est le trafic prévu sur
les trois prochaines heures.

- `plan_fixe` suit le plan du matin et saute les arrêts devenus impossibles.
- `reoptimisation` relance le solveur après un imprévu : retard au-delà de `replan_threshold_min`, panne,
  retard de traite, accident, lait gâté, arrêt impossible. Les bouchons annoncés ne déclenchent rien.
  Le modèle suppose un trafic constant pendant un calcul : un nouveau plan n'est donc adopté que s'il fait
  mieux que le plan actuel une fois rejoué heure par heure jusqu'au soir, sans bruit ni imprévu futur.
- Une panne sans numéro de camion frappe le camion qui a le plus de lait à collecter devant lui, pour
  pénaliser chaque pilotage de la même façon.

---

## 4. Résultats sur l'exemple

20 fermes, 4 camions, 48 300 L (`data/sample_input.json`). Données synthétiques et prix modifiables :
les chiffres illustrent la méthode.

Plan optimal (`POST /fraicheur/solve`, 6 s) : 20 014 DT, tout le lait collecté (45 800 L en P1,
2 500 L en P2), 391 km, 4 camions, écart d'optimalité ≤ 4,1 %, 572 variables et 1 249 contraintes.

**Scénarios** (`POST /fraicheur/scenarios`, 5 s au plus par scénario, en parallèle)

| Scénario | Profit (DT) | Écart | Part P1 | Km |
|---|---|---|---|---|
| Cas de base | 20 500 | | 100 % | 398 |
| Approche classique (distance) | 16 253 | −4 247 | 68 % | 334 |
| Un camion de moins | 16 810 | −3 690 | 61 % | 417 |
| Gasoil +50 % | 20 347 | −153 | 100 % | 398 |
| Routes lentes (−25 %) | 18 953 | −1 547 | 85 % | 407 |
| Traites 1 h plus tard | 20 500 | 0 | 100 % | 398 |
| Lait P1 +20 % | 33 058 | +12 558 | 100 % | 398 |
| Pic de production (+25 %) | 23 566 | +3 066 | 82 % | 490 |
| Fermeture à 12:00 | 20 498 | −2 | 100 % | 398 |

Le cas de base est recalculé en partant aussi des tournées trouvées par les scénarios, et s'il s'améliore,
les scénarios repartent de ses nouvelles tournées : aucun écart ne vient d'un cas de base mal résolu.
Contrôles à la main : la prime P1 donne 0,2 × 1,30 × 48 300 = 12 558 DT ; le gasoil plus cher coûte environ
0,5 × 0,77 DT/km × 398 km. Valoriser la fraîcheur rapporte 4 247 DT par jour par rapport à l'approche
classique.

**Pilotage de la journée** (`POST /fraicheur/simulations/compare`, bruit 10 %, graine 7 ; le plan fixe et
la ré-optimisation partent du même plan du matin)

| Pilotage | Journée calme | Journée perturbée |
|---|---|---|
| Approche classique, plan fixe | 16 639 DT, 48 300 L | 11 179 DT, 40 100 L |
| Fraîcheur, plan fixe | 20 257 DT, 48 300 L | 15 516 DT, 43 300 L |
| Fraîcheur, ré-optimisation | 20 257 DT, 48 300 L | 19 156 DT, 48 300 L |

Journée perturbée : panne du camion le plus chargé à 07:30, traite de F08 en retard d'une heure, accident
de 10:00 à 11:30 (trajets ×1,6). La ré-optimisation confie les fermes du camion en panne aux autres camions
et collecte tout le lait. Un jour calme, ses deux recalculs ont été rejetés par la simulation : elle fait
alors exactement comme le plan fixe.

Le classement reste le même sur trois graines, et avec un budget réduit (3 s pour le plan du matin, 1 s
par recalcul) qui imite une machine lente :

| Budget | Graine | Classique | Plan fixe | Ré-optimisation |
|---|---|---|---|---|
| normal | 7 | 11 179 | 15 516 | 19 156 |
| normal | 11 | 11 696 | 15 510 | 17 942 |
| normal | 23 | 11 176 | 16 679 | 18 653 |
| réduit | 7 | 11 179 | 15 855 | 18 617 |
| réduit | 11 | 11 696 | 14 088 | 17 076 |
| réduit | 23 | 11 176 | 15 191 | 18 814 |

Sur une autre machine, les montants changent un peu (limite de calcul) mais le classement reste le même.

---

## 5. Branchement avec les autres modules (suggestion)

Rien n'est envoyé automatiquement. La réponse de `POST /fraicheur/solve`, comme le résultat d'une journée
simulée, contient un champ `integration` que la page affiche dans la carte « Suggestion pour les autres
modules » (bouton « Copier le JSON ») :

| Module | Champ | Contenu |
|---|---|---|
| Mélange | `blending_sources` | une ligne par ferme et par classe, au format `Source` du mélange ; `cost` = prix d'achat + transport par litre |
| Production | `production` | jetons par classe ; `initial_milk` = jetons P1 (l'API production ne prend que du P1) |
| Pollution | `pollution.wasted_milk` | jetons de lait laissé, gâté ou arrivé gâché |
| Énergie | `energy.cooling_kwh_by_hour` | froid au hub heure par heure, à ajouter au `demand_kwh` |

La production et la pollution comptent le lait en jetons sans facteur de conversion fixé dans le dépôt.
Proposition : 1 jeton = 1 000 L (une journée de 40 000 à 60 000 L donne 40 à 60 jetons, l'ordre de la
capacité P1 de la production). Le facteur se règle dans `config.json` (`litres_par_jeton`) ou par requête
(`integration.litres_per_token`).

---

## 6. Structure du module

```
collecte_fraicheur/
├── config.json      # litres par jeton, kWh de froid par litre, seuils de repli
├── config.py        # lit config.json et les seuils du module production
├── schema.py        # contrat JSON : CollectionInput / CollectionOutput
├── graph.py         # distances, temps, k plus proches voisins, temps de service
├── model.py         # modèle gurobipy (fonction pure)
├── solver.py        # résolution, reconstruction des tournées, affichage console
├── economics.py     # comptabilité commune au plan et à la simulation, sorties vers les autres modules
├── engine.py        # journée simulée
├── scenarios.py     # scénarios prédéfinis et comparaison
├── loader.py        # import CSV / Excel / JSON
├── api.py           # routes FastAPI (préfixe /fraicheur)
├── data/            # sample_input.json, farms.csv, sample_input.xlsx (mêmes 20 fermes)
└── tests/           # 29 tests
```

---

## 7. Données et API

Entrée : seules les fermes sont obligatoires (`id`, `x`, `y` en km, `litres`, `ready_time`) ; le reste
a une valeur par défaut (`GET /fraicheur/sample`).

```json
{
  "farms": [{"id": "F01", "x": 10.3, "y": 9.6, "litres": 2500, "ready_time": "07:30", "fat": 3.99, "protein": 3.04}],
  "hub":   {"open_time": "04:30", "close_time": "14:00"},
  "fleet": {"trucks": 4, "capacity_l": 10000, "fuel_price": 2.2, "fixed_cost": 60, "max_trips": 2},
  "prices": {"P1": 1.30, "P2": 1.10, "P3": 0.85, "purchase_price": 0.85, "uncollected_penalty": 0.30}
}
```

Fichiers : JSON complet ; CSV d'une ligne par ferme ; Excel avec une feuille `fermes` et une feuille
optionnelle `parametres` (colonnes `section`, `champ`, `valeur`). Les en-têtes sont reconnus en français
ou en anglais (`quantite`/`litres`, `traite`/`ready_time`, `mg`/`fat`...).

| Route | Rôle |
|---|---|
| `GET /fraicheur/sample`, `GET /fraicheur/config` | exemple d'entrée ; seuils et litres par jeton utilisés |
| `POST /fraicheur/upload` | fichier → `CollectionInput` (erreur 422 avec la ligne en cause) |
| `POST /fraicheur/solve` | plan optimal |
| `GET /fraicheur/scenarios/presets`, `POST /fraicheur/scenarios` | scénarios |
| `GET /fraicheur/disruptions/sample` | perturbations d'exemple |
| `POST /fraicheur/simulations` | démarre une journée (`mode`, `policy`, `disruptions`, `noise`, `seed`) |
| `POST /fraicheur/simulations/{id}/step` | décision (`T2>F05`, `T2>HUB`, `WAIT`, `SIMPLEX`) |
| `GET /fraicheur/simulations/{id}/topology` | hub, fermes et routes, pour la carte |
| `POST /fraicheur/simulations/compare` | même journée, trois pilotages |

`disruptions` : absent = perturbations d'exemple, `[]` = journée sans imprévu.

---

## 8. Lancer

```bash
# depuis la racine du dépôt
python -m collecte_fraicheur.solver collecte_fraicheur/data/sample_input.json     # plan en console
python -m collecte_fraicheur.scenarios collecte_fraicheur/data/sample_input.json  # tableau des scénarios
uvicorn collecte_fraicheur.api:app --reload --port 8006                          # http://127.0.0.1:8006/docs
pytest collecte_fraicheur/tests
```

Avec Docker, le service `fraicheur` (port 8006) passe par Nginx sous `/api/fraicheur/` ; la page du front
est « Collecte fraîcheur ». Les scénarios et la comparaison des pilotages lancent plusieurs calculs
(20 à 60 s selon la machine) ; le délai Nginx de cette route est de 300 s.

---

## 9. Limites

- Flotte homogène : une seule capacité Q.
- Une traite par ferme dans le plan ; la traite du soir serait une deuxième journée.
- Une ferme est collectée en entier ou pas du tout ; une ferme plus grosse qu'une citerne n'est pas collectée.
- Chaque lot garde sa classe dans la citerne, alors qu'en réalité le lait est mélangé.
- Trafic constant pendant un calcul : la simulation corrige cette approximation avant d'adopter un plan ;
  un réseau espace-temps serait exact mais dépasserait la licence pip.
- Au-delà d'environ 15 fermes, Gurobi s'arrête souvent avant de prouver l'optimalité ; l'écart est renvoyé.
