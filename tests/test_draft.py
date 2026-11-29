import json

import numpy as np
import pytest
from conftest import make_match

from lolcoach import db
from lolcoach.collecte.parse import parse_match
from lolcoach.modele.draft import DraftModel, load_drafts, train_draft_model
from lolcoach.modele.logistic import ArtifactError


def synthetic_matches(n: int, seed: int = 0):
    """Parties simulées où certains champions sont réellement plus forts que d'autres."""
    rng = np.random.default_rng(seed)
    strength = np.linspace(-1.5, 1.5, 30)  # champion 1 = le plus faible, 30 = le plus fort
    for i in range(n):
        champs = rng.choice(30, size=10, replace=False) + 1
        blue, red = champs[:5].tolist(), champs[5:].tolist()
        delta = strength[np.array(blue) - 1].sum() - strength[np.array(red) - 1].sum()
        blue_win = rng.random() < 1 / (1 + np.exp(-delta))
        yield make_match(f"EUW1_{i}", blue, red, bool(blue_win), creation=1_700_000_000_000 + i)


def fill_db(engine, n):
    with engine.begin() as conn:
        for dto in synthetic_matches(n):
            db.save_match(conn, *parse_match(dto))


def test_drafts_come_from_ranked_solo_only(engine):
    """Une normale (file 400) collectée pour les rapports du joueur n'entre pas dans le
    modèle de draft, comme pour les autres modèles."""
    normal = make_match("EUW1_900", [1, 2, 3, 4, 5], [6, 7, 8, 9, 10], True)
    normal["info"]["queueId"] = 400
    ranked = make_match("EUW1_901", [1, 2, 3, 4, 5], [6, 7, 8, 9, 10], False)
    with engine.begin() as conn:
        for dto in (normal, ranked):
            db.save_match(conn, *parse_match(dto))
    drafts, _ = load_drafts(engine)
    assert [d.match_id for d in drafts] == ["EUW1_901"]


def test_model_learns_champion_strength(engine, tmp_path):
    fill_db(engine, 600)
    drafts, names = load_drafts(engine)
    assert len(drafts) == 600
    assert drafts[0].match_id == "EUW1_0"  # ordre chronologique

    model = train_draft_model(drafts, names)
    m = model.metrics
    assert m["parties_test"] == 120
    assert m["precision"] > m["precision_reference"] + 0.1
    assert m["log_loss"] < m["log_loss_reference"]

    strength = model.champion_strength()
    assert strength[0][0] in {"Champ28", "Champ29", "Champ30"}
    assert strength[-1][0] in {"Champ1", "Champ2", "Champ3"}

    strong, weak = [26, 27, 28, 29, 30], [1, 2, 3, 4, 5]
    assert model.predict_blue_win(strong, weak) > 0.8
    assert model.predict_blue_win(weak, strong) < 0.2
    # Un champion sorti après l'entraînement est simplement ignoré.
    assert model.predict_blue_win([999, 27, 28, 29, 30], weak) > 0.5

    path = tmp_path / "draft.json"
    model.save(path)
    assert json.loads(path.read_text(encoding="utf-8"))["kind"] == "draft"  # du JSON lisible
    restored = DraftModel.load(path)
    assert restored.predict_blue_win(strong, weak) == pytest.approx(
        model.predict_blue_win(strong, weak)
    )
    assert restored.champion_strength()[0][0] == strength[0][0]


def test_refuses_too_few_matches(engine):
    fill_db(engine, 10)
    drafts, names = load_drafts(engine)
    with pytest.raises(ValueError, match="au moins"):
        train_draft_model(drafts, names)


def test_corrupted_model_file_is_rejected(tmp_path):
    path = tmp_path / "draft.json"
    path.write_text(json.dumps({"format": 1, "kind": "draft", "model": {}}), encoding="utf-8")
    with pytest.raises(ArtifactError):
        DraftModel.load(path)


def test_a_draft_model_worse_than_the_reference_is_not_shown(engine, capsys):
    """Vu sur 446 vraies parties : 54,5 % de bonnes prédictions contre 58,0 % pour la
    référence naïve. Ses « champions les plus forts » ne veulent alors rien dire."""
    from lolcoach.modele import cli as training

    fill_db(engine, 600)
    model = train_draft_model(*load_drafts(engine))
    assert model.useful
    training.print_draft(model)
    assert "Champions les plus forts" in capsys.readouterr().out

    model.metrics["log_loss"] = model.metrics["log_loss_reference"] + 0.01
    assert not model.useful
    training.print_draft(model)
    assert "Champions les plus forts" not in capsys.readouterr().out
