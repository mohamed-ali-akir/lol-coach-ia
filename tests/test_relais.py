"""Relais cloud ↔ PC pour les fiches : vrais dépôts git (un dépôt « GitHub » nu, une copie
côté cloud, une copie côté PC), seule l'IA est simulée."""

import json
import subprocess
import sys
import time

import pytest

from lolcoach import relais
from lolcoach.connaissances import load_cards
from lolcoach.ia.fournisseurs import AIError

VIDEO = "dQw4w9WgXcQ"
URL = f"https://www.youtube.com/watch?v={VIDEO}&t=42s"
ANSWER = {"fiches": [
    {"titre": "Préparer un dragon", "role": "JUNGLE", "theme": "objectifs", "champions": [],
     "contenu": "Être sur place 45 secondes avant l'apparition, avec la priorité de la botlane "
                "et une balise de contrôle posée dans le pit."},
    {"titre": "Trop court", "contenu": "non"},  # écartée par la validation des fiches
]}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


@pytest.fixture
def repos(tmp_path, monkeypatch):
    monkeypatch.delenv("LOLCOACH_RELAIS_PREFIXE", raising=False)
    origin = tmp_path / "github.git"
    git(tmp_path, "init", "--bare", "-q", str(origin))
    sides = {}
    for name in ("cloud", "pc"):
        path = tmp_path / name
        git(tmp_path, "init", "-q", str(path))
        git(path, "remote", "add", "origin", str(origin))
        sides[name] = relais.Git(path)
    # Branche de travail de l'utilisateur côté PC : le relais ne doit jamais y toucher.
    (tmp_path / "pc" / "mon_fichier.txt").write_text("à moi\n", encoding="utf-8")
    git(tmp_path / "pc", "add", ".")
    git(tmp_path / "pc", "-c", "user.name=moi", "-c", "user.email=moi@exemple.test",
        "commit", "-qm", "travail")
    return sides["cloud"], sides["pc"], tmp_path


class FakeAsker:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer or ANSWER, error, []

    def __call__(self, url, role):
        self.calls.append((url, role))
        if self.error:
            raise self.error
        return self.answer, "agy"


def test_round_trip_cloud_pc_cloud(repos):
    cloud, pc, tmp = repos
    head_before = git(tmp / "pc", "rev-parse", "HEAD")
    # Nom de la branche lu, pas supposé : il dépend de init.defaultBranch de la machine.
    branches_before = git(tmp / "pc", "branch", "--list")
    branch, request_id = relais.request_cards(cloud, URL, "jungle")
    assert branch == f"relais-fiches-{VIDEO}-jungle"
    assert relais.read_answers(cloud, folder=tmp / "fiches")[0].status == "en_attente"

    state = relais.State(pc.git_dir() / "lolcoach-relais")
    ask = FakeAsker()
    assert relais.process_one(pc, state, ask) == request_id
    # Le PC reconstruit lui-même le lien : seul l'identifiant de la vidéo a voyagé.
    assert ask.calls == [(f"https://www.youtube.com/watch?v={VIDEO}", "JUNGLE")]
    assert relais.process_one(pc, state, ask) is None  # jamais deux fois
    assert len(ask.calls) == 1
    # Ni la branche courante ni les fichiers du PC n'ont bougé.
    assert git(tmp / "pc", "rev-parse", "HEAD") == head_before
    assert git(tmp / "pc", "status", "--porcelain") == ""
    assert git(tmp / "pc", "branch", "--list") == branches_before

    outcomes = relais.read_answers(cloud, folder=tmp / "fiches")
    assert [(o.status, o.cards) for o in outcomes] == [("lue", 1)]
    cards, problems = load_cards(tmp / "fiches")
    assert not problems and len(cards) == 1
    card = cards[0]
    assert card.status == "a_valider" and card.role == "JUNGLE"
    assert card.source == f"youtube:{VIDEO}" and card.title == "Préparer un dragon"
    assert cloud.heads() == {}  # branche supprimée une fois lue


