# Qualité sur de vraies parties

Ce document dit ce que valent les modèles et le diagnostic **sur de vraies parties**, et ce que ces données ont permis de corriger. Les chiffres de la démo viennent de parties simulées et ne disent rien du jeu réel ; ceux-ci, si.

## Les données (22/11/2026)

| | |
|---|---|
| Parties | 1 659 parties classées solo/duo (file 420), serveur EUW, toutes avec leur timeline |
| Rangs | Or II (986 parties), Argent II (338), Platine II (335), joueurs tirés du classement officiel |
| Joueurs suivis | 128, 12 à 15 dernières parties chacun |
| Période | patchs 15.5 à 16.23 : certains joueurs jouent peu, leurs dernières parties remontent à un an |
| Clé | clé de développement Riot, environ 70 minutes de collecte au total, aucun refus de Riot après correction du limiteur |

Les chiffres ci-dessous sont ceux des 1 659 parties ; la première évaluation, sur les 966 parties Or seules, est indiquée quand elle diffère.

Aucune donnée de joueur n'est versionnée : la base et l'archive restent sur la machine qui a collecté.

## La chaîne de collecte

`lolcoach-collecte verifier` passe toutes les étapes sur une vraie partie : compte, rang, liste des parties, partie, timeline, photos (écart de 37 à 60 s, puis de moins d'une seconde pour la dernière), événements. Riot envoie en plus des types d'événements que le projet ignore volontairement : achats, ventes et destructions d'objets, niveaux, sorts, pauses, fin de partie, kills spéciaux.

Sur la collecte complète : statistiques facultatives toutes présentes, aucune partie écartée pour un format inattendu, 4 parties écartées comme remakes ou sans rôles complets.

## Probabilité de victoire

Entraînée sur les 1 327 parties les plus anciennes, testée sur les 332 plus récentes.

| | Modèle | Référence naïve |
|---|---|---|
| Bonnes prédictions | 73,4 % (Or seul : 72,5 %) | 48,9 % |
| Score de Brier (plus bas = mieux) | 0,171 (Or seul : 0,177) | 0,250 |
| Écart de calibration | 1,4 % (Or seul : 2,8 %) | |

| Moment | 0-5 | 5-10 | 10-15 | 15-20 | 20-25 | 25-30 | 30-35 | 35+ min |
|---|---|---|---|---|---|---|---|---|
| Bonnes prédictions | 56,5 % | 68,0 % | 75,7 % | 78,8 % | 79,2 % | 78,7 % | 80,1 % | 79,7 % |

Le modèle est utile et ses probabilités sont fiables : quand il annonce 70 %, l'équipe gagne à peu près 7 fois sur 10. Il progresse avec les données : sur les seules parties Or, il tombait à 67,8 % après 35 minutes.

## Draft

51,8 % de bonnes prédictions contre 49,4 % pour la référence (Or seul : 55,2 % contre 52,6 %), mais une perte logarithmique moins bonne que la référence. Le modèle n'est donc **pas enregistré**, et son classement des champions n'est pas affiché. Avec 446 parties, il faisait même moins bien que la référence en précision (54,5 % contre 58,0 %). Un modèle de draft demande des dizaines de milliers de parties. Le coach ne s'en sert pas.

Règle ajoutée après cet essai : un modèle qui ne prédit pas mieux que la référence naïve n'est ni enregistré par `lolcoach-entrainer`, ni utilisé par le coach (`useful` dans `modele/winprob.py` et `modele/draft.py`).

## Repères

16 590 performances individuelles ; chacun des trois rangs a ses propres repères. Ce qui distingue le plus les victoires des défaites, à tous les postes : les morts par 10 minutes et le temps passé mort, puis l'écart d'or ou d'XP à 15 minutes face à l'adversaire direct (le farm par minute en jungle). Farm par minute médian, tous rangs : 6,77 en top, 6,50 en jungle, 6,70 en mid, 7,05 en ADC.

## Le diagnostic mesure-t-il quelque chose ?

Test (`analyse/stability.py`, détail avec `benchmarks/stabilite.py`) : les parties de chaque joueur suivi sont coupées en deux moitiés, une partie sur deux. Si une statistique mesure un vrai trait du joueur, les deux moitiés classent les joueurs dans le même ordre (corrélation de Spearman).

| Statistique | Or seul (48 joueurs) | Trois rangs (72 joueurs) |
|---|---|---|
| Balises de contrôle achetées | 0,91 | 0,89 |
| Score de vision par minute | 0,78 | 0,79 |
| Part des dégâts de l'équipe | 0,77 | 0,67 |
| Farm par minute | 0,67 | 0,65 |
| Sbires à 10 minutes | 0,47 | 0,55 |
| Morts par 10 minutes | 0,41 | 0,45 |
| Temps passé mort | 0,40 | 0,45 |
| Écart d'or à 15 min | 0,43 | 0,41 |
| Morts avant 15 minutes | 0,37 | 0,41 |
| Présence aux objectifs | 0,38 | 0,40 |
| Écart d'XP à 15 min | 0,32 | 0,32 |
| Participation aux kills | 0,33 | 0,28 |
| **Morts seul face à plusieurs adversaires** | **0,11** | 0,28 |
| *Seuil du hasard* | *0,24* | *0,20* |

Le diagnostic mesure des traits réels : toutes les statistiques dépassent le seuil du hasard, sauf une sur les seules parties Or. Celle-là, « morts seul face à plusieurs adversaires », est la plus fragile : sous le seuil avec 48 joueurs, juste au-dessus avec 72.

D'où le choix : **la stabilité est mesurée à chaque entraînement** et enregistrée avec les repères. Une statistique sous le seuil ne devient jamais une priorité du diagnostic ; elle reste affichée dans le rapport de chaque partie, où elle décrit un fait. Avec moins de 20 joueurs suivis, rien n'est jugé ni exclu. `lolcoach-entrainer` affiche le résultat. Une première version excluait cette statistique une fois pour toutes ; les données suivantes ont montré qu'une décision écrite en dur aurait été fausse.

Sur les 128 joueurs suivis ayant assez de parties à leur poste, 25 n'ont aucune priorité, 51 en ont une, 27 deux, 25 trois. Sur des joueurs simulés tous moyens, 85 % n'en avaient aucune : de vrais joueurs du même rang ont, eux, de vraies forces et faiblesses, ce que confirme le test ci-dessus.

## Statistiques du jungler et zones de la carte

Ajoutées sur une branche parallèle, puis fusionnées et essayées sur les mêmes vraies parties.

- **Farm du jungler** (monstres à 3:30, à 10 min, écart à 15 min) : la donnée nécessaire n'existait pas dans les parties collectées avant. `lolcoach-collecte reimporter` a reconstruit les 1 659 parties depuis l'archive brute en 37 secondes, sans contacter Riot, et l'a remplie partout.
- **Zones de la carte**, sur de vraies positions (photos réelles, sans interpolation, 800 parties) :

| Moment | Classés au bon endroit | Le reste |
|---|---|---|
| Top, 3-5 min | 83,0 % dans sa lane | base 8 %, rivière 7 % |
| Mid, 3-5 min | 85,5 % | base 8 %, rivière 3 % |
| ADC, 3-5 min | 81,0 % | rivière 9 %, base 8 % |
| Support, 3-5 min | 73,1 % | rivière 13 %, base 8 % |
| Jungler, 1:00 | 87,9 % dans sa jungle | jungle adverse 6 % (invasions) |

Le « reste » correspond à ce qui se passe vraiment : retours à la base, balises en rivière. À 2:00, 18,6 % des junglers sont classés en lane du milieu : vérification faite, ces positions sont entre les deux tours de mid de leur propre équipe, là où un jungler traverse la carte pendant son premier tour de camps. Le classement est juste.

- **Stabilité** : seuls 12 joueurs suivis sont junglers, trop peu pour juger les statistiques propres au jungler (il en faut 20). Elles ne sont donc pas encore filtrées ; la mesure se fera d'elle-même à l'entraînement quand il y aura assez de junglers suivis.
- **Point d'attention** : en jungle, la statistique qui pèse le plus sur la victoire devient « monstres épiques pris par ton équipe ». C'est en partie un résultat d'équipe ; la comparaison victoires contre victoires et défaites contre défaites en limite l'effet, mais elle mérite d'être relue quand il y aura plus de junglers.
- **Références par champion** : elles demandent des parties Master et plus, qui n'ont pas été collectées ici.

## Défauts trouvés grâce à ces données

| Vu sur de vraies parties | Correction |
|---|---|
| Une collecte lancée juste après une autre commande recevait un 429 : chaque processus ignorait les appels des autres | le limiteur se cale sur le décompte renvoyé par Riot (`X-App-Rate-Limit-Count`) |
| Le modèle de draft, moins bon que la référence, était enregistré et ses « champions les plus forts » affichés | règle « modèle utile » |
| Un jungler recevait « reviens sur une vague de sbires », « ne quitte pas ta lane », « pousse ta vague » | conseils propres au jungler et au support |
| Une partie jouée top recevait l'axe de travail calculé en jungle | axe de travail limité au poste diagnostiqué |
| « Combat d'équipe » avec aucun allié à portée : 3 morts simultanées aux deux bouts de la carte | combat d'équipe = 3 morts à moins de 15 s **et** de 3 000 unités (38 % des morts au lieu de 50 %) |
| « Duel perdu » avec 2 alliés à portée | duel = un adversaire **et** aucun allié à côté |
| « Morts seul » à 0 à côté d'un duel perdu sans allié | libellés précisés : « pris seul à plusieurs » |
| Priorité possible sur une statistique instable | stabilité mesurée à chaque entraînement ; une statistique instable n'est jamais une priorité |
| La file de joueurs mélangeait les rangs | option `lolcoach-collecte parties --rang` |

## Ce qui a été vérifié, et ce qui ne l'a pas encore été

| | État |
|---|---|
| Collecte, analyse, modèles, coach, API | vérifiés par les tests, sur SQLite et MariaDB, avec des **parties simulées** |
| Tolérance au format réel de Riot (champs et événements en plus, cas limites documentés) | vérifiée par `tests/test_format_reel.py`, sur des réponses **reconstruites d'après la documentation** |
| Connexion au vrai serveur de Riot et lecture de ses refus | vérifiée (clé invalide → message clair, rien n'est enregistré) |
| Lecture de vraies parties avec une vraie clé | vérifiée : 1 659 parties classées EUW (Argent, Or, Platine) collectées et analysées sans erreur de format (plus haut) |
| Mot du coach avec un vrai modèle local (Ollama, `gemma3:4b` et `llama3.2`) | vérifié de bout en bout, LoL Companion compris ; mesures dans le [README](../README.md) |
| Mot du coach avec l'API Claude | requêtes et erreurs vérifiées à travers le vrai SDK, face à un serveur simulé ; **jamais appelée avec une vraie clé** |
| Client LoL, Replay API, Gemini, `agy`, `claude -p` | vérifiés face à des réponses simulées, d'après la documentation de Riot (Replay API, League Director) et de la communauté (client), et le code des SDK ; **jamais lancés contre un vrai client LoL ni une vraie clé Gemini** : `lolcoach-auto verifier` est le premier test à faire |
| Relais cloud → PC pour les fiches (`lolcoach-relais`) | aller-retour vérifié par le vrai GitHub avec une IA simulée ; `agy` lui-même jamais lancé ([connaissances/README.md](../connaissances/README.md)) |
| Zones de la carte (pathing) | approximation géométrique de la Faille, vérifiée sur de vraies positions : à 3-5 min, 81 à 85 % des laners sont classés dans leur lane, le reste étant en base ou en rivière ; à 1:00, 88 % des junglers dans leur jungle (plus haut) |
| Qualité des modèles sur de vraies parties | mesurée sur 1 659 parties : probabilité de victoire utile et bien calibrée (73,4 % contre 48,9 %), draft pas encore utile (non enregistré), statistiques du diagnostic stables chez un même joueur, mesure refaite à chaque entraînement (plus haut). Un seul serveur (EUW) à ce jour |

## Limites de cette évaluation

- Trois rangs (Argent, Or, Platine), un seul serveur (EUW). Les autres rangs se replient sur « tous rangs confondus » tant qu'ils n'ont pas été collectés (`lolcoach-collecte classement <RANG> <DIVISION>`, puis `parties --rang <RANG>`).
- 332 parties de test : les pourcentages ont une marge d'environ ±2,5 points.
- Les parties couvrent un an de patchs. Avec plus de données, entraîner sur le patch en cours (`lolcoach-entrainer --patch`) sera plus juste.
- La justesse des conseils eux-mêmes (est-ce le bon conseil pour ce joueur ?) n'a pas été évaluée par un coach humain.

## Refaire cette évaluation

```bash
lolcoach-collecte verifier "Pseudo#EUW"
lolcoach-collecte classement GOLD II
lolcoach-collecte parties --rang GOLD --joueurs 60 --par-joueur 15
lolcoach-entrainer                     # mesures des modèles et stabilité des statistiques
python benchmarks/stabilite.py         # détail de la stabilité, statistique par statistique
```
