# Image de base : Python 3.13 version légère
FROM python:3.13-slim

# Dossier de travail dans le conteneur
WORKDIR /app

# 1) Installer les bibliothèques d'abord (cette étape est mise en cache
#    tant que requirements.txt ne change pas : les rebuilds sont rapides)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Copier le code
COPY solveur.py main.py exemple.json ./

# Le serveur écoute sur le port 8000
EXPOSE 8000

# 0.0.0.0 = accepter les connexions venant de l'extérieur du conteneur
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
