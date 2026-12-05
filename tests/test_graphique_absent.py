"""Sans matplotlib, la démo et le graphique s'arrêtent sur un message qui dit quoi installer."""

from __future__ import annotations

import builtins

import pytest

from lolcoach.demo import main


def test_demo_option_without_matplotlib_stops_before_simulating(tmp_path, monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.split(".")[0] == "matplotlib":
            raise ImportError("matplotlib absent (simulé)")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(SystemExit, match=r"\[demo\]"):
        main(["--dossier", str(tmp_path / "demo"), "--graphique", str(tmp_path / "g.png")])
    assert not (tmp_path / "demo").exists()
