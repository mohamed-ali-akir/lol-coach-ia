"""Point d'entrée unique du coach, partagé par la ligne de commande et l'API web.

Regroupe la base, les modèles entraînés et le modèle de langage facultatif, pour que les
deux interfaces donnent exactement les mêmes réponses.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, TypeVar

from sqlalchemy import Engine, func, select

from lolcoach import db
from lolcoach.analyse.benchmarks import Benchmarks
from lolcoach.analyse.data import iter_matches, player_fingerprint, recent_match_ids
from lolcoach.analyse.deaths import clock
from lolcoach.analyse.diagnostic import Diagnostic, DiagnosticError, build_diagnostic
from lolcoach.analyse.metrics import METRICS_BY_KEY
from lolcoach.analyse.references import ChampionReferences
from lolcoach.analyse.report import MatchReport, ReportError, build_report
from lolcoach.coach import goals as goals_module
from lolcoach.coach.goals import GoalError, GoalProgress, Proposal
from lolcoach.coach.llm import Provider, rewrite
from lolcoach.coach.redaction import render_diagnostic, render_report
from lolcoach.modele.cli import BENCHMARKS_FILE, REFERENCES_FILE, WINPROB_FILE
from lolcoach.modele.logistic import ArtifactError
from lolcoach.modele.winprob import WinProbModel
from lolcoach.suivi import store as tracking
from lolcoach.suivi.progression import Progression, progression, render_progression

T = TypeVar("T")
# Faut-il ajouter le mot du coach ? Oui, non, ou une fonction qui décide au dernier moment.
LlmChoice = bool | Callable[[], bool]

DIAGNOSTIC_CACHE_SIZE = 128


class _Cached(Generic[T]):
    """Modèle chargé une fois, et rechargé seulement si son fichier a changé
    (après un nouvel entraînement, sans redémarrer le serveur)."""

    def __init__(self, path: Path, loader: Callable[[Path], T]) -> None:
        self._path = path
        self._loader = loader
        self._lock = threading.Lock()
        self._stamp: tuple[int, int] | None = None
        self._value: T | None = None

    def get(self) -> T:
        try:
            stat = self._path.stat()
        except OSError as exc:
            raise ArtifactError(
                f"{self._path} est introuvable : lance d'abord lolcoach-entrainer"
            ) from exc
        stamp = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if self._value is None or stamp != self._stamp:
                self._value = self._loader(self._path)
                self._stamp = stamp
            return self._value

    def available(self) -> bool:
        return self._path.is_file()


@dataclass
class TextResult:
    text: str  # texte factuel, suivi du mot du coach s'il y en a un
    rewritten: bool  # True si un mot du coach (modèle de langage) a été ajouté
    note: str | None = None  # pourquoi il n'y a pas de mot du coach, le cas échéant
    coach_note: str | None = None  # le mot du coach seul


@dataclass
class ReportResult(TextResult):
    # Obligatoire et nommé : placé après des champs par défaut, il était « | None = None »,
    # et l'API s'en assurait par un assert, que `python -O` retire.
    report: MatchReport = field(kw_only=True)


@dataclass
class DiagnosticResult(TextResult):
    diagnostic: Diagnostic = field(kw_only=True)


class Coach:
    def __init__(self, engine: Engine, models_dir: Path | str,
                 provider: Provider | None = None) -> None:
        self.engine = engine
        self.provider = provider
        folder = Path(models_dir)
        self._benchmarks = _Cached(folder / BENCHMARKS_FILE, Benchmarks.load)
        self._winprob = _Cached(folder / WINPROB_FILE, WinProbModel.load)
        self._references = _Cached(folder / REFERENCES_FILE, ChampionReferences.load)
        self._diagnostics: OrderedDict[tuple[Any, ...], Diagnostic] = OrderedDict()
        self._diagnostics_lock = threading.Lock()

    # --- modèles ---

    def benchmarks(self) -> Benchmarks:
        return self._benchmarks.get()

    def winprob(self) -> WinProbModel | None:
        """Facultatif : sans lui, les rapports n'ont pas de moments clés chiffrés. Un modèle
        qui ne prédit pas mieux que la référence naïve est ignoré : ses coûts seraient du bruit."""
        if not self._winprob.available():
            return None
        model = self._winprob.get()
        return model if model.useful else None

    def references(self) -> ChampionReferences | None:
        """Facultatif : sans elles, pas de comparaison aux meilleurs joueurs du champion."""
        return self._references.get() if self._references.available() else None

    def models_status(self) -> dict[str, bool]:
        # Un victoire.json abîmé levait ArtifactError : le serveur ne démarrait pas (trace
        # Python) et /status répondait 503 au lieu de dire le modèle absent.
        try:
            winprob = self.winprob() is not None
        except ArtifactError:
            winprob = False
        return {"reperes": self._benchmarks.available(), "victoire": winprob,
                "references": self._references.available()}

    def _finish(self, text: str, use_llm: LlmChoice) -> tuple[str, bool, str | None, str | None]:
        """(texte, mot du coach ajouté ?, raison de son absence, mot du coach seul).

        `use_llm` peut être une fonction, appelée juste avant le modèle de langage : l'API y
        décompte son quota, qui n'est ainsi pas pris par un joueur ou une partie introuvable."""
        if not use_llm:
            return text, False, None, None
        if self.provider is None:
            return text, False, "aucun modèle de langage configuré (LOLCOACH_LLM)", None
        if callable(use_llm) and not use_llm():
            return text, False, None, None
        result = rewrite(text, self.provider)
        return result.text, result.used_llm, result.reason, result.coach_note

    # --- joueur ---

    def player(self, puuid: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            player = db.get_player(conn, puuid)
            games = conn.execute(
                select(func.count()).select_from(db.participants)
                .where(db.participants.c.puuid == puuid)
            ).scalar_one()
        if player is None and games == 0:
            return None
        return {
            "puuid": puuid,
            "tier": player["tier"] if player else None,
            "division": player["division"] if player else None,
            "games": int(games),
        }

    def matches(self, puuid: str, limit: int = 20) -> list[dict[str, Any]]:
        """Dernières parties du joueur, de la plus récente à la plus ancienne."""
        query = (
            select(db.matches.c.match_id, db.matches.c.game_creation, db.matches.c.duration_s,
                   db.matches.c.has_timeline, db.participants.c.champion_name,
                   db.participants.c.position, db.participants.c.win, db.participants.c.kills,
                   db.participants.c.deaths, db.participants.c.assists)
            .join(db.participants, db.participants.c.match_id == db.matches.c.match_id)
            .where(db.participants.c.puuid == puuid,
                   db.participants.c.participant_id.is_not(None))
            .order_by(db.matches.c.game_creation.desc(), db.matches.c.match_id)
            .limit(limit)
        )
        with self.engine.connect() as conn:
            return [{
                "match_id": row.match_id,
                "game_creation": row.game_creation,
                "duration": clock(row.duration_s * 1000),
                "has_timeline": bool(row.has_timeline),
                "champion": row.champion_name,
                "role": row.position,
                "win": bool(row.win),
                "kills": row.kills, "deaths": row.deaths, "assists": row.assists,
            } for row in conn.execute(query)]

    # --- analyses ---

    def _diagnose(self, puuid: str, n_games: int = 30, role: str | None = None) -> Diagnostic:
        """Diagnostic du joueur, gardé en mémoire tant que rien n'a changé.

        Le rapport, les objectifs et l'onglet le demandent à chaque affichage alors qu'il ne
        change qu'après une nouvelle partie. La clé contient l'empreinte des parties du
        joueur et la date des repères : nouvelle partie, timeline complétée ou nouvel
        entraînement donnent une autre clé, donc un nouveau calcul.
        """
        benchmarks = self.benchmarks()
        with self.engine.connect() as conn:
            player = db.get_player(conn, puuid)
            fingerprint = player_fingerprint(conn, puuid)
        key = (puuid, n_games, role, fingerprint, player["tier"] if player else None,
               benchmarks.trained_at, benchmarks.n_games)
        with self._diagnostics_lock:
            cached = self._diagnostics.get(key)
            if cached is not None:
                self._diagnostics.move_to_end(key)
                return cached
        diagnostic = build_diagnostic(self.engine, benchmarks, puuid, n_games, role)
        with self._diagnostics_lock:
            self._diagnostics[key] = diagnostic
            while len(self._diagnostics) > DIAGNOSTIC_CACHE_SIZE:
                self._diagnostics.popitem(last=False)
        return diagnostic

    def diagnostic(self, puuid: str, n_games: int = 30, role: str | None = None,
                   use_llm: LlmChoice = False) -> DiagnosticResult:
        diagnostic = self._diagnose(puuid, n_games, role)
        finished = self._finish(render_diagnostic(diagnostic), use_llm)
        return DiagnosticResult(*finished, diagnostic=diagnostic)

    def report(self, puuid: str, match_id: str | None = None, use_llm: LlmChoice = False
               ) -> ReportResult:
        """Rapport d'une partie (la dernière par défaut), complété par la priorité actuelle
        du joueur et l'avancement de ses objectifs."""
        if match_id is None:
            with self.engine.connect() as conn:
                latest = recent_match_ids(conn, puuid, 1)
            if not latest:
                raise ReportError("Aucune partie exploitable pour ce joueur.")
            match_id = latest[0]
        benchmarks = self.benchmarks() if self._benchmarks.available() else None
        report = build_report(self.engine, puuid, match_id, benchmarks, self.winprob(),
                              self.references())
        progress_lines = None
        if report.has_timeline:
            # Le rapport met à jour le suivi des erreurs : la partie est analysée si besoin.
            self.track(puuid, match_ids=[match_id])
            progress = self.progression(puuid)
            if progress.trends:
                progress_lines = render_progression(progress, limit=5)

        focus = None
        if benchmarks is not None:
            try:
                diagnostic = self._diagnose(puuid)
                # Un axe de travail calculé au poste principal ne vaut pas pour une partie
                # jouée à un autre poste (vu sur de vraies parties : un jungler jouant top).
                if diagnostic.priorities and diagnostic.role == report.role:
                    focus = diagnostic.priorities[0]
            except DiagnosticError:
                focus = None  # pas assez de parties : le rapport reste valable sans
        goal_lines = goals_module.render_goals(self.goals(puuid))
        text = render_report(report, focus, goal_lines, progress_lines)
        finished = self._finish(text, use_llm)
        return ReportResult(*finished, report=report)

    # --- suivi des erreurs ---

    def track(self, puuid: str, n_games: int = 20, force: bool = False,
              match_ids: list[str] | None = None) -> int:
        """Repère les erreurs du catalogue dans les dernières parties (ou celles données).
        Renvoie le nombre de parties (ré)analysées."""
        references, winprob = self.references(), self.winprob()
        if match_ids is None:
            return tracking.analyse_recent(self.engine, puuid, n_games, references, winprob,
                                           force)
        done = 0
        for match in iter_matches(self.engine, match_ids):
            with self.engine.begin() as conn:
                done += tracking.analyse_match(conn, match, puuid, references, winprob, force)
        return done

    def progression(self, puuid: str) -> Progression:
        return progression(self.engine, puuid)

    # --- objectifs ---

    def goals(self, puuid: str, include_closed: bool = False) -> list[GoalProgress]:
        return goals_module.evaluate_goals(self.engine, puuid, include_closed)

    def goal_proposals(self, puuid: str) -> list[Proposal]:
        diagnostic = self._diagnose(puuid)
        # Seulement les objectifs encore en cours : celui que l'évaluation vient de clore est
        # aussi rendu (pour afficher « atteint » une fois), et cachait sa statistique.
        active = {goal.metric for goal in self.goals(puuid)
                  if goal.status == goals_module.ACTIVE}
        return [p for p in goals_module.propose_goals(diagnostic) if p.metric not in active]

    def create_goal(self, puuid: str, metric: str, target: float | None = None,
                    window_games: int = goals_module.DEFAULT_WINDOW) -> int:
        """Crée un objectif. Le point de départ est la moyenne actuelle du joueur ;
        sans `target`, la cible proposée par le coach est utilisée."""
        diagnostic = self._diagnose(puuid)
        finding = next((f for f in diagnostic.findings if f.metric == metric), None)
        if finding is None:
            raise GoalError("Pas assez de parties pour mesurer cette statistique.")
        if target is None:
            proposal = next((p for p in goals_module.propose_goals(diagnostic)
                             if p.metric == metric), None)
            if proposal is None:
                raise GoalError("Pas de cible proposée pour cette statistique : précise-la.")
            target = proposal.target
        decimals = METRICS_BY_KEY[metric].decimals
        return goals_module.create_goal(self.engine, puuid, metric, diagnostic.role,
                                        round(finding.value, decimals), target, window_games)

    def drop_goal(self, puuid: str, goal_id: int) -> bool:
        return goals_module.drop_goal(self.engine, puuid, goal_id)
