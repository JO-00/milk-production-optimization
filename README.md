# Intégration : Zero-Waste B2B Dairy Micro-Hub

Une seule application : **un front React**, **un Nginx** qui sert de passerelle, et **les 6 modules** de l'équipe. Tout se lance avec une commande.

```
Navigateur → Nginx :8080 ─┬─ /                → front React
                          ├─ /api/collecte/   → collecte   (CVRP)
                          ├─ /api/fraicheur/  → collecte fraîcheur (PLM + horizon glissant)
                          ├─ /api/blending/   → mélange    (PL)
                          ├─ /api/production/ → production (Petri temporisé + simplexe)
                          ├─ /api/pollution/  → pollution  (Petri + MILP)
                          ├─ /api/energy/     → énergie    (PL multi-période)
                          └─ /workforce/      → employés   (Streamlit, en iframe)
```

**Règle unique de la passerelle :** `/api/<service>/X` → `http://<service>:8000/X`.
Côté front, on écrit donc exactement le chemin de la doc Swagger du service :
`call('pollution', '/sim/init', …)`, `call('energy', '/energy/solve', …)`.

---

## 1. Arborescence du dépôt

```
milk-production-optimization/
├── optimisation du collecte du lait/   # collecte   → uvicorn main:app (dans ce dossier)
├── collecte_fraicheur/                # collecte fraîcheur → uvicorn collecte_fraicheur.api:app
├── blending/                          # mélange    → uvicorn blending.api:app
├── MilkProduction/                    # production → uvicorn MilkProduction.API.app:app
├── Pollution/                         # pollution  → uvicorn Pollution.API.app:app
├── energy/                            # énergie    → uvicorn energy.api:app
├── frontend/                          # React + Vite
├── nginx/nginx.conf
├── docker/ (python.Dockerfile, web.Dockerfile)
└── docker-compose.yml
```

### Modifications faites dans le code de l'équipe (à signaler)

- **blending/loader.py** : ajout de `load_uploaded`. `api.py` l'importait mais elle n'existait pas, donc **l'API du mélange ne démarrait pas** (`ModuleNotFoundError`). Les 47 tests du module passent toujours (`cd blending && pytest tests`).
- **Pollution/API/app.py** : ajout de `GET /sim/topology` (structure du réseau, même format que la production) pour dessiner le graphe dans le front. Rien d'autre n'a changé.

### Ce qui manque encore

- **Employés** : le dossier Streamlit n'est pas dans le dépôt. Le service est commenté dans `docker-compose.yml` ; quand le dossier est ajouté, décommenter le bloc `workforce` avec le bon dossier et le bon fichier, et rajouter `workforce` dans le `depends_on` de `web`.
- Le README de MilkProduction mentionne `GET /config`, mais la route n'existe pas dans `MilkProduction/API/app.py` (le front n'en a pas besoin).

Si un module a besoin d'une bibliothèque qui n'est pas dans `docker/python.Dockerfile`, l'ajouter là, puis relancer `docker compose up --build`.

---

## 2. Lancer

```bash
docker compose up --build
```

- Application : **http://localhost:8080**
- Swagger de chaque service, pour tester directement :
  - collecte : http://localhost:8001/docs
  - collecte fraîcheur : http://localhost:8006/docs
  - mélange : http://localhost:8002/docs
  - production : http://localhost:8003/docs
  - pollution : http://localhost:8004/docs
  - énergie : http://localhost:8005/docs
  - employés (Streamlit) : http://localhost:8501/workforce (quand le module sera ajouté)

La page **Vue d'ensemble** affiche l'état de chaque service (en ligne / hors ligne).

**Pourquoi tout passe par Nginx :**
- le front n'a qu'une seule adresse ;
- il n'y a pas de problème de CORS ;
- si un service plante, Nginx renvoie une 502 pour ce service seulement, et le reste de l'application continue de marcher (adresse résolue à la volée via le DNS de Docker).

Le code est monté dans les conteneurs (`./:/app`) avec `--reload` : une modification d'un fichier Python est prise en compte sans rebuild.

---

## 3. Développer le front sans Docker

```bash
# Lancer son service sur son port (le même que dans docker-compose), par exemple :
uvicorn Pollution.API.app:app --reload --port 8004

cd frontend
npm install
npm run dev        # http://localhost:5173
```

Vite reproduit la même règle que Nginx (voir `vite.config.js`).

---

## 4. Le front, page par page

Toutes les pages sont branchées sur les vraies API et ont été testées avec le code du dépôt.

| Page | Fichier | Contenu |
|---|---|---|
| Vue d'ensemble | `src/pages/Overview.jsx` | Chaîne du lait, état en ligne / hors ligne de chaque service |
| Collecte | `src/pages/Collecte.jsx` | Fermes, Q et K modifiables ; carte avec les tournées en couleur ; tableau des tournées |
| Collecte fraîcheur | `src/pages/CollecteFraicheur.jsx` | Autre approche de la collecte : plan optimal, journée simulée, scénarios (voir `collecte_fraicheur/README.md`) |
| Mélange | `src/pages/Melange.jsx` | Données modifiables + import de fichiers ; affectation, qualité, manque, prix duaux, scénarios |
| Production | `src/pages/Production.jsx` | **Graphe du réseau de Petri animé** ; 3 modes ; décisions en cliquant sur le graphe ou sur les boutons ; rejeu de la simulation du simplexe |
| Pollution | `src/pages/Pollution.jsx` | **Graphe du réseau** ; tir manuel ; plan optimal (badges ×n sur le graphe) ; pilote automatique rejoué étape par étape |
| Énergie | `src/pages/Energie.jsx` | Graphiques 24 h, coût marginal (prix duaux), scénarios |
| Employés | `src/pages/Employes.jsx` | App Streamlit intégrée (iframe), dès que le service tourne |

Composants partagés :
- `src/components/PetriGraph.jsx` : dessine n'importe quel réseau de Petri à partir de `places / transitions / arcs`, avec une mise en page automatique en couches ;
- `src/components/useReplay.js` et `Player.jsx` : animation étape par étape (vitesse, aller à la fin) ;
- `src/components/ui.jsx` : `Page`, `Card`, `Stat`, `Table`, `ErrorBox`, `JsonView`, `useApi`.

---

## 5. Étape suivante (si le temps le permet) : le pipeline

Un petit service `pipeline` qui enchaîne les modules pour simuler une journée complète :

1. **collecte** → litres ramassés par ferme ;
2. ces litres deviennent les `available_l` du **mélange** ;
3. le lait affecté, converti en jetons, devient l'`initial_milk` de la **production** ;
4. le `P4` final de la production devient le `wasted_milk` de la **pollution** ;
5. le besoin en énergie de la production (jetons × 0,1 kWh) est passé à **énergie**, qui renvoie le coût.

C'est la première chose à couper si on manque de temps.
