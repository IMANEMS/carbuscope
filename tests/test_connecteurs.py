from __future__ import annotations

import json
import re

import pytest
import responses

from carbuscope.connecteurs import (
    ConnecteurCarburants,
    ConnecteurEIA,
    ConnecteurFrankfurter,
    ConnecteurJoursFeries,
    executer,
)
from carbuscope.connecteurs import carburants as mod_carburants
from carbuscope.connecteurs import eia as mod_eia
from carbuscope.erreurs import DonneesInvalides, SourceIndisponible
from tests.conftest import MAINTENANT, faire_zip

# ---------- Carburants ----------


@responses.activate
def test_carburants_ok_stocke_la_reponse_brute(session, stockages, zip_carburants):
    brut, chaos = stockages
    responses.get(mod_carburants.URL, body=zip_carburants, content_type="application/zip")

    resultat = executer(ConnecteurCarburants(session, MAINTENANT), brut, chaos)

    assert resultat.origine == "source"
    assert re.fullmatch(
        r".*carburants/date=2026-12-08/carburants_20261208T130000Z_[0-9a-f]{8}\.zip",
        resultat.chemin,
    )
    fichiers = brut.lister("carburants/")
    assert len(fichiers) == 1
    assert brut.lire(fichiers[0]) == zip_carburants  # gardé tel quel, octet pour octet


@responses.activate
def test_carburants_503_leve_source_indisponible(session, stockages):
    brut, chaos = stockages
    responses.get(mod_carburants.URL, status=503)

    with pytest.raises(SourceIndisponible):
        executer(ConnecteurCarburants(session, MAINTENANT), brut, chaos)
    assert brut.lister("carburants/") == []


@responses.activate
def test_carburants_reponse_invalide_est_gardee_puis_signalee(session, stockages):
    brut, chaos = stockages
    responses.get(mod_carburants.URL, body=b"<html>maintenance</html>")

    with pytest.raises(DonneesInvalides):
        executer(ConnecteurCarburants(session, MAINTENANT), brut, chaos)
    # Le brut est sacré : même une réponse fausse est conservée pour l'enquête.
    assert len(brut.lister("carburants/")) == 1


@pytest.mark.parametrize(
    "contenu",
    [
        faire_zip(b"<autre_chose/>"),
        faire_zip(b"rien", nom="lisez-moi.txt"),
        b"PK pas vraiment un zip",
    ],
)
def test_carburants_validation(session, contenu):
    with pytest.raises(DonneesInvalides):
        ConnecteurCarburants(session, MAINTENANT).valider(contenu)


# ---------- EIA ----------


@responses.activate
def test_eia_masque_la_cle_et_remplit_firestore(session, stockages, depot, reponse_eia):
    brut, chaos = stockages
    responses.get(mod_eia.URL, json=reponse_eia)

    resultat = executer(ConnecteurEIA(session, "CLE-SECRETE-TEST", MAINTENANT), brut, chaos, depot)

    contenu = brut.lire(brut.lister("eia_brent/")[0])
    assert b"CLE-SECRETE-TEST" not in contenu
    assert mod_eia.MASQUE.encode() in contenu
    document = depot.documents["reponses_eia"][resultat.lot_id]
    assert document["reponse"]["response"]["data"][0]["value"] == "71.30"
    assert "CLE-SECRETE-TEST" not in json.dumps(document, default=str)


@responses.activate
def test_eia_envoie_les_bons_parametres(session, stockages, reponse_eia):
    brut, chaos = stockages
    responses.get(mod_eia.URL, json=reponse_eia)

    executer(ConnecteurEIA(session, "CLE", MAINTENANT), brut, chaos)

    url = responses.calls[0].request.url
    assert "RBRTE" in url and "frequency=daily" in url and "start=2026-11-08" in url


def test_eia_sans_cle_refuse_de_demarrer(session):
    with pytest.raises(ValueError):
        ConnecteurEIA(session, None, MAINTENANT)


@pytest.mark.parametrize(
    "contenu",
    [b"pas du json", b'{"response": {"data": []}}', b'{"response": {"data": [{"period": "x"}]}}'],
)
def test_eia_validation(session, contenu):
    with pytest.raises(DonneesInvalides):
        ConnecteurEIA(session, "CLE", MAINTENANT).valider(contenu)


# ---------- Frankfurter ----------


@responses.activate
def test_frankfurter_ok(session, stockages, depot, reponse_frankfurter):
    brut, chaos = stockages
    connecteur = ConnecteurFrankfurter(session, MAINTENANT)
    assert connecteur.url().endswith("/2026-10-24..")
    responses.get(connecteur.url(), json=reponse_frankfurter)

    resultat = executer(connecteur, brut, chaos, depot)

    assert "base=USD" in responses.calls[0].request.url
    assert depot.documents["reponses_frankfurter"][resultat.lot_id]["reponse"]["base"] == "USD"


@pytest.mark.parametrize(
    "contenu", [b"x", b'{"rates": {}}', b'{"rates": {"2026-12-04": {"USD": 1}}}']
)
def test_frankfurter_validation(session, contenu):
    with pytest.raises(DonneesInvalides):
        ConnecteurFrankfurter(session, MAINTENANT).valider(contenu)


# ---------- Jours fériés ----------


@responses.activate
def test_jours_feries_ok(session, stockages, depot):
    brut, chaos = stockages
    connecteur = ConnecteurJoursFeries(session, 2027, MAINTENANT)
    responses.get(connecteur.url(), json={"2027-01-01": "1er janvier", "2027-12-25": "Noël"})

    resultat = executer(connecteur, brut, chaos, depot)

    assert depot.documents["reponses_jours_feries"][resultat.lot_id]["reponse"]["annee"] == 2027


@pytest.mark.parametrize("contenu", [b"x", b"{}", b'{"2026-01-01": "1er janvier"}'])
def test_jours_feries_validation(session, contenu):
    with pytest.raises(DonneesInvalides):
        ConnecteurJoursFeries(session, 2027, MAINTENANT).valider(contenu)
