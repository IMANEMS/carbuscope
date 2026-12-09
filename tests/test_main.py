from __future__ import annotations

import json
import re

import responses

from carbuscope import main
from carbuscope.connecteurs import carburants as mod_carburants
from carbuscope.connecteurs import eia as mod_eia


def _env(monkeypatch, tmp_path, cle="CLE"):
    monkeypatch.setenv("CARBUSCOPE_MODE", "local")
    monkeypatch.setenv("DOSSIER_LOCAL", str(tmp_path))
    if cle:
        monkeypatch.setenv("EIA_API_KEY", cle)
    else:
        monkeypatch.delenv("EIA_API_KEY", raising=False)


@responses.activate
def test_collecte_carburants_en_local(monkeypatch, tmp_path, zip_carburants, capsys):
    _env(monkeypatch, tmp_path)
    responses.get(mod_carburants.URL, body=zip_carburants)

    assert main.main(["collecte", "carburants"]) == 0

    assert len(list((tmp_path / "brut" / "carburants").rglob("*.zip"))) == 1
    lignes = [json.loads(ligne) for ligne in capsys.readouterr().out.splitlines()]
    fin = [ligne for ligne in lignes if ligne["message"] == "Fin de la collecte"][0]
    assert fin["severity"] == "INFO" and fin["lot_id"].startswith("carburants_")


@responses.activate
def test_quotidien_continue_si_une_source_echoue(monkeypatch, tmp_path, reponse_eia, capsys):
    _env(monkeypatch, tmp_path)
    responses.get(mod_eia.URL, json=reponse_eia)
    responses.get(url=re.compile(r"https://api\.frankfurter\.dev/.*"), status=503)
    responses.get(
        url=__import__("re").compile(r"https://calendrier\.api\.gouv\.fr/.*"),
        json={"2026-01-01": "1er janvier", "2027-01-01": "1er janvier"},
    )

    code = main.main(["collecte", "quotidien"])

    assert code == 1  # Frankfurter et l'une des années fériées sont en échec
    assert len(list((tmp_path / "brut" / "eia_brent").rglob("*.json"))) == 1
    erreurs = [
        json.loads(ligne)
        for ligne in capsys.readouterr().out.splitlines()
        if '"severity": "ERROR"' in ligne
    ]
    assert any(e.get("source") == "frankfurter" for e in erreurs)


def test_eia_sans_cle_est_journalise_sans_tout_arreter(monkeypatch, tmp_path, capsys):
    _env(monkeypatch, tmp_path, cle=None)
    assert main.main(["collecte", "eia"]) == 1
    assert "Erreur inattendue" in capsys.readouterr().out
