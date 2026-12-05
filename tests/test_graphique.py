"""Graphique de probabilité de victoire (démo) : le PNG est produit, les erreurs sont claires."""

from __future__ import annotations

import pytest

pytest.importorskip("matplotlib")

from lolcoach.analyse.data import load_match  # noqa: E402
from lolcoach.analyse.deaths import ISOLATED, SKIRMISH, Death  # noqa: E402
from lolcoach.coach.service import Coach  # noqa: E402
from lolcoach.demo import main  # noqa: E402
from lolcoach.graphique import (  # noqa: E402
    GraphiqueError,
    annotation_label,
    render_winprob,
    win_curve_and_deaths,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def tracked_match(demo):
    coach = Coach(demo.engine, demo.models_dir)
    match_id = coach.matches(demo.puuid, 1)[0]["match_id"]
    match = load_match(demo.engine, match_id)
    assert match is not None
    return match


def test_curve_has_one_probability_per_frame_and_costed_deaths(demo, tracked_match):
    minutes, own, deaths = win_curve_and_deaths(tracked_match, demo.puuid, demo.winprob)
    assert len(minutes) == len(own) == len(tracked_match.frame_ts)
    assert ((own >= 0) & (own <= 1)).all()
    assert deaths and all(d.cost is not None for d in deaths)


def test_render_writes_a_png(demo, tracked_match, tmp_path):
    target = tmp_path / "sous" / "dossier" / "winprob.png"
    assert render_winprob(tracked_match, demo.puuid, demo.winprob, target) == target
    assert target.read_bytes().startswith(PNG_SIGNATURE)


def test_render_refuses_a_player_who_did_not_play(demo, tracked_match, tmp_path):
    with pytest.raises(GraphiqueError, match="pas participé"):
        render_winprob(tracked_match, "inconnu", demo.winprob, tmp_path / "x.png")
    assert not (tmp_path / "x.png").exists()


def test_demo_option_writes_the_chart(tmp_path, capsys):
    png = tmp_path / "winprob.png"
    main(["--parties", "300", "--dossier", str(tmp_path / "demo"), "--graphique", str(png)])
    assert png.read_bytes().startswith(PNG_SIGNATURE)
    assert "Graphique enregistré" in capsys.readouterr().out


def _death(category: str) -> Death:
    return Death(ts=140_000, x=None, y=None, category=category, enemies=2, allies_nearby=0,
                 early=True, objective_lost=None)


def test_isolated_death_label_does_not_contradict_itself():
    # « pris seul à plusieurs » se lit comme une contradiction une fois collé à la minute.
    assert annotation_label(_death(ISOLATED)) == "2:20 seul face à plusieurs adversaires"
    assert annotation_label(_death(SKIRMISH)) == "2:20 escarmouche"
