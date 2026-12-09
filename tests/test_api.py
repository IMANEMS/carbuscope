from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from carbuscope import api


class LecteurFactice:
    def __init__(self, lignes=None) -> None:
        self.lignes = lignes if lignes is not None else []
        self.appels: list[tuple[str, dict]] = []

    def lire(self, sql, parametres=None):
        self.appels.append((sql, parametres or {}))
        return self.lignes


@pytest.fixture
def client_api():
    def _client(lignes=None):
        lecteur = LecteurFactice(lignes)
        api.app.dependency_overrides[api.obtenir_lecteur] = lambda: lecteur
        return TestClient(api.app), lecteur

    yield _client
    api.app.dependency_overrides.clear()


def test_sante_et_swagger(client_api):
    client, _ = client_api()
    assert client.get("/sante").json()["statut"] == "ok"
    chemins = client.get("/openapi.json").json()["paths"]
    assert {"/prix/courants", "/produits/{code_produit}/historique", "/indicateurs"} <= set(chemins)


def test_prix_courants_parametres(client_api):
    ligne = {
        "station_id": "92004001",
        "code_produit": "GAZOLE",
        "produit": "Gazole",
        "prix_eur_litre": 1.959,
        "maj_utc": datetime(2026, 12, 8, 9, tzinfo=UTC),
        "departement": "92",
    }
    client, lecteur = client_api([ligne])

    reponse = client.get("/prix/courants", params={"produit": "gazole", "departement": "92"})

    assert reponse.status_code == 200
    assert reponse.json()[0]["prix_eur_litre"] == 1.959
    sql, parametres = lecteur.appels[0]
    assert "@produit" in sql and parametres["produit"] == "GAZOLE"  # requête paramétrée
    assert parametres["departement"] == "92" and parametres["limite"] == 50


def test_prix_courants_limite_et_type_route_controles(client_api):
    client, _ = client_api()
    assert client.get("/prix/courants", params={"limite": 10_000}).status_code == 422
    assert client.get("/prix/courants", params={"type_route": "Piste"}).status_code == 422


def test_historique(client_api):
    point = {
        "date_prix": date(2026, 12, 7),
        "code_source": "carburants",
        "prix_moyen_eur_litre": 1.98,
        "prix_min_eur_litre": 1.8,
        "prix_max_eur_litre": 2.4,
        "nb_prix": 9000,
    }
    client, lecteur = client_api([point])

    reponse = client.get(
        "/produits/GAZOLE/historique",
        params={"date_debut": "2026-12-01", "date_fin": "2026-12-07"},
    )

    assert reponse.status_code == 200 and reponse.json()[0]["nb_prix"] == 9000
    sql, parametres = lecteur.appels[0]
    assert "date_prix BETWEEN @date_debut AND @date_fin" in sql
    assert parametres["date_debut"] == date(2026, 12, 1)


@pytest.mark.parametrize(
    "params",
    [
        {"date_debut": "2026-12-07", "date_fin": "2026-12-01"},
        {"date_debut": "2024-01-01", "date_fin": "2026-12-01"},
    ],
)
def test_historique_periode_invalide(client_api, params):
    client, _ = client_api()
    assert client.get("/produits/GAZOLE/historique", params=params).status_code == 422


def test_prix_a_la_date(client_api):
    lignes = [
        {
            "code_source": "carburants",
            "prix_moyen_eur_litre": 1.98,
            "prix_origine_moyen": 1.98,
            "unite_origine": "EUR par litre",
            "nb_prix": 9000,
        },
        {
            "code_source": "eia_brent",
            "prix_moyen_eur_litre": 0.39,
            "prix_origine_moyen": 71.3,
            "unite_origine": "USD par baril",
            "nb_prix": 1,
        },
    ]
    client, _ = client_api(lignes)
    reponse = client.get("/produits/GAZOLE/prix-a-la-date", params={"date": "2026-12-04"})
    assert [r["code_source"] for r in reponse.json()] == ["carburants", "eia_brent"]

    client, _ = client_api([])
    assert (
        client.get("/produits/GAZOLE/prix-a-la-date", params={"date": "2026-12-04"}).status_code
        == 404
    )


