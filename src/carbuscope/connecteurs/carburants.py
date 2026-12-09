"""Prix des carburants en France : flux instantané officiel (fichier ZIP contenant un XML).

Licence Ouverte Etalab 2.0. Mis à jour environ toutes les 10 minutes.
"""

from __future__ import annotations

import io
import zipfile

from carbuscope.connecteurs.base import Connecteur
from carbuscope.erreurs import DonneesInvalides

URL = "https://donnees.roulez-eco.fr/opendata/instantane"


class ConnecteurCarburants(Connecteur):
    source = "carburants"
    extension = "zip"
    content_type = "application/zip"

    def url(self) -> str:
        return URL

    def valider(self, contenu: bytes) -> None:
        if not contenu.startswith(b"PK"):
            raise DonneesInvalides("carburants : la réponse n'est pas un fichier ZIP")
        try:
            with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
                xmls = [n for n in archive.namelist() if n.lower().endswith(".xml")]
                if not xmls:
                    raise DonneesInvalides("carburants : aucun fichier XML dans le ZIP")
                with archive.open(xmls[0]) as fichier:
                    debut = fichier.read(2048)
        except zipfile.BadZipFile as erreur:
            raise DonneesInvalides(f"carburants : ZIP illisible ({erreur})") from erreur
        if b"<pdv_liste" not in debut:
            raise DonneesInvalides("carburants : le XML ne contient pas <pdv_liste>")
