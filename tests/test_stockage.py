from __future__ import annotations

from unittest.mock import MagicMock

from carbuscope.stockage import StockageGCS, StockageLocal, chemin_brut
from tests.conftest import MAINTENANT


def test_convention_de_nommage():
    assert (
        chemin_brut("eia_brent", "eia_brent_x", MAINTENANT, "json")
        == "eia_brent/date=2026-12-08/eia_brent_x.json"
    )


def test_stockage_local_aller_retour(tmp_path):
    stock = StockageLocal(tmp_path)
    assert stock.lister("a/") == [] and stock.lire("a/x") is None
    stock.ecrire("a/x.txt", b"bonjour", "text/plain", {})
    stock.deplacer("a/x.txt", "a/traites/x.txt")
    assert stock.lister("a/") == ["a/traites/x.txt"]
    assert stock.lire("a/traites/x.txt") == b"bonjour"


def test_stockage_gcs_refuse_d_ecraser():
    client = MagicMock()
    client.bucket.return_value.name = "projet-brut"
    stock = StockageGCS("projet-brut", client=client)

    url = stock.ecrire("s/date=2026-12-08/l.json", b"{}", "application/json", {"lot_id": "l"})

    blob = client.bucket.return_value.blob.return_value
    blob.upload_from_string.assert_called_once_with(
        b"{}", content_type="application/json", if_generation_match=0
    )
    assert url == "gs://projet-brut/s/date=2026-12-08/l.json"