def test_bracketed_title_and_badly_typed_answer(repos, tmp_path):
    """Un titre d'IA « [S16] … [Guide] » était relu comme une liste : write_card levait une
    erreur qui arrêtait la lecture. Une réponse {"fiches": 1} arrêtait le relais côté PC."""
    cloud, pc, tmp = repos
    titled = {"fiches": [{**ANSWER["fiches"][0], "titre": "[S16] Préparer un dragon [Guide]"}]}
    relais.request_cards(cloud, URL, "JUNGLE")
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    relais.process_one(pc, state, FakeAsker(titled))
    [outcome] = relais.read_answers(cloud, folder=tmp / "fiches")
    assert (outcome.status, outcome.cards) == ("lue", 1)
    assert load_cards(tmp / "fiches")[0][0].title == "[S16] Préparer un dragon [Guide]"

    relais.request_cards(cloud, "https://youtu.be/aaaaaaaaaaa", "JUNGLE")
    request_id = relais.process_one(pc, state, FakeAsker({"fiches": 1}))
    assert state.requests[request_id]["etat"] == "fait"
    [outcome] = relais.read_answers(cloud, folder=tmp / "fiches")
    assert outcome.status == "erreur"


def test_relay_commits_carry_no_personal_identity(repos):
    cloud, pc, tmp = repos
    branch, _ = relais.request_cards(cloud, URL, "JUNGLE")
    relais.process_one(pc, relais.State(pc.git_dir() / "lolcoach-relais"), FakeAsker())
    sha = cloud.fetch(branch)
    log = git(tmp / "cloud", "log", "--format=%an <%ae> | %cn <%ce>", sha)
    assert set(log.split("\n")[:-1]) == {
        "lolcoach-relais <relais@lolcoach.invalid> | lolcoach-relais <relais@lolcoach.invalid>"}


def test_ai_failure_is_answered_as_an_error(repos):
    cloud, pc, tmp = repos
    relais.request_cards(cloud, URL, "JUNGLE")
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    relais.process_one(pc, state, FakeAsker(error=AIError("quota épuisé")))
    [outcome] = relais.read_answers(cloud, folder=tmp / "fiches")
    assert outcome.status == "erreur" and "quota épuisé" in outcome.detail
    assert load_cards(tmp / "fiches")[0] == []


def test_a_newer_request_replaces_the_older_one(repos):
    cloud, pc, tmp = repos
    _, first = relais.request_cards(cloud, URL, "JUNGLE")
    _, second = relais.request_cards(cloud, URL, "JUNGLE")
    assert first != second and len(cloud.heads()) == 1
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    assert relais.process_one(pc, state, FakeAsker()) == second


def test_requests_are_processed_oldest_first(repos):
    cloud, pc, tmp = repos
    from datetime import UTC, datetime

    relais.request_cards(cloud, "https://youtu.be/BBBBBBBBBBB", "TOP",
                         clock=lambda: datetime(2026, 11, 22, 12, tzinfo=UTC))
    _, oldest = relais.request_cards(cloud, "https://youtu.be/AAAAAAAAAAA", "JUNGLE",
                                     clock=lambda: datetime(2026, 11, 22, 11, tzinfo=UTC))
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    assert relais.process_one(pc, state, FakeAsker()) == oldest


def forge(cloud, branch, request):
    """Pousse une demande écrite à la main, comme pourrait le faire n'importe qui ayant accès
    au dépôt."""
    sha = cloud.commit({"demande.json": json.dumps(request).encode()}, "forgée", None)
    cloud.push(sha, branch, force=True)


@pytest.mark.parametrize("request_body", [
    {"type": "fiches", "id_demande": "x1", "video": "pas-une-video", "role": "JUNGLE"},
    {"type": "fiches", "id_demande": "x2", "video": VIDEO, "role": "ROOT"},
    {"type": "commande", "id_demande": "x3", "video": VIDEO, "role": "JUNGLE"},
    {"type": "fiches", "id_demande": "../../x4", "video": VIDEO, "role": "JUNGLE"},
    # Bonne forme, mais sur la branche d'une autre vidéo : refusée.
    {"type": "fiches", "id_demande": "x5", "video": "AAAAAAAAAAA", "role": "JUNGLE"},
])
def test_forged_requests_are_never_executed(repos, request_body):
    cloud, pc, tmp = repos
    forge(cloud, f"relais-fiches-{VIDEO}-jungle", request_body)
    ask = FakeAsker()
    assert relais.process_one(pc, relais.State(pc.git_dir() / "lolcoach-relais"), ask) is None
    assert ask.calls == []


