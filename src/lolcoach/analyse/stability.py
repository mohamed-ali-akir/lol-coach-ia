"""Stabilité des statistiques chez un même joueur : le diagnostic mesure-t-il un trait réel ?

Pour chaque joueur suivi qui a assez de parties à son poste principal, ses parties sont
coupées en deux moitiés (une sur deux, donc sur la même période) et son rang moyen dans
chaque statistique est calculé sur chaque moitié. Si les deux moitiés classent les joueurs
dans le même ordre (corrélation de Spearman), la statistique décrit le joueur ; sinon, c'est
du hasard et elle ne doit pas devenir une priorité.

Mesurée à chaque entraînement et enregistrée avec les repères : la décision suit les
données du moment au lieu d'être écrite une fois pour toutes. Sur 966 vraies parties Or,
« morts seul face à plusieurs adversaires » ne se distinguait pas du hasard (0,11) ; sur
1 659 parties de trois rangs, elle le dépassait de peu (0,28). Voir docs/QUALITE.md.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence

import numpy as np
from sqlalchemy import Engine, select

from lolcoach import db
from lolcoach.analyse.benchmarks import Benchmarks, Stability
from lolcoach.analyse.data import CHUNK, iter_matches
from lolcoach.analyse.metrics import GameMetrics, compute_game, metrics_for
from lolcoach.riot import RANKED_SOLO_QUEUE_ID

MIN_GAMES_PER_PLAYER = 10  # parties au poste principal pour qu'un joueur compte
MIN_RANKS_PER_HALF = 4
GAMES_READ_PER_PLAYER = 30
MAX_PLAYERS = 500  # borne le temps de calcul sur une très grosse base


def _ranks(values: Sequence[float]) -> np.ndarray:
    """Rangs, les ex æquo recevant leur rang moyen ([5, 7, 7] -> [0, 1.5, 1.5]).

    Un double argsort donnait des rangs tous différents même pour des valeurs égales : une
    statistique constante obtenait alors une corrélation arbitraire au lieu de 0."""
    data = np.asarray(values, dtype=float)
    order = np.argsort(data, kind="mergesort")
    ranks = np.empty(len(data))
    start = 0
    while start < len(data):
        end = start
        while end + 1 < len(data) and data[order[end + 1]] == data[order[start]]:
            end += 1
        ranks[order[start:end + 1]] = (start + end) / 2
        start = end + 1
    return ranks


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    rank_a = _ranks(a)
    rank_b = _ranks(b)
    if rank_a.std() == 0 or rank_b.std() == 0:
        return 0.0
    return float(np.corrcoef(rank_a, rank_b)[0, 1])


def from_games(players: Iterable[tuple[str | None, list[GameMetrics]]], benchmarks: Benchmarks,
               min_games: int = MIN_GAMES_PER_PLAYER) -> dict[str, Stability]:
    """Stabilité de chaque statistique, à partir des parties de chaque joueur suivi :
    (rang du joueur, ses parties). Seul le poste principal de chaque joueur compte."""
    pairs: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for tier, games in players:
        if not games:
            continue
        role = Counter(g.role for g in games).most_common(1)[0][0]
        at_role = sorted((g for g in games if g.role == role), key=lambda g: g.game_creation)
        if len(at_role) < min_games:
            continue
        for metric in metrics_for(role):
            means = []
            for half in (at_role[0::2], at_role[1::2]):
                ranks = []
                for game in half:
                    value = game.values.get(metric.key)
                    if value is None:
                        continue
                    rank = benchmarks.percentile(metric.key, value, tier, role, game.win)
                    if rank is not None:
                        ranks.append(rank)
                if len(ranks) >= MIN_RANKS_PER_HALF:
                    means.append(statistics.mean(ranks))
            if len(means) == 2:
                pairs[metric.key].append((means[0], means[1]))
    return {key: Stability(spearman([a for a, _ in v], [b for _, b in v]), len(v))
            for key, v in pairs.items() if len(v) >= 3}


def measure(engine: Engine, benchmarks: Benchmarks, max_players: int = MAX_PLAYERS
            ) -> dict[str, Stability]:
    """Stabilité mesurée sur les joueurs suivis de la base (ceux qui ont un rang)."""
    with engine.connect() as conn:
        tracked = conn.execute(
            select(db.players.c.puuid, db.players.c.tier)
            .where(db.players.c.tier.is_not(None))
            .order_by(db.players.c.puuid)
            .limit(max_players)
        ).all()
    games = tracked_games(engine, [row.puuid for row in tracked], GAMES_READ_PER_PLAYER)
    return from_games(((row.tier, games[row.puuid]) for row in tracked), benchmarks)


def tracked_games(engine: Engine, puuids: Sequence[str], limit: int
                  ) -> dict[str, list[GameMetrics]]:
    """Comme `player_games` pour chaque joueur (ses `limit` dernières parties classées solo,
    de la plus récente à la plus ancienne), mais en une requête pour la liste des parties,
    puis chaque partie chargée une seule fois par lots : avec 500 joueurs, l'ancienne boucle faisait
    environ 2 500 requêtes et rechargeait une partie autant de fois qu'elle avait de joueurs
    suivis."""
    wanted: dict[str, list[str]] = {puuid: [] for puuid in puuids}
    part, match = db.participants, db.matches
    asked = list(wanted)
    with engine.connect() as conn:
        # Seulement les joueurs demandés, par lots : sans ce filtre, toutes les parties de tous
        # les joueurs classés de la base étaient lues, même au-delà des `MAX_PLAYERS`.
        for start in range(0, len(asked), CHUNK):
            rows = conn.execute(
                select(part.c.puuid, match.c.match_id)
                .join(match, match.c.match_id == part.c.match_id)
                .join(db.players, db.players.c.puuid == part.c.puuid)
                # Classées solo seulement, comme les repères qu'elle juge : les normales du
                # joueur, collectées pour ses rapports, n'y entrent pas (`all_match_ids`).
                .where(db.players.c.tier.is_not(None), part.c.participant_id.is_not(None),
                       match.c.queue_id == RANKED_SOLO_QUEUE_ID,
                       part.c.puuid.in_(asked[start:start + CHUNK]))
                .order_by(part.c.puuid, match.c.game_creation.desc(), match.c.match_id))
            for puuid, match_id in rows:
                ids = wanted[puuid]
                if len(ids) < limit:
                    ids.append(match_id)
    players_of: dict[str, list[str]] = defaultdict(list)
    for puuid, ids in wanted.items():
        for match_id in ids:
            players_of[match_id].append(puuid)
    computed: dict[tuple[str, str], GameMetrics] = {}
    for loaded in iter_matches(engine, sorted(players_of)):
        for puuid in players_of[loaded.match_id]:
            pid = loaded.pid_of(puuid)
            if pid is not None:
                computed[(puuid, loaded.match_id)] = compute_game(loaded, pid)
    return {puuid: [computed[(puuid, m)] for m in ids if (puuid, m) in computed]
            for puuid, ids in wanted.items()}
