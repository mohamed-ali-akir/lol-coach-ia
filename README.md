# LoL Coach IA

[![CI](https://github.com/mohamed-ali-akir/lol-coach-ia/actions/workflows/ci.yml/badge.svg)](https://github.com/mohamed-ali-akir/lol-coach-ia/actions/workflows/ci.yml)
[![Licence : MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

![Courbe de probabilité de victoire d'une partie fictive : l'équipe passe de 50 % à presque 0 %, avec les morts du joueur marquées d'une croix rouge et annotées de leur coût en points (2:20 seul face à plusieurs adversaires, −10 pts ; 7:03 escarmouche, −16 pts).](docs/captures/winprob.png)

*Graphique produit par `lolcoach-demo --graphique`, sur une partie fictive : la probabilité de victoire minute par minute et ce que chaque mort a coûté.*

Un coach pour League of Legends qui repose sur **des modèles entraînés maison** à partir de vraies parties classées, et pas sur un simple chatbot.

Il fait ce que fait un coach :

1. **Il diagnostique** : tes statistiques comparées à celles des joueurs de ton rang et de ton rôle, et **3 priorités au plus**, une par thème (farm, phase de lane, survie, vision, jeu en équipe, combat, jungle). Un retard ne devient une priorité que s'il est net et qu'il ne peut guère venir du hasard : un joueur dans la moyenne n'en reçoit en général aucune.
2. **Il montre les moments clés** : chaque mort est classée (pris seul à plusieurs, gank, duel perdu…) et chiffrée en points de probabilité de victoire, **à la minute près**.
3. **Il donne un conseil et un exercice** pour chaque point faible.
4. **Il fixe des objectifs** (« 5,3 de farm par minute sur tes 10 prochaines parties ») et vérifie s'ils sont tenus.
5. **Il te compare aux meilleurs sur ton champion** : or, farm, monstres et zone de la carte minute par minute, chez les joueurs MASTER, GRANDMASTER et CHALLENGER.
6. **Il analyse ton jungle** : pathing reconstitué, premier clear, présence avant les objectifs, temps dans la jungle adverse, écart avec le jungler adverse.
7. **Il suit tes erreurs d'une partie à l'autre** : un catalogue de codes fixes, des taux par situation rencontrée, et un statut pour chacune (récurrente, en progrès, corrigée…).
8. **Il regarde le replay** (facultatif) : après chaque partie, les moments clés sont capturés en images et une IA (Gemini, Claude) y relève les erreurs, puis rédige un rapport de coach. Voir [docs/COACH_IA.md](docs/COACH_IA.md).

Exemple de sortie (`lolcoach-coach rapport`) :

```
Partie du 13/06/2026 : Ahri (mid), défaite en 29:12, 1/7/3.

Le fil de la partie
Ton équipe a eu jusqu'à 86 % de chances de gagner (à 16:40) avant de laisser filer la partie.

Les moments qui ont coûté le plus cher
- 6:28, duel perdu : 1 adversaire sur toi, aucun allié à portée. Les chances de victoire de ton équipe
  passent de 55 % à 46 % (coût estimé : 9 points). L'adversaire prend un dragon dans la foulée.
  À retenir : Note ce qui a fait perdre le duel (niveau, objets, sorts d'invocateur en recharge)…
```

## Stack

Python 3.11 ou plus. SQLAlchemy et Alembic (SQLite par défaut, MySQL ou MariaDB possibles), scikit-learn et numpy pour les modèles, httpx pour l'API Riot, FastAPI pour l'API locale, un serveur MCP pour Claude ; IA facultatives : Gemini, Claude. Détail des choix dans [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Essayer sans clé Riot

Il faut Python 3.11 ou plus (`git` aussi, pour le relais de fiches).

```bash
python -m venv .venv
source .venv/bin/activate              # Windows : .venv\Scripts\activate
pip install -e ".[dev]"
lolcoach-demo                          # simule 600 parties, entraîne les modèles, affiche diagnostic et rapport
```

La démo utilise des **parties simulées** : elle montre le fonctionnement, pas la qualité réelle des modèles.

Pour régénérer le graphique de tête (demande matplotlib, en option) :

```bash
pip install -e ".[demo]"
lolcoach-demo --dossier "$(mktemp -d)/demo" --graphique docs/captures/winprob.png
```

Une démo en ligne peut être hébergée : voir [docs/DEPLOIEMENT_DEMO.md](docs/DEPLOIEMENT_DEMO.md).

## Aperçu

Sortie réelle de la démo (hors ligne, sans clé ni compte Riot), début de l'affichage, le reste est coupé :

```bash
lolcoach-demo
```

```
Simulation de 600 parties…
Entraînement des modèles…
  Entraîné sur 480 parties, testé sur 120 parties plus récentes.
  Précision : 74,9 % (référence naïve : 49,0 %)
  Score de Brier : 0.155 (référence : 0.250, plus bas = mieux)
  Écart de calibration : 2,5 % (0 = probabilités parfaitement fiables)
  Précision selon le moment de la partie : 0-5 min : 54,3 %, 5-10 min : 68,2 %, 10-15 min : 73,0 %, 15-20 min : 78,6 %, 20-25 min : 84,5 %, 25-30 min : 88,4 %, 30-35 min : 83,3 %, 35+ min : 88,4 %

==============================================================================
Diagnostic au poste de mid : 30 parties (7 victoires), comparé aux joueurs Or.
Fiabilité : bonne.

Tes 3 priorités
1. Phase de lane · Écart d'or à 15 min face à ton adversaire direct : -632 or en moyenne, contre -177 or pour les joueurs comparables. Tu fais mieux que 28 % d'entre eux.
   En partie : Joue ta phase de lane pour l'avance : échange quand ta vague est plus grosse, rentre à la base sur une vague poussée.
   Pour t'entraîner : Revois tes 5 premières minutes en replay : repère chaque retour à la base et ce qu'il t'a fait perdre.
2. Survie · Morts par 10 minutes : 1,5 en moyenne, contre 1,0 pour les joueurs comparables. Tu fais mieux que 32 % d'entre eux.
   En partie : Avant d'avancer, demande-toi où sont les adversaires que tu ne vois pas.
   Pour t'entraîner : Fixe-toi un maximum de 4 morts par partie pendant 5 parties, quitte à jouer trop prudemment.
3. Farm · Farm par minute : 4,5 /min en moyenne, contre 6,0 /min pour les joueurs comparables. Tu fais mieux que 8 % d'entre eux.
   En partie : Entre deux actions, reviens toujours sur une vague de sbires plutôt que d'errer.
   Pour t'entraîner : 10 minutes par jour en outil d'entraînement : dernier coup sur chaque sbire, sans objets ni sorts.
[…]
```

## Utilisation avec tes vraies parties

```bash
cp .env.example .env                   # puis colle ta clé Riot dedans (developer.riotgames.com)

# 0. Vérifier que tout fonctionne avec ta clé (une partie, rien n'est enregistré)
lolcoach-collecte verifier "TonPseudo#EUW"

# 1. Constituer la base de comparaison : des joueurs de ton rang et leurs parties…
lolcoach-collecte classement GOLD II
# … et les meilleurs joueurs, pour les références par champion (pas de division au sommet)
lolcoach-collecte classement CHALLENGER
lolcoach-collecte classement MASTER --max 1000
lolcoach-collecte parties --joueurs 50 --par-joueur 20 --boule-de-neige

# 2. Tes propres parties (affiche ton identifiant « puuid », à réutiliser ensuite)
lolcoach-collecte joueur "TonPseudo#EUW" --parties 30

# 3. Entraîner les modèles
lolcoach-entrainer

# 4. Le coach
lolcoach-coach diagnostic PUUID
lolcoach-coach rapport PUUID                       # dernière partie
lolcoach-coach objectifs PUUID --proposer
lolcoach-coach objectifs PUUID --creer cs_per_min
lolcoach-coach erreurs PUUID                       # erreurs récurrentes, corrigées…
```

Avec une clé de développement (100 requêtes toutes les 2 minutes, 2 requêtes par partie), on récupère environ **1 400 parties par heure**. La collecte s'interrompt sans perte (Ctrl+C), ne retélécharge jamais une partie connue, et retente toute seule à la collecte suivante une partie dont le téléchargement a échoué.

**Si tu changes de type de clé Riot** (clé de développement → clé personnelle ou de production), les identifiants de joueurs déjà en file deviennent invalides : Riot les calcule par application. Les parties déjà collectées restent utilisables ; relance simplement `classement` et `joueur` pour reconstituer la file.

`verifier` teste toute la chaîne (compte, rang, liste des parties, partie, timeline, analyse) et dit ce qui passe ou non. Il liste aussi les types d'événements que Riot envoie et que le projet ignore : c'est la première chose à relancer si un jour la collecte se met à échouer après un changement de l'API.

Pour construire la base de ton rang : `lolcoach-collecte classement PLATINUM II`, puis `lolcoach-collecte parties --rang PLATINUM --joueurs 30`.

Autres commandes de collecte : `completer` (timelines manquantes ; une timeline que Riot dit absente 3 fois n'est plus redemandée), `reimporter` (reconstruit la base depuis l'archive, sans contacter Riot), `parties --rafraichir-apres 24` (reprend les joueurs déjà vus).

## Le coach IA : Claude, Gemini, replay automatique

Tout est décrit dans [docs/COACH_IA.md](docs/COACH_IA.md). En bref :

```bash
pip install -e ".[mcp,gemini]"
lolcoach-mcp                         # le coach dans Claude Desktop / Claude Code (ton abonnement)
lolcoach-auto surveiller --replay    # rapport détaillé après chaque partie, replay compris
lolcoach-fiches video <lien YouTube> --role JUNGLE   # fiches de connaissances à valider
```

| Commande | Rôle |
|---|---|
| `lolcoach-mcp` | serveur MCP : Claude lit tes parties, tes erreurs et les fiches, puis enregistre son rapport. |
| `lolcoach-auto` | surveille le client LoL ; à chaque fin de partie : collecte, erreurs, captures du replay, analyse par une IA de vision, rapport rédigé |
| `lolcoach-fiches` | transforme une vidéo éducative en fiches (API Gemini ou appli Gemini), que tu relis et valides |

**Build du patch en cours** : `lolcoach-coach build Belveth --role JUNGLE` affiche le build d'op.gg (objets, runes, sorts, ordre des compétences, avec leurs taux de victoire), et chaque rapport rédigé par une IA le reçoit : il prime sur les builds des fiches. Seuls le champion et le rôle sont envoyés à op.gg (serveur public prévu pour les applis), réponse gardée 24 h dans `donnees/cache/opgg` ; `LOLCOACH_OPGG=0` coupe l'appel.

Les IA possibles : API Gemini (`gemini-4-argon`), Gemini par Google Antigravity (`agy -p`), Claude Code (`claude -p`, abonnement), API Claude, ou toute autre commande. Ce qu'elles renvoient est validé : seuls les codes du catalogue d'erreurs sont acceptés, et un rapport qui cite des nombres absents des données porte la mention « À vérifier ».

## Dans LoL Companion

L'onglet **Coach** de [LoL Companion](https://github.com/mohamed-ali-akir/lol-companion) affiche le diagnostic, les rapports et les objectifs. Il parle à ce projet par une API locale :

```bash
pip install -e ".[api]"
lolcoach-api                           # écoute sur http://127.0.0.1:8765
```

Au premier lancement, un jeton d'accès est écrit dans `donnees/api-token` : colle-le dans l'onglet Coach.

## Le mot du coach, par un modèle de langage (facultatif)

Tout fonctionne sans : le texte de base est complet et gratuit. Avec `--ia`, un modèle de langage ajoute **après** ce texte quelques phrases de coach (« Le mot du coach »). Les faits ne passent jamais par le modèle : ils restent affichés tels quels.

| `LOLCOACH_LLM` | Coût | Remarques |
|---|---|---|
| `aucun` (défaut) | gratuit | texte de base |
| `ollama` | gratuit | modèle local, [Ollama](https://ollama.com) doit tourner sur ton PC ; modèle par défaut `gemma3:4b` (`ollama pull gemma3:4b`, 3,3 Go) |
| `claude` | payant | `pip install -e ".[claude]"` et `ANTHROPIC_API_KEY` ; modèle par défaut `claude-opus-5-5`, `LOLCOACH_LLM_MODEL=claude-haiku-5-5` coûte bien moins cher |

Garde-fou : le modèle ne reçoit que le texte factuel, et son message est rejeté s'il est trop long ou contient **un seul nombre ou une seule minute absents des faits** (signe compris ; seuls les petits nombres de 0 à 5, comme « 2 ou 3 conseils », sont libres), des chiffres regroupés autrement, une évolution « de X % à Y % » inversée, un lien, une image ou du HTML. En cas de rejet ou de panne, tu obtiens le texte de base seul.

Essai avec de vrais modèles locaux (Ollama 0.40, processeur seul à 4 cœurs, 12 textes de la démo) :

| Modèle | Messages acceptés | Temps par message | Ce qu'on lit |
|---|---|---|---|
| `gemma3:4b` | 12 sur 12 | 12 à 16 s | conseils clairs, quelques maladresses de français |
| `llama3.2` (3 milliards de paramètres) | 11 sur 12 | 8 à 15 s | plus vague, parfois confus ; le message rejeté recopiait le rapport |

Limite : un petit modèle peut écrire une phrase approximative, voire contraire aux faits, sans aucun chiffre faux, et aucune vérification automatique ne le détecte. C'est la raison pour laquelle le modèle n'écrit qu'un court message et jamais le rapport lui-même : la première version, qui faisait réécrire tout le rapport, était rejetée une fois sur deux avec `llama3.2` et laissait passer des contresens (« tu as gagné 1 match sur 5 » pour un score 1/5/0). **Les chiffres du texte de base font foi.**

L'API Claude n'a pas été appelée avec une vraie clé. Ce qui est vérifié : la requête construite par le vrai SDK `anthropic` (paramètres acceptés, en-têtes, corps), la lecture de ses réponses et de ses erreurs (clé refusée, débit, surcharge, panne réseau, page web renvoyée par un proxy), face à un serveur simulé. Ce qui ne l'est pas : la qualité du texte écrit par Claude et l'acceptation réelle de la requête par l'API.

## Ce que les modèles savent faire, et leurs limites

| Modèle | Rôle | Comment il est évalué |
|---|---|---|
| Probabilité de victoire | chances de l'équipe à chaque minute, à partir de l'écart d'or, d'XP, des tours, dragons, etc. | sur des parties plus récentes que celles d'entraînement : précision, score de Brier, **calibration** |
| Repères | répartition de chaque statistique par rang, rôle et résultat | nombre de parties par groupe ; repli sur « tous rangs » si un rang manque de données |
| Draft | victoire selon les 10 champions | face à une prédiction naïve ; n'est enregistré que s'il fait mieux qu'elle, ce qui demande des dizaines de milliers de parties (pas encore le cas sur 1 659 vraies parties) |
| Références par champion | quartiles d'or, d'XP, de farm et de monstres à chaque minute, zone occupée par les junglers, sur les parties MASTER et plus | publiées à partir de 20 parties du champion à ce rôle |

Résultats sur 1 659 vraies parties EUW (Or II, Argent II, Platine II), modèle entraîné sur les 1 327 plus anciennes, testé sur les 332 plus récentes. Chiffres affichés par `lolcoach-entrainer` et `benchmarks/stabilite.py`, reportés de [docs/QUALITE.md](docs/QUALITE.md) : les parties ne sont pas versionnées, ils ne se refont qu'avec une collecte personnelle.

| Mesure | Modèle | Référence naïve |
|---|---|---|
| Probabilité de victoire : bonnes prédictions | 73,4 % | 48,9 % |
| Probabilité de victoire : score de Brier (plus bas = mieux) | 0,171 | 0,250 |
| Probabilité de victoire : écart de calibration | 1,4 % | |
| Draft : bonnes prédictions | 51,8 % (non enregistré, perte logarithmique pire) | 49,4 % |

À savoir avant de s'y fier :

- **La position des joueurs n'est connue qu'environ une fois par minute.** « Pris seul » veut dire « probablement seul ».
- **Le coût d'une mort est une estimation** : la baisse de probabilité de victoire autour de la mort, partagée entre les coéquipiers morts au même moment.
- **Le rang d'une partie est approximatif** : c'est celui du joueur par lequel elle a été trouvée.
- L'API de Riot ne dit rien des sorts ratés, du placement en combat ni de l'état des vagues. Un coach humain qui regarde la vidéo voit plus.
- Il faut **au moins quelques centaines de parties** de ton rang pour des repères fiables, et 5 de tes parties à un rôle pour un diagnostic (30 pour une fiabilité « bonne »).
- **Ce qui a été vérifié** sur de vraies parties et avec de vrais services, et ce qui ne l'a pas encore été : [docs/QUALITE.md](docs/QUALITE.md#ce-qui-a-été-vérifié-et-ce-qui-ne-la-pas-encore-été).

## Sécurité et vie privée

- La clé Riot et la clé du modèle de langage restent dans `.env`, jamais dans Git ni dans les journaux.
- La base ne contient **aucun pseudo** : les joueurs sont désignés par l'identifiant opaque de Riot (puuid).
- L'API n'écoute que sur ton PC, exige un jeton sur toutes ses routes sauf `/health` (et `/docs` et `/openapi.json` avec `--docs`) et le vérifie **avant de lire le corps de la requête** (limité à 16 Ko), vérifie l'en-tête `Host`, n'autorise aucun site web à lire ses réponses, et plafonne les réécritures payantes par heure.
- Les modèles sont des fichiers **JSON** : pas de fichier binaire exécutable à l'ouverture (pickle).
- Tout ce qui vient de l'extérieur (réponses de Riot, du modèle de langage, requêtes HTTP) est validé avant usage.
- Le client LoL et le replay ne sont contactés que sur `127.0.0.1`, avec le seul certificat racine de Riot (fourni) ; les IA en ligne de commande sont lancées sans interpréteur de commandes, la consigne en un seul argument (Claude Code n'y a que l'outil de lecture de fichiers, et les données de la consigne sont balisées comme données, pas comme consignes) ; leurs réponses n'entrent en base qu'une fois validées (codes du catalogue, minutes, confiance, textes bornés) ; un texte rédigé par une IA qui contient un lien, une image ou du HTML est refusé.
- Audit OWASP Top 10 (2025) assisté par IA : [docs/OWASP.md](docs/OWASP.md), revue IA sur chaque PR.

Ce projet n'analyse que des parties **terminées**. Un produit public doit être enregistré auprès de Riot et respecter ses [règles développeur](https://developer.riotgames.com/policies/general). LoL Coach IA n'est ni approuvé ni soutenu par Riot Games.

## Développement

```bash
ruff check .          # style
mypy                  # types, mode strict
pytest -q             # 565 tests sans réseau (réponses Riot, client LoL et IA simulés)
python benchmarks/mesures.py   # temps de chaque étape, pour vérifier qu'une modification ne ralentit rien

# Les mêmes tests sur MySQL / MariaDB :
LOLCOACH_TEST_DATABASE_URL=mysql+pymysql://utilisateur:motdepasse@localhost/ pytest -q
```

La CI lance le style, les types et les tests sur Python 3.11 et 3.13, puis les tests sur MariaDB et avec les versions figées de `requirements-lock.txt`, et vérifie que le paquet installé fait tourner la démo. `benchmarks/mesures.py` se lance à la main. Le fonctionnement interne, les choix de conception et la marche à suivre pour faire évoluer le projet (nouvelle statistique, migration de la base, changement de l'API Riot) sont dans [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Les mesures de performance, les optimisations faites et celles volontairement écartées sont dans [docs/PERFORMANCES.md](docs/PERFORMANCES.md). La qualité mesurée sur de vraies parties, et les défauts qu'elles ont permis de corriger, sont dans [docs/QUALITE.md](docs/QUALITE.md).

Ordres de grandeur (1 500 parties simulées) : entraînement complet en 3 secondes, diagnostic en 34 ms au premier calcul puis moins d'une milliseconde, rapport d'une partie en 3 ms.

## Feuille de route

Déjà fait : collecte des parties et des timelines (API Riot), archive brute ; diagnostic par rang et par rôle, 3 priorités ; probabilité de victoire et coût de chaque mort ; rapport d'après-partie avec les minutes citées ; objectifs suivis, API, onglet Coach dans LoL Companion ; Collecte MASTER, GRANDMASTER, CHALLENGER et références par champion ; statistiques et rapport propres au jungler ; suivi des erreurs d'une partie à l'autre (catalogue, situations, statuts) ; Serveur MCP (Claude Desktop, Claude Code) ; rapport automatique après chaque partie, captures du replay analysées par une IA ; fiches de connaissances tirées de vidéos éducatives.

- [ ] Rôles, duos et contres dans le modèle de draft
- [ ] Conseils avant la partie, pendant la sélection des champions
- [ ] Analyse du mental : résultats après deux défaites, selon l'heure, selon la longueur de la session
- [ ] Faire noter des rapports à l'aveugle par un joueur de haut niveau

## Licence

[MIT](LICENSE).