def test_extra_fields_in_a_request_are_ignored(repos):
    cloud, pc, tmp = repos
    forge(cloud, f"relais-fiches-{VIDEO}-jungle", {
        "type": "fiches", "id_demande": "ok-1", "video": VIDEO, "role": "JUNGLE",
        "url": "https://exemple.test/autre", "commande": "rm -rf /"})
    ask = FakeAsker()
    relais.process_one(pc, relais.State(pc.git_dir() / "lolcoach-relais"), ask)
    assert ask.calls == [(f"https://www.youtube.com/watch?v={VIDEO}", "JUNGLE")]


def test_interrupted_work_is_answered_as_an_error_on_restart(repos):
    cloud, pc, tmp = repos
    branch, request_id = relais.request_cards(cloud, URL, "JUNGLE")
    folder = pc.git_dir() / "lolcoach-relais"
    relais.State(folder).mark(request_id, etat="en_cours", branche=branch)  # PC coupé net
    state = relais.State(folder)
    relais.recover(pc, state)
    [outcome] = relais.read_answers(cloud, folder=tmp / "fiches")
    assert outcome.status == "erreur" and "interrompu" in outcome.detail
    assert relais.process_one(pc, state, FakeAsker()) is None  # pas relancée d'elle-même


def test_only_one_relay_per_repository(repos):
    _, pc, _ = repos
    folder = pc.git_dir() / "lolcoach-relais"
    folder.mkdir(parents=True, exist_ok=True)
    first = relais.single_instance(folder)
    first.__enter__()
    try:
        with pytest.raises(relais.RelayError, match="tourne déjà"), \
                relais.single_instance(folder):
            pass
    finally:
        first.__exit__(None, None, None)
    with relais.single_instance(folder):  # verrou rendu à la fin
        pass


