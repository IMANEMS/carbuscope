from __future__ import annotations

import pytest
import responses

from carbuscope import chaos
from carbuscope.connecteurs import ConnecteurCarburants, executer
from carbuscope.connecteurs import carburants as mod_carburants
from carbuscope.erreurs import DonneesInvalides, SourceIndisponible
from tests.conftest import MAINTENANT, ecrire_interrupteurs, faire_zip


def test_sans_fichier_tout_est_ok(stockages):
    _, zone_chaos = stockages
    assert chaos.etat_source(zone_chaos, "carburants") == "ok"


def test_interrupteur_inconnu_ou_fichier_illisible(stockages):
    _, zone_chaos = stockages
    ecrire_interrupteurs(zone_chaos, carburants="explose", eia_brent="down")
    assert chaos.lire_interrupteurs(zone_chaos) == {"eia_brent": "down"}

    zone_chaos.ecrire("switches.json", b"{pas du json", "application/json", {})
    assert chaos.lire_interrupteurs(zone_chaos) == {}


def test_down_simule_une_panne_sans_appeler_la_source(session, stockages):
    brut, zone_chaos = stockages
    ecrire_interrupteurs(zone_chaos, carburants="down")

    with responses.RequestsMock() as mock:  # aucun appel réseau autorisé
        with pytest.raises(SourceIndisponible):
            executer(ConnecteurCarburants(session, MAINTENANT), brut, zone_chaos)
        assert len(mock.calls) == 0


@responses.activate
def test_frozen_renvoie_la_derniere_reponse(session, stockages, zip_carburants):
    brut, zone_chaos = stockages
    responses.get(mod_carburants.URL, body=zip_carburants)
    executer(ConnecteurCarburants(session, MAINTENANT), brut, zone_chaos)

    ecrire_interrupteurs(zone_chaos, carburants="frozen")
    resultat = executer(ConnecteurCarburants(session, MAINTENANT), brut, zone_chaos)

    assert resultat.origine == "frozen"
    assert len(responses.calls) == 1  # la source n'a pas été rappelée
    fichiers = brut.lister("carburants/")
    assert len(fichiers) == 2 and brut.lire(fichiers[0]) == brut.lire(fichiers[1])


def test_fichier_injecte_suit_le_chemin_normal_puis_est_range(session, stockages):
    brut, zone_chaos = stockages
    faux = faire_zip(
        b"<pdv_liste><pdv id='1'><prix nom='Gazole' valeur='210.9'/></pdv></pdv_liste>"
    )
    zone_chaos.ecrire("carburants/prix_x100.zip", faux, "application/zip", {})

    with responses.RequestsMock() as mock:
        resultat = executer(ConnecteurCarburants(session, MAINTENANT), brut, zone_chaos)
        assert len(mock.calls) == 0

    assert resultat.origine == "chaos"
    assert brut.lire(brut.lister("carburants/")[0]) == faux
    assert zone_chaos.lister("carburants/") == [
        f"carburants/traites/{resultat.lot_id}__prix_x100.zip"
    ]


def test_fichier_injecte_invalide_est_garde_et_signale(session, stockages):
    brut, zone_chaos = stockages
    zone_chaos.ecrire("carburants/casse.zip", b"n'importe quoi", "application/zip", {})

    with pytest.raises(DonneesInvalides):
        executer(ConnecteurCarburants(session, MAINTENANT), brut, zone_chaos)
    assert len(brut.lister("carburants/")) == 1


def test_le_lisez_moi_n_est_pas_une_injection(tmp_path):
    from carbuscope.chaos import fichier_injecte
    from carbuscope.stockage import StockageLocal

    chaos = StockageLocal(tmp_path)
    chaos.ecrire("carburants/LISEZ-MOI.txt", b"Deposez ici un faux fichier.", "text/plain", {})
    assert fichier_injecte(chaos, "carburants") is None
    chaos.ecrire("carburants/faux.zip", b"pas un zip", "application/zip", {})
    assert fichier_injecte(chaos, "carburants")[0] == "carburants/faux.zip"