def test_indicateurs(client_api):
    client, lecteur = client_api([{"delai_jours": 6, "correlation": 0.82}])
    assert len(client.get("/indicateurs").json()) == len(api.INDICATEURS)

    reponse = client.get("/indicateurs/q2")
    assert reponse.json()["lignes"][0]["delai_jours"] == 6
    assert "ind_q2_delai_repercussion" in lecteur.appels[0][0]
    assert "ORDER BY delai_jours" in lecteur.appels[0][0]
    assert client.get("/indicateurs/drop_table").status_code == 404


def test_produits(client_api):
    client, _ = client_api([{"code_produit": "GAZOLE", "code_parent": "PETROLE_BRUT"}])
    assert client.get("/produits").json()[0]["code_parent"] == "PETROLE_BRUT"


def test_tableau_de_bord_page_et_donnees(client_api):
    from carbuscope import tableau_de_bord

    tableau_de_bord.vider_cache()
    client, lecteur = client_api([{"x": 1}])

    page = client.get("/tableau-de-bord")
    assert page.status_code == 200 and "CarbuScope" in page.text
    assert client.get("/", follow_redirects=False).headers["location"] == "/tableau-de-bord"

    donnees = client.get("/tableau-de-bord/donnees").json()
    assert set(tableau_de_bord.REQUETES) <= set(donnees)
    assert donnees["q1"] == [{"x": 1}] and donnees["parametres"]["conso_mensuelle_litres"] == 9000
    nb_requetes = len(lecteur.appels)
    client.get("/tableau-de-bord/donnees")  # 2e appel : servi par le cache
    assert len(lecteur.appels) == nb_requetes
    assert any("{supervision}" in sql for sql, _ in lecteur.appels)
    tableau_de_bord.vider_cache()


def test_tableau_de_bord_une_requete_en_erreur_ne_casse_pas_la_page():
    from carbuscope import tableau_de_bord

    class LecteurFragile:
        def lire(self, sql, parametres=None):
            if "supervision" in sql:
                raise PermissionError("pas de droit")
            return []

    donnees = tableau_de_bord.collecter(LecteurFragile())
    assert donnees["sla"] == {"erreur": "PermissionError"}
    assert donnees["q1"] == []


def test_lecteur_bigquery_filtre_vide_envoye_en_string(monkeypatch):
    """Bug corrigé : un filtre laissé vide (None) faisait planter /prix/courants (erreur 500)."""
    import sys
    import types

    capture = {}

    class Param:
        def __init__(self, nom, type_, valeur):
            capture[nom] = type_

    class Resultat:
        def result(self):
            return []

    class Client:
        def __init__(self, project):
            pass

        def query(self, sql, job_config=None):
            capture["sql"] = sql
            return Resultat()

    faux = types.SimpleNamespace(
        Client=Client, ScalarQueryParameter=Param, QueryJobConfig=lambda query_parameters: None
    )
    monkeypatch.setitem(sys.modules, "google.cloud.bigquery", faux)
    monkeypatch.setattr("google.cloud.bigquery", faux, raising=False)
    lecteur = api.LecteurBigQuery("projet")
    lecteur.lire("SELECT 1 FROM `{metier}.a`, `{supervision}.b`", {"departement": None, "n": 3})
    assert capture["departement"] == "STRING" and capture["n"] == "INT64"
    assert "`projet.metier.a`" in capture["sql"] and "`projet.supervision.b`" in capture["sql"]


def test_recherche_communes_et_prix(client_api):
    ligne = {"ville": "Le Bourget", "cp": "93350", "nb_stations": 3, "prix_moyen": 2.04}
    client, lecteur = client_api([ligne])

    r = client.get("/recherche/communes", params={"q": "bourg"})
    assert r.status_code == 200 and r.json()[0]["cp"] == "93350"
    sql, params = lecteur.appels[-1]
    assert params == {"q": "bourg"} and "NORMALIZE" in sql and "est_ile_de_france" in sql

    params = {"ville": "Le Bourget", "cp": "93350", "produit": "sp98"}
    r = client.get("/recherche/prix", params=params)
    assert r.status_code == 200
    corps = r.json()
    assert corps["produit"] == "SP98" and corps["prix_moyen_idf"] == 2.04
    sql_prix = lecteur.appels[-2][0]
    assert "ST_DWITHIN" in sql_prix and lecteur.appels[-2][1]["rayon_m"] == 5000


def test_recherche_refuse_les_entrees_invalides(client_api):
    client, _ = client_api([])
    assert client.get("/recherche/communes", params={"q": "a"}).status_code == 422
    assert client.get("/recherche/prix", params={"ville": "Paris", "cp": "75"}).status_code == 422
