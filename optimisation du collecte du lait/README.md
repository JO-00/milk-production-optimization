# Backend FastAPI : tournées de collecte de lait

API qui reçoit les fermes (position, quantité), la capacité Q et le nombre de camions K,
puis renvoie les tournées optimales calculées par Gurobi (modèle CVRP / MTZ du cours).

## Fichiers

| Fichier | Rôle |
|---|---|
| `solveur.py` | Le modèle Gurobi (fonction `resoudre_tournees`). Aucun lien avec FastAPI. |
| `main.py` | L'API : modèles Pydantic (format des données) + route `POST /resoudre`. |
| `exemple.json` | Exemple de requête avec 8 fermes. |
| `requirements.txt` | Les bibliothèques à installer. |
| `Dockerfile` | La recette de l'image Docker. |
| `.dockerignore` | Les fichiers à ne pas copier dans l'image. |

## 1. Installation (PowerShell)

Copiez le dossier `backend_tournees` dans `c:\University\GL3\SEMESTRE 1\ro`, puis :

```powershell
cd "c:\University\GL3\SEMESTRE 1\ro\backend_tournees"
& "C:\Users\aktn6\AppData\Local\Programs\Python\Python313\python.exe" -m pip install -r requirements.txt
```

## 2. Lancer le serveur

```powershell
& "C:\Users\aktn6\AppData\Local\Programs\Python\Python313\python.exe" -m uvicorn main:app --reload
```

`--reload` relance le serveur automatiquement quand vous modifiez un fichier.
Pour arrêter : `Ctrl + C`.

## 3. Tester

**Le plus simple :** ouvrez http://127.0.0.1:8000/docs dans le navigateur,
cliquez sur `POST /resoudre` → **Try it out** → **Execute**. L'exemple à 8 fermes est déjà rempli.

**Depuis un second PowerShell :**

```powershell
cd "c:\University\GL3\SEMESTRE 1\ro\backend_tournees"
Invoke-RestMethod -Uri http://127.0.0.1:8000/resoudre -Method Post `
  -ContentType "application/json" -InFile exemple.json | ConvertTo-Json -Depth 5
```

Réponse attendue :

```json
{
  "Z": 83.9,
  "optimal": true,
  "nb_camions_utilises": 3,
  "tournees": [
    {"camion": 1, "trajet": [0, 5, 1, 8, 2, 0], "charge": 9000.0, "distance": 33.1},
    {"camion": 2, "trajet": [0, 6, 4, 0],       "charge": 6500.0, "distance": 22.5},
    {"camion": 3, "trajet": [0, 7, 3, 0],       "charge": 8500.0, "distance": 28.3}
  ],
  "temps_calcul_s": 0.067
}
```

## 4. Format de la requête

| Champ | Obligatoire | Description |
|---|---|---|
| `fermes` | oui | Liste de `{id, quantite, x, y}`. Les `id` commencent à 1 (0 = usine). |
| `Q` | oui | Capacité d'un camion (litres). |
| `K` | oui | Nombre de camions disponibles. |
| `usine` | non | Position `{x, y}` de l'usine, `(0, 0)` par défaut. |
| `distances` | non | Vraies distances : liste de `{de, vers, distance}` pour **tous** les couples (i, j), usine comprise. Si ce champ est donné, `x` et `y` ne sont plus nécessaires. |
| `limite_temps` | non | Temps max de calcul en secondes (60 par défaut). |

Exemple avec une matrice de distances (2 fermes) :

```json
{
  "Q": 100, "K": 2,
  "fermes": [{"id": 1, "quantite": 50}, {"id": 2, "quantite": 60}],
  "distances": [
    {"de": 0, "vers": 1, "distance": 5}, {"de": 1, "vers": 0, "distance": 5},
    {"de": 0, "vers": 2, "distance": 7}, {"de": 2, "vers": 0, "distance": 7},
    {"de": 1, "vers": 2, "distance": 3}, {"de": 2, "vers": 1, "distance": 3}
  ]
}
```

## 5. Erreurs renvoyées

| Code | Cas |
|---|---|
| 422 | Données invalides (id en double, coordonnées manquantes, distance manquante…). |
| 422 | **Problème infaisable** : une ferme dépasse Q, ou quantité totale > K × Q. Le message explique la cause. |
| 413 | Modèle trop grand pour la licence gratuite pip de Gurobi (environ 40 fermes et plus). Il faut la licence académique. |

## 6. Avec Docker (au lieu des étapes 1 et 2)

Il faut **Docker Desktop** installé et démarré (icône de la baleine dans la barre des tâches).
Avec Docker, pas besoin d'installer Python ni les bibliothèques sur le PC : tout est dans l'image.

```powershell
cd "c:\University\GL3\SEMESTRE 1\ro\backend_tournees"

# Construire l'image (une seule fois, puis après chaque modification du code)
docker build -t tournees-api .

# Lancer le conteneur : le port 8000 du PC est relié au port 8000 du conteneur
docker run -d --rm --name tournees -p 8000:8000 tournees-api
```

Ensuite, c'est comme avant : http://127.0.0.1:8000/docs, ou la commande `Invoke-RestMethod` de l'étape 3.

Commandes utiles :

```powershell
docker logs tournees        # voir le journal du serveur
docker stop tournees        # arrêter (le conteneur est supprimé grâce à --rm)
docker images tournees-api  # voir l'image (environ 320 Mo)
```

**Licence Gurobi :** la licence gratuite fournie avec `pip install gurobipy` marche aussi dans le conteneur
(le journal affiche `Restricted license - for non-production use only`). La même limite de taille s'applique
(environ 40 fermes). La licence académique classique (« Named-User ») est liée à un PC et ne marche pas dans un conteneur.
Pour de gros modèles dans Docker, il faut la licence **Academic WLS** (gratuite pour les étudiants, sur le site de Gurobi),
qu'on passe au conteneur avec `-v` ou des variables d'environnement.

## Comment ça marche (en bref)

1. FastAPI lit le JSON et Pydantic vérifie le format (types, valeurs positives…).
2. `main.py` construit le dictionnaire des distances `c[i, j]` (euclidiennes ou fournies).
3. `solveur.py` crée le modèle Gurobi (contraintes 1 à 6 du cours) et l'optimise.
4. On reconstruit les tournées en suivant les arcs `x[i, j] = 1` depuis l'usine, puis on renvoie le JSON.
