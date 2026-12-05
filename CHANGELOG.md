# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Le projet suit le
[versionnage sémantique](https://semver.org/lang/fr/).

## [1.0.0] - 2026-12-05

Première version publiée.

### Ajouté

- Collecte des parties et des timelines par l'API Riot (reprise sans perte, limite de débit
  respectée), archive brute, base SQLite ou MySQL / MariaDB avec migrations Alembic.
- Modèles entraînés maison : probabilité de victoire à chaque minute, repères par rang et par
  rôle, références par champion (MASTER et plus), draft (enregistré seulement s'il bat la
  référence naïve).
- Diagnostic en 3 priorités au plus, classement des morts et coût de chacune en points de
  probabilité de victoire, rapport d'après-partie avec les minutes citées.
- Objectifs suivis, suivi des erreurs d'une partie à l'autre, analyse propre au jungler.
- API locale protégée par jeton, serveur MCP (Claude Desktop, Claude Code), rapport automatique
  après chaque partie avec analyse du replay par une IA (Gemini, Claude), fiches de connaissances.
- « Le mot du coach » par un modèle de langage (facultatif), avec garde-fou : message rejeté s'il
  contient un nombre absent des faits, un lien, une image ou du HTML.
- Démo sans clé Riot (`lolcoach-demo`) et option `--graphique` qui enregistre la courbe de
  probabilité de victoire d'une partie fictive, morts annotées (`pip install -e ".[demo]"`).
- Audit OWASP Top 10 du dépôt, revue de sécurité automatique des PR, CI sur Python 3.11 et 3.13,
  MariaDB et versions figées.
- Guide de déploiement d'une démo en ligne : `docs/DEPLOIEMENT_DEMO.md`, `Dockerfile`, `fly.toml`.
- Workflow de publication : un tag `v*` construit la wheel et le sdist et les attache à la release.

[1.0.0]: https://github.com/mohamed-ali-akir/lol-coach-ia/releases/tag/v1.0.0
