# Démo en ligne : l'API de LoL Coach IA sur des parties SIMULÉES (aucune clé Riot, aucune donnée
# réelle). Voir docs/DEPLOIEMENT_DEMO.md. L'image ne démarre pas sans LOLCOACH_API_TOKEN.
FROM python:3.13-slim

RUN useradd --create-home --uid 10001 coach
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]"

# Base et modèles de démonstration, construits une fois pour toutes à la fabrication de l'image.
RUN lolcoach-demo --parties 600 --dossier /app/demo > /dev/null && chown -R coach /app/demo

USER coach
ENV DATABASE_URL=sqlite:////app/demo/lolcoach.db \
    LOLCOACH_MODELS_DIR=/app/demo/modeles \
    LOLCOACH_ARCHIVE_DIR= \
    LOLCOACH_API_HOST=0.0.0.0 \
    LOLCOACH_API_PORT=8080 \
    LOLCOACH_API_ALLOW_REMOTE=1
# À fournir au déploiement, jamais dans l'image :
#   LOLCOACH_API_TOKEN          secret, au moins 16 caractères
#   LOLCOACH_API_ALLOWED_HOSTS  nom public du service (ex. mon-app.fly.dev)
EXPOSE 8080
CMD ["lolcoach-api"]