def test_lock_of_a_killed_relay_is_released(tmp_path):
    # Fermer la fenêtre du relais tue Python sans passer par `finally` : le relais suivant
    # doit pouvoir démarrer quand même.
    code = ("import sys, time; from pathlib import Path; from lolcoach import relais; "
            "verrou = relais.single_instance(Path(sys.argv[1])); verrou.__enter__(); "
            "print('pret', flush=True); time.sleep(60)")
    child = subprocess.Popen([sys.executable, "-c", code, str(tmp_path)],
                             stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout is not None and child.stdout.readline().strip() == "pret"
        with pytest.raises(relais.RelayError, match="tourne déjà"), \
                relais.single_instance(tmp_path):
            pass
    finally:
        child.kill()
        child.wait(timeout=10)
    for _ in range(50):  # Windows rend le verrou d'un processus tué un instant après sa fin
        try:
            with relais.single_instance(tmp_path):
                return
        except relais.RelayError:
            time.sleep(0.1)
    pytest.fail("verrou jamais rendu")


def test_watch_once_processes_everything_waiting(repos, capsys):
    cloud, pc, tmp = repos
    relais.request_cards(cloud, "https://youtu.be/AAAAAAAAAAA", "JUNGLE")
    relais.request_cards(cloud, "https://youtu.be/BBBBBBBBBBB", "TOP")
    ask = FakeAsker()
    relais.watch(pc, interval=0, once=True, ask=ask, stay_awake=False)
    assert len(ask.calls) == 2
    assert "Réponse envoyée" in capsys.readouterr().out
    assert [o.status for o in relais.read_answers(cloud, folder=tmp / "fiches")] == [
        "lue", "lue"]


def test_invalid_links_and_prefix_are_refused(repos, monkeypatch):
    cloud, _, _ = repos
    from lolcoach.connaissances import KnowledgeError

    with pytest.raises(KnowledgeError):
        relais.request_cards(cloud, "https://exemple.test/video", "JUNGLE")
    monkeypatch.setenv("LOLCOACH_RELAIS_PREFIXE", "../main")
    with pytest.raises(relais.RelayError):
        relais.prefix()
    monkeypatch.setenv("LOLCOACH_RELAIS_PREFIXE", "claude/relais")
    assert relais.branch_for(VIDEO, "TOP") == f"claude/relais-fiches-{VIDEO}-top"


def test_cloud_cannot_delete_so_it_marks_and_the_pc_cleans_up(repos, monkeypatch):
    """Vu sur GitHub : une session du cloud peut pousser une branche mais pas la supprimer
    (refus 403). Elle la marque comme lue ; le PC la supprime à son passage suivant."""
    cloud, pc, tmp = repos
    relais.request_cards(cloud, URL, "JUNGLE")
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    relais.process_one(pc, state, FakeAsker())

    def refused(branch):
        raise relais.RelayError("git push a échoué : 403")

    monkeypatch.setattr(cloud, "delete", refused)
    assert [o.cards for o in relais.read_answers(cloud, folder=tmp / "fiches")] == [1]
    assert len(cloud.heads()) == 1  # marquée, pas supprimée
    # Relancé : rien de nouveau, aucune fiche en double.
    assert relais.read_answers(cloud, folder=tmp / "fiches") == []
    assert len(load_cards(tmp / "fiches")[0]) == 1

    # Le PC non plus n'y arrive pas une première fois (coupure réseau) : la branche ne doit
    # pas être notée « examinée », sinon elle n'était plus jamais supprimée.
    real_delete = pc.delete
    monkeypatch.setattr(pc, "delete", refused)
    ask = FakeAsker()
    assert relais.process_one(pc, state, ask) is None and ask.calls == []
    monkeypatch.setattr(pc, "delete", real_delete)
    assert relais.process_one(pc, state, FakeAsker()) is None
    assert cloud.heads() == {}  # supprimée par le PC


def test_network_failure_while_fetching_does_not_skip_the_request(repos, monkeypatch):
    """Une coupure réseau pendant `git fetch` notait la branche « examinée » : la demande,
    valide, n'était plus jamais traitée tant que le cloud ne la reposait pas."""
    cloud, pc, tmp = repos
    _, request_id = relais.request_cards(cloud, URL, "JUNGLE")
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    real_fetch = pc.fetch

    def down(branch):
        raise relais.RelayError("git fetch a échoué : réseau injoignable")

    monkeypatch.setattr(pc, "fetch", down)
    ask = FakeAsker()
    assert relais.process_one(pc, state, ask) is None and ask.calls == []
    monkeypatch.setattr(pc, "fetch", real_fetch)
    assert relais.process_one(pc, state, ask) == request_id


def test_recover_keeps_the_request_when_the_network_is_down(repos, monkeypatch):
    """Une coupure réseau pendant `recover` notait la demande « faite » sans rien envoyer : le
    cloud attendait une réponse qui ne venait jamais."""
    cloud, pc, tmp = repos
    branch, request_id = relais.request_cards(cloud, URL, "JUNGLE")
    folder = pc.git_dir() / "lolcoach-relais"
    relais.State(folder).mark(request_id, etat="en_cours", branche=branch)
    state = relais.State(folder)

    def down(*args):
        raise relais.RelayError("git a échoué : réseau injoignable")

    monkeypatch.setattr(pc, "fetch", down)
    monkeypatch.setattr(pc, "heads", down)
    relais.recover(pc, state)
    assert state.requests[request_id]["etat"] == "en_cours"
    monkeypatch.undo()  # réseau revenu
    assert relais.process_one(pc, relais.State(folder), FakeAsker()) == request_id
    assert [o.status for o in relais.read_answers(cloud, folder=tmp / "fiches")] == ["lue"]


def test_recover_never_overwrites_an_answer_already_sent(repos):
    """PC coupé entre l'envoi de la réponse et sa note « faite » : au redémarrage, la vraie
    réponse était remplacée par « relais interrompu »."""
    cloud, pc, tmp = repos
    branch, request_id = relais.request_cards(cloud, URL, "JUNGLE")
    folder = pc.git_dir() / "lolcoach-relais"
    relais.process_one(pc, relais.State(folder), FakeAsker())
    relais.State(folder).mark(request_id, etat="en_cours", branche=branch)  # note perdue
    relais.recover(pc, relais.State(folder))
    assert [(o.status, o.cards) for o in relais.read_answers(cloud, folder=tmp / "fiches")] \
        == [("lue", 1)]


def test_answers_are_all_read_even_if_marking_one_fails(repos, monkeypatch):
    """Ni suppression ni marque « lue » possibles (réseau coupé) : l'exception sortait de la
    boucle et les réponses des autres branches n'étaient pas lues."""
    cloud, pc, tmp = repos
    relais.request_cards(cloud, "https://youtu.be/AAAAAAAAAAA", "JUNGLE")
    relais.request_cards(cloud, "https://youtu.be/BBBBBBBBBBB", "TOP")
    relais.watch(pc, interval=0, once=True, ask=FakeAsker(), stay_awake=False)

    def refused(*args, **kwargs):
        raise relais.RelayError("git push a échoué : réseau injoignable")

    monkeypatch.setattr(cloud, "delete", refused)
    monkeypatch.setattr(cloud, "push", refused)
    outcomes = relais.read_answers(cloud, folder=tmp / "fiches")
    assert [o.status for o in outcomes] == ["lue", "lue"]


def test_same_cards_are_never_written_twice(repos):
    cloud, pc, tmp = repos
    state = relais.State(pc.git_dir() / "lolcoach-relais")
    for _ in range(2):  # la même vidéo demandée deux fois, lue deux fois
        relais.request_cards(cloud, URL, "JUNGLE")
        relais.process_one(pc, state, FakeAsker())
        relais.read_answers(cloud, folder=tmp / "fiches")
    assert len(load_cards(tmp / "fiches")[0]) == 1


def test_git_never_sees_the_project_keys(repos, monkeypatch):
    """Vrai git : ses crochets et assistants d'identification ne reçoivent ni la clé Riot ni
    ANTHROPIC_API_KEY (valeurs factices ; seuls les noms sont comparés)."""
    from lolcoach.ia.fournisseurs import SECRET_ENV_VARS

    _cloud, pc, _tmp = repos
    for name in SECRET_ENV_VARS:
        monkeypatch.setenv(name, "secret-de-test")
    seen = {line.partition("=")[0].upper()
            for line in pc.run("-c", "alias.voir-env=!env", "voir-env").splitlines()}
    assert "PATH" in seen and "GIT_AUTHOR_NAME" in seen
    assert not seen & SECRET_ENV_VARS
    envs = []
    real_run = subprocess.run

    def spy(args, **kwargs):
        envs.append(kwargs.get("env"))
        return real_run(args, **kwargs)

    monkeypatch.setattr(relais.subprocess, "run", spy)
    blob = pc.run("hash-object", "-w", "--stdin", data=b"{}").strip()
    tree = pc.run("mktree", data=f"100644 blob {blob}\tdemande.json\n".encode()).strip()
    assert pc.read(tree, "demande.json", 100) == b"{}"
    assert envs and all(env is not None and not {k.upper() for k in env} & SECRET_ENV_VARS
                        for env in envs)


def test_git_read_failure_is_a_relay_error(tmp_path, monkeypatch):
    # Un git bloqué pendant la lecture ne doit pas arrêter la surveillance (qui n'attrape que
    # RelayError).
    git = relais.Git(tmp_path, "origin")

    def fake_run(args, **kwargs):
        if "-s" in args:
            return subprocess.CompletedProcess(args, 0, b"10", b"")
        raise subprocess.TimeoutExpired(args, 1)

    monkeypatch.setattr(relais.subprocess, "run", fake_run)
    with pytest.raises(relais.RelayError, match="cat-file"):
        git.read("abc", "demande.json", 100)


def test_video_id_with_trailing_newline_is_refused():
    with pytest.raises(relais.RelayError):
        relais.branch_for(VIDEO + "\n", "TOP")


@pytest.mark.parametrize("remote", ["--upload-pack=calc", "-oProxyCommand=x"])
def test_remote_read_as_a_git_option_is_refused(tmp_path, monkeypatch, remote):
    # Placé juste après « ls-remote » ou « fetch », git le lirait comme une option.
    monkeypatch.setenv("LOLCOACH_RELAIS_DISTANT", remote)
    with pytest.raises(relais.RelayError, match="LOLCOACH_RELAIS_DISTANT"):
        relais.Git(tmp_path)
    with pytest.raises(relais.RelayError):
        relais.Git(tmp_path, remote=remote)


@pytest.mark.parametrize("content", [
    {"demandes": None}, {"demandes": []}, {"demandes": {"abc": "texte", "def": None}}, [1],
])
def test_damaged_state_file_does_not_stop_the_relay(repos, content):
    _cloud, pc, _ = repos
    folder = pc.git_dir() / "lolcoach-relais"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "etat.json").write_text(json.dumps(content), encoding="utf-8")
    state = relais.State(folder)
    assert state.requests == {}
    assert relais.pending(pc, state) == []  # levait AttributeError
    relais.recover(pc, state)


@pytest.mark.parametrize("value", ["-1", "0", "nan", "inf", "abc"])
def test_watch_interval_out_of_range_is_refused(value):
    with pytest.raises(SystemExit) as stop:
        relais.build_parser().parse_args(["surveiller", "--intervalle", value])
    assert stop.value.code == 2
    assert relais.build_parser().parse_args(
        ["surveiller", "--intervalle", "30"]).intervalle == 30.0
