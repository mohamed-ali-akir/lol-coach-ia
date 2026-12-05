# Héberger une démo en ligne

Ce dépôt ne contient **aucune démo déjà en ligne** : rien n'est déployé, aucun compte n'a été créé. Ce guide et les fichiers `Dockerfile`, `.dockerignore` et `fly.toml` permettent de le faire soi-même, pas à pas, sur [Fly.io](https://fly.io). Sans compte et sans secret, ces fichiers ne font rien.

## Ce qui est hébergé

L'API du projet (`lolcoach-api`), sur une base de **parties simulées** : la même que celle de `lolcoach-demo`, construite une fois à la fabrication de l'image. Il n'y a ni clé Riot, ni donnée réelle, ni modèle de langage (`LOLCOACH_LLM` reste à `aucun`), et la route de synchronisation est désactivée faute de clé Riot.

L'API n'est pas un site web : c'est un service JSON protégé par jeton, que l'onglet Coach de [LoL Companion](https://github.com/mohamed-ali-akir/lol-companion) ou `curl` interrogent. Pour la montrer à un recruteur, il faut lui donner le jeton de démo (sans valeur : les données sont fictives) ; on peut le changer à tout moment.

## Variables et secrets

| Nom | Où | Rôle |
|---|---|---|
| `LOLCOACH_API_TOKEN` | **secret** (`fly secrets set`) | jeton d'accès, au moins 16 caractères. Sans lui, le conteneur refuse de démarrer : c'est ce qui rend la configuration inactive tant qu'on ne l'a pas fourni |
| `LOLCOACH_API_ALLOWED_HOSTS` | `fly.toml`, section `[env]` | nom public du service (`<app>.fly.dev`) ; l'API refuse tout autre nom d'hôte |
| `LOLCOACH_API_ALLOW_REMOTE`, `LOLCOACH_API_HOST`, `LOLCOACH_API_PORT` | `Dockerfile` | écoute sur `0.0.0.0:8080` derrière le proxy HTTPS de Fly |
| `DATABASE_URL`, `LOLCOACH_MODELS_DIR` | `Dockerfile` | base et modèles de démonstration, dans l'image |

Ne mets jamais le jeton dans `fly.toml`, dans le `Dockerfile` ni dans un commit.

## Pas à pas

1. **Créer un compte Fly.io** et installer `flyctl` ([doc officielle](https://fly.io/docs/flyctl/install/)), puis `fly auth login`. Fly.io demande une carte bancaire ; vérifie les tarifs en vigueur avant de continuer.
2. **Choisir un nom d'application** libre, par exemple `lolcoach-demo-ton-pseudo`, et le remplacer aux deux endroits de `fly.toml` (`app` et `LOLCOACH_API_ALLOWED_HOSTS`, suffixé de `.fly.dev`).
3. **Créer l'application sans la déployer** :
   ```bash
   fly apps create lolcoach-demo-ton-pseudo
   ```
4. **Poser le jeton** (généré au hasard, à noter pour le donner) :
   ```bash
   fly secrets set LOLCOACH_API_TOKEN="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')" --stage
   ```
   `--stage` enregistre le secret sans redémarrer ; il est pris en compte au déploiement. Le jeton s'affiche dans ton historique de shell : change-le après la démonstration si cela t'importe.
5. **Déployer** depuis la racine du dépôt :
   ```bash
   fly deploy
   ```
   La construction de l'image simule 600 parties et entraîne les modèles (quelques dizaines de secondes).
6. **Vérifier** :
   ```bash
   curl https://lolcoach-demo-ton-pseudo.fly.dev/health          # sans jeton : {"status": "ok"}
   curl -H "Authorization: Bearer LE_JETON" https://lolcoach-demo-ton-pseudo.fly.dev/status
   ```
   Le puuid du joueur fictif est `demo-joueur-fictif-0000000000000000000000` : `/players/<puuid>/diagnostic` et `/players/<puuid>/report` donnent le diagnostic et le rapport de la démo.

## Arrêter, changer le jeton, supprimer

- Changer le jeton : `fly secrets set LOLCOACH_API_TOKEN=…` (redéploie).
- Tout supprimer : `fly apps destroy lolcoach-demo-ton-pseudo`.
- La machine s'arrête toute seule sans trafic (`auto_stop_machines`) : le premier appel après une pause prend quelques secondes.

## Essayer l'image en local

```bash
docker build -t lolcoach-demo .
docker run --rm -p 8080:8080 -e LOLCOACH_API_TOKEN=un-jeton-de-demo-1234 \
  -e LOLCOACH_API_ALLOWED_HOSTS=localhost lolcoach-demo
curl http://localhost:8080/health
```

Sans `LOLCOACH_API_TOKEN`, le conteneur s'arrête avec « Refus de démarrer ».

## Limites

- Le `Dockerfile` et `fly.toml` n'ont pas pu être exécutés lors de leur écriture (ni Docker ni `flyctl` dans l'environnement de travail) : relis les sorties de l'étape 5 et signale toute erreur.
- L'image de base `python:3.13-slim` est désignée par son étiquette, pas par son empreinte : épingle-la (`python:3.13-slim@sha256:…`) pour une construction reproductible.
- Les routes d'écriture (objectifs) modifient la base de l'image : les changements sont perdus à chaque redémarrage de la machine, ce qui convient à une démo.
