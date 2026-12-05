# Audit de sécurité : OWASP Top 10 (2025) et OWASP Top 10 for LLM Applications (2025)

| | |
|---|---|
| Date | 05/12/2026 |
| Commit audité | `c894ad8` (branche `main`), corrections dans les commits qui suivent |
| Méthode | audit assisté par IA, relu par l'auteur ; outils : lecture du code (API, IA, MCP, relais, client LoL, collecte, base, CI), recherche de motifs dangereux (`shell=True`, `pickle`, SQL formaté, `verify=False`…), pytest, ruff, mypy (strict), actionlint. Semgrep et ZAP n'ont pas été lancés. |
| Périmètre | `src/lolcoach/` entier, `.github/`, `pyproject.toml`, `requirements-lock.txt` |

Le projet tourne sur le PC du joueur : une API locale (`lolcoach-api`, jeton obligatoire), un serveur MCP en stdio, une surveillance du client LoL, un relais par GitHub. Il envoie des données de partie et des captures du replay à des modèles de langage (Gemini, Claude, Ollama, `agy`, `claude -p`) : la section LLM s'applique.

## Synthèse

| Catégorie | État | Constats ouverts | Contrôle automatique |
|---|---|---|---|
| A01 Contrôle d'accès défaillant | protégé | aucun | `tests/test_api.py` |
| A02 Mauvaise configuration de sécurité | protégé | 1 faible | `tests/test_api.py`, revue IA |
| A03 Chaîne d'approvisionnement logicielle | partiel | 1 moyenne | Dependabot, actions épinglées par SHA, actionlint (local) |
| A04 Défaillances cryptographiques | protégé | 1 faible | `tests/test_api.py`, `tests/test_client_lol.py` |
| A05 Injection | protégé | aucun (1 élevée corrigée) | `tests/test_attaques_llm.py`, `tests/test_ia.py`, `tests/test_robustesse.py` |
| A06 Conception non sécurisée | protégé | 1 faible | `tests/test_relais.py` |
| A07 Défaillances d'authentification | protégé | aucun | `tests/test_api.py` |
| A08 Intégrité des logiciels ou des données | partiel | 1 moyenne | `tests/test_logistic.py`, `tests/test_connaissances.py` |
| A09 Journalisation et alerte | partiel | 1 faible | aucun |
| A10 Conditions exceptionnelles | protégé | aucun | `tests/test_robustesse.py`, `tests/test_apres_partie.py` |
| LLM01 Injection de prompt | protégé | aucun | `tests/test_attaques_llm.py`, `tests/test_ia.py` |
| LLM02 Divulgation d'informations sensibles | protégé | 1 faible | `tests/test_ia.py` |
| LLM05 Traitement de sortie non sécurisé | partiel | 1 moyenne (1 élevée corrigée) | `tests/test_attaques_llm.py`, `tests/test_report.py` |
| LLM06 Autonomie excessive | partiel | 1 moyenne | `tests/test_ia.py` |
| LLM10 Consommation non bornée | protégé | 1 faible | `tests/test_api.py` |

**Bilan : 0 critique, 1 élevée (corrigée), 4 moyennes, 6 faibles.** Chaque PR passe aussi par la revue de sécurité IA (`.github/workflows/audit-ia.yml`), qui croise son diff avec ce document.

## Constat corrigé

### E1 (élevée, LLM05 / A05) : liens, images et HTML acceptés dans les textes écrits par une IA

