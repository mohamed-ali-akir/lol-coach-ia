"""Graphique de la probabilité de victoire d'une partie, avec les morts du joueur annotées.

matplotlib est une dépendance facultative (`pip install -e ".[demo]"`) : elle n'est importée
qu'au moment de dessiner, pour que le reste du projet n'en dépende pas.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from lolcoach.analyse.data import MatchData
from lolcoach.analyse.deaths import ISOLATED, Death, classify_deaths, death_costs
from lolcoach.modele.winprob import WinProbModel

MINUTE_MS = 60_000
LABELLED_DEATHS = 6  # on n'annote que les morts les plus coûteuses : le reste serait illisible
MIN_LABEL_COST = 0.01  # sous 1 point de probabilité, la mort est marquée mais pas annotée


# Libellés propres au graphique : « 2:20 pris seul à plusieurs » se lit comme une contradiction.
CHART_LABELS = {ISOLATED: "seul face à plusieurs adversaires"}


class GraphiqueError(Exception):
    """Le graphique ne peut pas être produit (matplotlib absent, partie sans timeline…)."""


def win_curve_and_deaths(match: MatchData, puuid: str, winprob: WinProbModel
                         ) -> tuple[np.ndarray, np.ndarray, list[Death]]:
    """Temps (minutes), probabilité de victoire de l'équipe du joueur, et ses morts chiffrées."""
    pid = match.pid_of(puuid)
    if pid is None:
        raise GraphiqueError("Ce joueur n'a pas participé à cette partie.")
    if not match.has_timeline:
        raise GraphiqueError("Cette partie n'a pas de timeline : pas de courbe possible.")
    curve = winprob.curve(match)
    own = curve if match.team(pid) == 100 else 1.0 - curve
    deaths = death_costs(match, pid, classify_deaths(match, pid), curve)
    return np.asarray(match.frame_ts, dtype=float) / MINUTE_MS, own, deaths


def annotation_label(death: Death) -> str:
    """Minute et type de mort, comme écrits dans l'annotation du graphique."""
    return f"{death.clock} {CHART_LABELS.get(death.category, death.label)}"


def render_winprob(match: MatchData, puuid: str, winprob: WinProbModel, path: Path,
                   title: str | None = None) -> Path:
    """Dessine la courbe et l'enregistre en PNG à `path`. Renvoie `path`."""
    try:
        from matplotlib.figure import Figure
    except ImportError as exc:
        raise GraphiqueError('matplotlib est absent : pip install -e ".[demo]"') from exc

    minutes, own, deaths = win_curve_and_deaths(match, puuid, winprob)
    line, danger, muted = "#1f5fa8", "#c0392b", "#5f6b7a"

    fig = Figure(figsize=(10, 5), dpi=130)
    ax = fig.subplots()
    ax.axhline(50, color=muted, linewidth=1, linestyle="--")
    ax.plot(minutes, own * 100, color=line, linewidth=2.4)
    ax.fill_between(minutes, own * 100, 50, color=line, alpha=0.10)

    ranked = sorted((d for d in deaths if (d.cost or 0.0) >= MIN_LABEL_COST),
                    key=lambda d: -(d.cost or 0.0))[:LABELLED_DEATHS]
    labelled = {id(d) for d in ranked}
    for rank, death in enumerate(sorted(deaths, key=lambda d: d.ts)):
        at = death.ts / MINUTE_MS
        y = float(np.interp(death.ts, match.frame_ts, own)) * 100
        ax.plot(at, y, marker="X", markersize=9, color=danger, markeredgecolor="white",
                linestyle="none", zorder=3)
        if id(death) in labelled:
            above = rank % 2 == 0
            # Près d'un bord, l'étiquette part vers l'intérieur pour ne pas déborder.
            edge = float(minutes[-1])
            align, shift = ("left", -8) if at < edge * 0.2 else (
                ("right", 8) if at > edge * 0.8 else ("center", 0))
            ax.annotate(f"{annotation_label(death)} · −{(death.cost or 0.0) * 100:.0f} pts",
                        (at, y), xytext=(shift, 26 if above else -34),
                        textcoords="offset points", ha=align, fontsize=8.5, color="#222222",
                        arrowprops={"arrowstyle": "-", "color": muted, "linewidth": 0.8},
                        bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": danger,
                              "linewidth": 0.8})

    ax.set_ylim(0, 100)
    ax.set_xlim(0, float(minutes[-1]))
    ax.set_xlabel("Minute de la partie")
    ax.set_ylabel("Chances de victoire de l'équipe (%)")
    ax.set_title(title or "Probabilité de victoire et morts du joueur", loc="left",
                 fontsize=12, fontweight="bold")
    ax.grid(axis="y", color="#e3e6ea", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.plot([], [], marker="X", color=danger, linestyle="none", label="Mort du joueur")
    ax.legend(loc="lower left", frameon=False, fontsize=9)
    fig.text(0.99, 0.01, "Données simulées (démo)", ha="right", va="bottom", fontsize=8,
             color=muted)
    fig.tight_layout(rect=(0, 0.03, 1, 1))

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, format="png")
    return path
