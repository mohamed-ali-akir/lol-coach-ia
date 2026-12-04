import json

import httpx
import pytest
from conftest import simulated

from lolcoach import db
from lolcoach.analyse import references as refs
from lolcoach.analyse.data import all_match_ids, iter_matches
from lolcoach.collecte import pipeline
from lolcoach.modele.logistic import ArtifactError
from lolcoach.riot import RateLimiter, RiotClient, RiotError


def _client(handler):
    return RiotClient("RGAPI-test", "euw1", "europe",
                      http=httpx.Client(transport=httpx.MockTransport(handler)),
                      limiter=RateLimiter([(1000, 1.0)]), sleep=lambda s: None)


@pytest.fixture
def filled(engine):
    for i in range(1, 31):
        match, timeline = simulated(f"SIM1_{i}", seed=i)
        pipeline.store_match(engine, match, timeline, "CHALLENGER" if i <= 25 else "GOLD")
    return engine


def _matches(engine):
    with engine.connect() as conn:
        return list(iter_matches(engine, all_match_ids(conn)))


def test_references_use_only_high_tiers(filled, tmp_path, monkeypatch):
    monkeypatch.setattr(refs, "MIN_GAMES", 4)
    references = refs.build_references(_matches(filled))
    assert references.n_games == 25  # les 5 parties GOLD sont ignorées
    assert references.tiers == refs.HIGH_TIERS
    champion, role, n = references.available("JUNGLE")[0]
    ref = references.get(champion, role)
    assert ref is not None and ref["n"] == n >= 4
    q25, median, q75 = ref["series"]["gold"][9]
    assert q25 <= median <= q75
    assert ref["series"]["jungle_cs"][9] is not None
    assert ref["zones"]["3"]  # pathing type du jungler à 3 min
    assert "jungle_cs_10" in ref["metrics"]

    path = tmp_path / "references.json"
    references.save(path)
    loaded = refs.ChampionReferences.load(path)
    assert loaded.get(champion, role) == ref
    path.write_text(path.read_text().replace('"minutes": 20', '"minutes": 12'))
    with pytest.raises(ArtifactError):
        refs.ChampionReferences.load(path)


def _small_references():
    rows = [[100.0 * m, 110.0 * m, 120.0 * m] for m in range(1, refs.MINUTES + 1)]
    ref = {"n": 30, "winrate": 0.5, "series": {"gold": rows},
           "zones": {"3": {"jungle_alliee": 0.75, "riviere": 0.25}}, "metrics": {"kda": 3.0}}
    return refs.ChampionReferences(refs.HIGH_TIERS, {"LeeSin|JUNGLE": ref}, 30)


@pytest.mark.parametrize("damage", [
    lambda r: r["series"]["gold"].__setitem__(4, [1.0, 2.0]),  # ligne trop courte
    lambda r: r["series"]["gold"].__setitem__(4, [3.0, 2.0, 1.0]),  # quartiles à l'envers
    lambda r: r["series"]["gold"].__setitem__(4, [1.0, float("nan"), 3.0]),
    lambda r: r["metrics"].__setitem__("kda", float("inf")),
    lambda r: r.__setitem__("winrate", 1.5),
    lambda r: r.__setitem__("n", 0),
    lambda r: r["zones"]["3"].__setitem__("<script>", 0.1),  # zone inconnue
    lambda r: r["zones"]["3"].__setitem__("riviere", 2.0),
    lambda r: r["zones"].__setitem__("99", {"riviere": 1.0}),
])
def test_damaged_references_are_refused(tmp_path, damage):
    path = tmp_path / "references.json"
    _small_references().save(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    refs.ChampionReferences.load(path)  # intact, le fichier se relit
    damage(data["champions"]["LeeSin|JUNGLE"])
    path.write_text(json.dumps(data), encoding="utf-8")  # NaN et Infinity passent en JSON
    with pytest.raises(ArtifactError, match="illisibles"):
        refs.ChampionReferences.load(path)


def test_not_enough_high_tier_games(filled):
    gold_only = [m for m in _matches(filled) if m.tier == "GOLD"]
    with pytest.raises(ValueError, match="MASTER"):
        refs.build_references(gold_only)


def test_compare_a_game_to_its_champion(filled, monkeypatch):
    monkeypatch.setattr(refs, "MIN_GAMES", 2)
    references = refs.build_references(_matches(filled), tiers=())
    found = []
    for match in _matches(filled):
        for pid, row in match.players.items():
            if row["position"] == "JUNGLE" and references.get(row["champion_name"], "JUNGLE"):
                found.append((match, pid))
    assert found, "aucun jungler avec une référence dans la simulation"
    match, jungler = found[0]
    comparison = refs.compare(references, match, jungler)
    assert comparison is not None
    assert {g.series for g in comparison.gaps} >= {"gold", "jungle_cs"}
    assert comparison.zones
    report = comparison.as_dict()
    assert report["minutes"][0]["minute"] == 3
    assert all(z["zone_joueur"] for z in report["zones"])
    assert refs.compare(references, match, jungler).champion == comparison.champion
    # Un laner AVEC une référence : sans elle, compare rend None et le test ne prouve rien.
    lane_cmp = next(c for m in _matches(filled) for p, row in m.players.items()
                    if row["position"] != "JUNGLE"
                    and (c := refs.compare(references, m, p)) is not None)
    assert lane_cmp.gaps
    assert all(g.series != "jungle_cs" for g in lane_cmp.gaps)


class ApexRiot:
    def apex_league(self, tier):
        return [{"puuid": "low", "leaguePoints": 10}, {"puuid": "top", "leaguePoints": 1500},
                {"summonerId": "sans-puuid", "leaguePoints": 900}]


def test_seed_apex_tier_keeps_best_players_first(engine):
    added = pipeline.seed_from_ladder(ApexRiot(), engine, "challenger", limit=2)
    assert added == 2
    with engine.connect() as conn:
        rows = conn.execute(db.players.select()).mappings().all()
    assert {r["puuid"]: r["tier"] for r in rows} == {"top": "CHALLENGER", "low": "CHALLENGER"}
    with pytest.raises(ValueError):
        pipeline.seed_from_ladder(ApexRiot(), engine, "gold", None)


def test_seed_apex_limit_keeps_the_best_not_the_first(engine):
    """Riot ne trie pas la liste : couper avant de trier gardait « low » (10 LP)."""
    assert pipeline.seed_from_ladder(ApexRiot(), engine, "master", limit=1) == 1
    with engine.connect() as conn:
        assert [r["puuid"] for r in conn.execute(db.players.select()).mappings()] == ["top"]


def test_riot_apex_endpoint():
    seen = []

    def handler(request):
        seen.append(request.url)
        return httpx.Response(200, json={"tier": "GRANDMASTER", "entries": [{"puuid": "x"}, 3]})

    client = _client(handler)
    assert client.apex_league("grandmaster") == [{"puuid": "x"}]
    assert seen[0].host == "euw1.api.riotgames.com"
    assert seen[0].path == "/lol/league/v4/grandmasterleagues/by-queue/RANKED_SOLO_5x5"
    with pytest.raises(ValueError):
        client.apex_league("DIAMOND")

    client = _client(lambda r: httpx.Response(200, json={}))
    with pytest.raises(RiotError):
        client.apex_league("MASTER")