- **Avant** : le rapport rédigé par l'IA (`apres_partie.after_game`) était enregistré en base et dans `donnees/rapports/<partie>.md` sans autre contrôle que les nombres inventés ; l'outil MCP `enregistrer_rapport` faisait de même. Le « mot du coach » refusait `http(s)://` et `www.` mais laissait passer `![](//hôte/image.png)`, `<img onerror=…>`, `<script>` et `javascript:`.
- **Scénario** : un adversaire écrit une consigne dans le chat de la partie (ou dans son pseudo). Elle apparaît sur les captures du replay ; l'IA de vision la recopie dans « cause » ou « solution », qui vont au rédacteur. Un modèle qui obéit ajoute une image Markdown distante (fuite de données par l'adresse dès que le rapport est ouvert dans un aperçu Markdown) ou un faux lien de connexion Riot, dans un rapport auquel le joueur fait confiance.
- **Test qui échouait d'abord** : `tests/test_attaques_llm.py` (commit `8255f11`). Modèles simulés qui obéissent à l'injection, 9 formes de charge (image, lien Markdown, URL nue, `www.`, `//hôte`, `<img>`, `<script>`, `javascript:`, `<https://…>`) ; 15 tests échouaient. Complément (commit `269bed5`) : 2 formes de plus (lien de référence avec `https&#58;&#47;&#47;`, `javascript&#58;`) et des cas isolés de `markup_problem`, dont le faux positif « ton or < celui du jungler > 500 » ; 7 tests échouaient. Second complément : 3 contournements de la règle des définitions de lien (`> [1]: https\://evil.example/…`, `- [1]: …`, `> [1]: javascript\:alert(1)`) ajoutés à `test_markup_problem_rejects_reference_links_entities_and_tags`.
- **Correction** (commit `ad97c24`, complétée par `269bed5` puis par le correctif du contournement) : `markup_problem` (`src/lolcoach/coach/llm.py:224-251`) refuse tout lien, image Markdown, définition de lien de référence (`[1]: …`), entité HTML (`&#58;`, `&colon;`) ou balise HTML ; la définition de lien est reconnue aussi derrière un préfixe de conteneur (citation `>`, liste `-`, `*`, `+`, `1.`), et une barre oblique inverse devant `:` ou `/` est refusée (CommonMark la retire à l'affichage) ; une comparaison comme « ton or < celui du jungler > 500 » reste acceptée (tests `test_markup_problem_*`). Appliqué au mot du coach (`coach/llm.py:325`), au rapport rédigé, qui est alors remplacé par le rapport factuel avec un avertissement (`apres_partie.py:288-290`), et à l'outil MCP `enregistrer_rapport`, qui refuse le texte (`mcp_server.py:218-220`). Un rapport normal (titres, gras, listes) reste accepté (test `test_a_clean_ai_report_is_still_accepted`).

## Détail par catégorie (OWASP Top 10 : 2025)

### A01 Contrôle d'accès défaillant

- **Protège** : jeton exigé sur toutes les routes sauf `/health` (`src/lolcoach/api/app.py:109-115`), vérifié avant la lecture du corps ; documentation interactive désactivée par défaut (`app.py:187-191`) ; écoute sur `127.0.0.1` par défaut, refus de démarrer hors du PC sans `LOLCOACH_API_ALLOW_REMOTE=1` et jeton fort (`src/lolcoach/api/server.py:138-146`) ; identifiants de chemin validés par expressions régulières (`app.py:48-49`, `src/lolcoach/riot.py:46-47`) ; un objectif ne se supprime qu'avec le puuid de son joueur (`app.py:327-332`).
- **Manque** : rien de notable. L'API a un seul jeton, qui donne accès à tous les joueurs de la base : c'est voulu pour un outil personnel.
- **Gravité** : aucun constat.

### A02 Mauvaise configuration de sécurité

- **Protège** : `Host` vérifié contre le DNS rebinding (`app.py:106-108`) ; aucune autorisation CORS ; en-têtes `nosniff`, `no-store`, `no-referrer` (`app.py:201-207`) ; en-tête `Server` retiré (`server.py:175`) ; erreurs internes sans détail (`app.py:228-235`) ; `.env` ignoré par Git, `.env.example` sans valeur ; CI en `permissions: contents: read` et `persist-credentials: false`.
- **F1 (faible)** : un fichier de jeton déjà présent (`donnees/api-token`) est relu sans vérifier ses droits (`server.py:52-57`) : s'il a été créé à la main en 644, le jeton est lisible par les autres comptes du PC. *Piste* : refuser ou corriger (`chmod 600`) un fichier lisible par d'autres sous Linux et macOS.

### A03 Défaillances de la chaîne d'approvisionnement logicielle

- **Protège** : actions GitHub épinglées par SHA (`.github/workflows/ci.yml:116`, `audit-ia.yml`), image MariaDB épinglée par empreinte (`ci.yml:136`) ; versions figées testées en CI (`requirements-lock.txt`, job `versions-figees`) ; Dependabot hebdomadaire pour pip et les actions (`.github/dependabot.yml`) ; outils de vérification aux versions figées (`ci.yml:126`).
- **M1 (moyenne)** : aucune recherche de vulnérabilités connues dans les dépendances en CI, et `requirements-lock.txt` n'a pas de hachages (`pip install --require-hashes` impossible). *Piste* : job `pip-audit -r requirements-lock.txt` ; générer le fichier avec `pip-compile --generate-hashes`.

### A04 Défaillances cryptographiques

- **Protège** : jeton de 256 bits (`secrets.token_urlsafe(32)`, `server.py:58`), comparaison en temps constant (`app.py:112`), fichier créé en 600 de façon atomique (`server.py:60-71`) ; client LoL contacté en TLS avec le seul certificat racine de Riot fourni (`src/lolcoach/client_lol/__init__.py:21-29`) ; API Riot en HTTPS, clé dans l'en-tête `X-Riot-Token` (`riot.py:197`) et jamais dans l'URL.
- **F2 (faible)** : l'API locale parle HTTP en clair. Sans risque sur `127.0.0.1` ; hors du PC, le jeton circule en clair et seul un avertissement le dit (`server.py:145-146`). La Replay API est vérifiée sans contrôle du nom d'hôte (`client_lol/replay.py:136`), ce qui reste limité à `127.0.0.1` et au certificat de Riot. *Piste* : refuser l'écoute hors du PC sans proxy HTTPS déclaré.

### A05 Injection

- **Protège** : SQLAlchemy Core avec paramètres liés partout ; les seules requêtes brutes sont des `PRAGMA` constants (`src/lolcoach/db.py:355-367`) ; commandes d'IA lancées sans interpréteur de commandes, gabarit découpé avant remplacement (`src/lolcoach/ia/fournisseurs.py:248-290`) ; scripts `.cmd` de npm contournés sous Windows pour ne pas passer par `cmd.exe` (`fournisseurs.py:171-201`) ; option `--upload-pack` refusée dans le nom du dépôt distant du relais (`src/lolcoach/relais.py:105`) ; chemins construits seulement à partir d'identifiants validés (`src/lolcoach/archive.py:35-40`, `apres_partie.py:251`, `src/lolcoach/connaissances.py:215-222`) ; aucun `pickle`, `eval`, `shell=True`.
- **Corrigé** : E1 (sortie des IA, voir plus haut).
- **Gravité** : aucun constat ouvert.

### A06 Conception non sécurisée

- **Protège** : « les faits ne passent jamais par le modèle » : le texte factuel est calculé sans IA et reste affiché intact (`src/lolcoach/coach/llm.py:1-27`) ; toute étape d'IA peut échouer sans perdre le rapport factuel (`apres_partie.py:284-300`) ; le relais n'exécute rien qui vienne de la demande, seulement l'identifiant de vidéo de 11 caractères et le rôle (`relais.py:202-218`) ; seul le processus du jeu peut être fermé après les captures (`apres_partie.py:152-159`).
- **F3 (faible)** : toute personne qui peut pousser une branche `relais-fiches-*` sur le dépôt fait lancer `agy` sur le PC (quota du compte Google), sans plafond de demandes par jour. *Piste* : plafond quotidien dans `lolcoach-relais surveiller`.

### A07 Défaillances d'authentification

- **Protège** : jeton porteur obligatoire, d'au moins 16 caractères (`app.py:178`, `server.py:140-150`), 256 bits par défaut ; schéma `Bearer` exigé ; jeton de l'API et clés retirés de l'environnement des commandes d'IA (`fournisseurs.py:208-219`).
- **Gravité** : aucun constat (pas de limitation des essais, sans objet face à un jeton de 256 bits sur une écoute locale).

### A08 Défaillances d'intégrité des logiciels ou des données

- **Protège** : modèles enregistrés en JSON, jamais en `pickle` (`src/lolcoach/modele/logistic.py:3-13`) ; réponses de Riot, d'op.gg (`src/lolcoach/opgg.py:40-44`, taille et profondeur bornées) et des IA validées avant usage ; une erreur relevée par une IA n'entre en base qu'avec un code du catalogue, une minute valide et une confiance entre 0 et 1 (`src/lolcoach/suivi/store.py:201-224`) ; fiches de connaissances créées « à valider » (`src/lolcoach/fiches_cli.py:66-70`).
- **M2 (moyenne, aussi LLM04)** : avec `LOLCOACH_FICHES_AUTO_VALIDER=1`, les fiches qu'une IA tire d'une vidéo YouTube de tiers sont validées sans relecture, puis fournies au rédacteur : une vidéo piégée peut empoisonner les conseils. *Piste* : garder la validation d'office hors du relais, afficher un avertissement à chaque création, et passer le contenu des fiches par `markup_problem`.

### A09 Défaillances de journalisation et d'alerte

- **Protège** : rejets des IA journalisés avec leur raison (`coach/llm.py:326`), avertissements de l'analyse d'après-partie gardés dans le résultat (`apres_partie.py:281-294`) ; aucun secret dans les journaux (clé Riot dans un en-tête, messages d'erreur fixes).
- **F4 (faible)** : les refus de l'API (jeton invalide, `Host` refusé) ne sont pas journalisés, et uvicorn tourne en `warning` (`server.py:175`) : une page web qui sonde l'API locale passe inaperçue. *Piste* : `log.warning` dans `_Gate._refuse` pour les 400 et 401, avec un compteur.

### A10 Mauvaise gestion des conditions exceptionnelles

- **Protège** : erreurs métier traduites en codes HTTP au message fixe (`app.py:224-239`) ; corps trop gros refusé même sans `Content-Length` (`app.py:116-146`) ; enveloppes d'erreur des IA reconnues pour ne pas passer pour une analyse vide (`fournisseurs.py:114-127`) ; la surveillance survit à une partie qui ne s'analyse pas (`apres_partie.py:344-348`) ; nombres géants et types inattendus des réponses d'IA écartés (`store.py:213-224`).
- **Gravité** : aucun constat.

## OWASP Top 10 for LLM Applications (2025)

Données envoyées aux modèles : faits de la partie (sans pseudo, `src/lolcoach/coach/contexte.py:56-89`), erreurs repérées, notes du joueur, fiches validées, build d'op.gg, captures du replay (vision), texte factuel (mot du coach).

### LLM01 Injection de prompt

- **Protège** : toute donnée va entre balises `<donnees>` en JSON, avec « </ » neutralisé pour qu'aucun texte ne ferme la balise (`src/lolcoach/ia/consignes.py:156-159`) ; consigne explicite d'ignorer toute instruction des données (`consignes.py:101`, `consignes.py:148`, `coach/llm.py:75`) ; « </ » neutralisé aussi pour le mot du coach (`coach/llm.py:304`) ; noms de champion réduits aux caractères attendus dans le texte factuel (`src/lolcoach/coach/redaction.py:49-52`) ; textes de l'IA de vision bornés à 400 caractères avant d'aller au rédacteur (`apres_partie.py:228`).
- **Défense en profondeur** : on suppose que l'injection réussit parfois ; ce qui compte est que la sortie soit validée (LLM05).
- **Tests d'attaque** : `tests/test_attaques_llm.py` (consigne dans le chat de la partie et dans un pseudo, modèles qui obéissent), `tests/test_ia.py::test_report_prompt_keeps_data_inside_its_tags`, `test_vision_prompt_keeps_reason_and_facts_inside_its_tags`.

### LLM02 Divulgation d'informations sensibles

- **Protège** : aucun pseudo en base ni dans les données envoyées (puuid seulement) ; `ANTHROPIC_API_KEY`, `RIOT_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `LOLCOACH_API_TOKEN`, `DATABASE_URL` retirés de l'environnement des commandes d'IA (`fournisseurs.py:208-219`, test `test_commands_do_not_receive_the_project_keys`).
- **F5 (faible)** : les captures du replay montrent les pseudos des dix joueurs au-dessus des champions ; elles partent chez Google ou Anthropic quand une IA de vision en ligne est choisie. *Piste* : le dire dans `docs/COACH_IA.md` ; proposer Ollama pour la vision.

### LLM05 Traitement de sortie non sécurisé

- **Protège** : erreurs vues par l'IA limitées aux codes du catalogue, minute et confiance vérifiées, 30 au plus (`store.py:201-224`) ; mot du coach refusé s'il cite un nombre absent des faits, est trop long ou contient un lien, une image ou du HTML (`coach/llm.py:224-246`, `coach/llm.py:317-327`) ; rapport rédigé refusé pour les mêmes balises, nombres inventés signalés « À vérifier » (`apres_partie.py:284-294`) ; rapports, preuves et notes bornés en taille (`store.py:26-28`).
- **Corrigé** : E1.
- **M3 (moyenne)** : les textes libres de l'IA de vision (`resume` de chaque moment, stocké dans `situations.detail` sous la forme « [source] résumé » (`store.py:256-260`), `preuve` des erreurs, nom et description des propositions) sont enregistrés sans le filtre `markup_problem` (`store.py:80-84`, `store.py:296-301`) ; la CLI et le serveur MCP les réaffichent. *Piste* : appliquer `markup_problem` au résumé avant `situations.detail`, dans `_evidence` et aux propositions (texte neutralisé ou écarté, noté dans `ignored`).

### LLM06 Autonomie excessive

- **Protège** : `claude -p` lancé avec `--tools Read` (seul outil disponible) et `--strict-mcp-config` (aucun serveur MCP) (`fournisseurs.py:59-68`, test `test_claude_code_preset_only_has_the_read_tool`) ; les IA n'écrivent jamais en base directement : leur réponse passe par la validation ; le serveur MCP n'offre aucun outil de suppression ni d'accès au système.
- **M4 (moyenne)** : l'outil `Read` de `claude -p` n'est pas restreint au dossier des captures : une injection réussie peut lui faire lire un fichier du PC (`~/.ssh`, `.env`) et le recopier dans le rapport local. L'exfiltration par lien ou image est désormais bloquée (E1), mais le contenu resterait écrit dans `donnees/rapports/`. *Piste* : `--allowedTools "Read(<dossier des captures>/**)"` et lancement dans un dossier temporaire ; réglage équivalent pour `agy`.

### LLM10 Consommation non bornée

- **Protège** : plafond horaire d'appels payants sur l'API (`app.py:149-166`, 20 par défaut) ; une seule synchronisation à la fois (`app.py:260-261`) ; délai de 600 s par commande, 40 images au plus, sortie lue jusqu'à 200 000 caractères (`fournisseurs.py:38-40`) ; `max_tokens` et effort réglés pour Claude, 400 jetons pour Ollama (`coach/llm.py:52-56`) ; op.gg borné en taille et en temps, avec cache de 24 h (`opgg.py:40-41`).
- **F6 (faible)** : la surveillance automatique et la CLI n'ont pas de plafond d'appels par heure (une analyse par partie jouée, donc bornée en pratique). *Piste* : réutiliser `Quota` dans `lolcoach-auto`.

## Revue de sécurité IA des PR (`.github/workflows/audit-ia.yml`)

Chaque PR non brouillon, ouverte depuis une branche du dépôt, est relue par un agent selon l'OWASP Top 10 (2025) et le Top 10 LLM, croisé avec ce document. Le contenu de la PR est traité comme une donnée non fiable (injection de prompt possible) ; la conception suppose qu'une injection peut réussir et limite ce que l'agent peut en faire.

- **L'agent peut** : lire les fichiers du dépôt avec `Read`, `Grep` et `Glob`, dont `.audit-ia/pr.diff`, `pr.stat` et `pr.log`, préparés par une étape shell ; rendre un JSON conforme à un schéma strict (nombre de constats par gravité, `summary_markdown`).
- **L'agent ne peut pas** : lancer une commande (ni Bash, ni `git`, ni `gh`), écrire un fichier, aller sur le web, publier lui-même un commentaire ou pousser. `--permission-mode dontAsk` refuse tout outil hors de la liste autorisée, au lieu du mode automatique de l'action ; 30 tours et 20 minutes au plus.
- **Secrets** : le jeton OAuth et le jeton GitHub restent dans l'environnement du processus de l'agent. D'où l'interdiction de `Read(//proc/**)` et `Read(//sys/**)` (sinon une consigne cachée dans le diff ferait lire `/proc/self/environ` et le recopierait dans le commentaire public) et `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`, qui retire les secrets de l'environnement des sous-processus. Avant publication, une sortie contenant `sk-ant-`, `ghp_`, `ghs_` ou `github_pat_` fait échouer le job.
- **Configuration apportée par la PR** : `CLAUDE.md`, `AGENTS.md`, `.mcp.json` et les dossiers `.claude/`, à toute profondeur, ainsi que les liens symboliques, sont supprimés de l'espace de travail avant la revue (ils restent visibles dans le diff).
- **Publication** : une étape shell construit le commentaire avec `jq` (le texte ne passe que par l'environnement, jamais par une interpolation dans un `run:`), neutralise les mentions `@`, puis crée ou met à jour un seul commentaire repéré par le marqueur `<!-- audit-ia -->`.
- **Fail-closed** : sortie vide, JSON invalide ou champ manquant, et tout constat critique, font échouer le job.
- **Déclencheur** : `pull_request` uniquement ; forks et brouillons ignorés ; sans le secret `CLAUDE_CODE_OAUTH_TOKEN`, la revue est sautée et le dépôt reste vert. Une PR ouverte depuis une branche du même dépôt reçoit les secrets et peut modifier le workflow lui-même : le risque se limite aux collaborateurs qui ont le droit de pousser.
- **Contrôle automatique** : `actionlint` et `bash -n` sur chaque bloc `run:` ; programme `jq` testé sur une sortie contenant backticks, apostrophes et `$(`.

## Constats ouverts, par gravité

| N° | Gravité | Catégorie | Constat | Piste |
|---|---|---|---|---|
| M1 | moyenne | A03 | pas d'audit de vulnérabilités des dépendances, lock sans hachages | `pip-audit` en CI, `--generate-hashes` |
| M2 | moyenne | A08 / LLM04 | fiches d'IA validées d'office avec `LOLCOACH_FICHES_AUTO_VALIDER=1` | avertissement, filtre des fiches |
| M3 | moyenne | LLM05 | résumés (`situations.detail`), preuves et propositions de l'IA de vision non filtrées | `markup_problem` dans `store.py` |
| M4 | moyenne | LLM06 | `Read` de `claude -p` non borné à un dossier | règle `Read(<dossier>/**)` |
| F1 | faible | A02 | droits du fichier de jeton existant non vérifiés | refuser ou corriger en 600 |
| F2 | faible | A04 | API en HTTP clair hors du PC | exiger un proxy HTTPS déclaré |
| F3 | faible | A06 | relais sans plafond de demandes | plafond quotidien |
| F4 | faible | A09 | refus de l'API non journalisés | `log.warning` dans `_Gate` |
| F5 | faible | LLM02 | pseudos visibles sur les captures envoyées | documenter, vision locale |
| F6 | faible | LLM10 | pas de plafond horaire hors de l'API | `Quota` dans `lolcoach-auto` |

## Historique

| Date | Commit | Changement |
|---|---|---|
| 05/12/2026 | `c894ad8` | premier audit OWASP Top 10 (2025) et Top 10 LLM ; E1 corrigé (`8255f11` test, `ad97c24` correction) ; revue de sécurité IA sur chaque PR (`.github/workflows/audit-ia.yml`) |
| 05/12/2026 | `e858496` | revue IA durcie : agent limité à `Read`, `Grep`, `Glob` en mode `dontAsk`, `/proc` et `/sys` interdits, commentaire unique publié par le workflow ; filtre E1 étendu aux liens de référence et aux entités HTML, comparaisons « < … > » de nouveau acceptées ; M3 précisé (`situations.detail`) |
