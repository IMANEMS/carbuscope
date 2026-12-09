"""Lecture des réponses brutes : on les transforme en lignes, SANS rien corriger.

Les valeurs restent du texte, comme dans la source. Le nettoyage (types, unités,
fuseau horaire, prix aberrants) est fait ensuite dans BigQuery par dbt : ainsi
une erreur de nettoyage peut toujours être corrigée et rejouée.
"""

from __future__ import annotations

import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

from carbuscope.erreurs import DonneesInvalides

Ligne = dict[str, Any]


def _xml_du_zip(contenu: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
            nom = next(n for n in archive.namelist() if n.lower().endswith(".xml"))
            return archive.read(nom)
    except (zipfile.BadZipFile, StopIteration) as erreur:
        raise DonneesInvalides(f"carburants : ZIP illisible ({erreur})") from erreur


def analyser_carburants(contenu: bytes) -> tuple[list[Ligne], list[Ligne]]:
    """Renvoie (prix, stations). L'encodage ISO-8859-1 est lu dans l'en-tête du XML."""
    try:
        racine = ET.fromstring(_xml_du_zip(contenu))
    except ET.ParseError as erreur:
        raise DonneesInvalides(f"carburants : XML illisible ({erreur})") from erreur

    prix: list[Ligne] = []
    stations: list[Ligne] = []
    for pdv in racine.iter("pdv"):
        station_id = pdv.get("id")
        services = sorted(s.text or "" for s in pdv.iter("service"))
        horaires = pdv.find("horaires")
        station = {
            "station_id": station_id,
            "latitude": pdv.get("latitude"),
            "longitude": pdv.get("longitude"),
            "cp": pdv.get("cp"),
            "pop": pdv.get("pop"),
            "adresse": (pdv.findtext("adresse") or "").strip(),
            "ville": (pdv.findtext("ville") or "").strip(),
            "automate_24_24": horaires.get("automate-24-24") if horaires is not None else None,
            "services": json.dumps(services, ensure_ascii=False),
        }
        # Empreinte des attributs : elle change seulement si la station change (pour la SCD2).
        station["empreinte"] = hashlib.sha1(
            json.dumps(station, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        stations.append(station)
        for p in pdv.iter("prix"):
            prix.append(
                {
                    "station_id": station_id,
                    "carburant_id": p.get("id"),
                    "carburant_nom": p.get("nom"),
                    "maj": p.get("maj"),
                    "valeur": p.get("valeur"),
                }
            )
    return prix, stations


def analyser_eia(contenu: bytes) -> list[Ligne]:
    lignes = json.loads(contenu)["response"]["data"]
    return [
        {
            "periode": ligne.get("period"),
            "serie": ligne.get("series"),
            "valeur": None if ligne.get("value") is None else str(ligne.get("value")),
            "unite": ligne.get("units"),
        }
        for ligne in lignes
    ]


def analyser_frankfurter(contenu: bytes) -> list[Ligne]:
    document = json.loads(contenu)
    base = document.get("base")
    return [
        {"date": jour, "devise_depart": base, "devise_arrivee": devise, "taux": str(taux)}
        for jour, valeurs in document["rates"].items()
        for devise, taux in valeurs.items()
    ]


def analyser_jours_feries(contenu: bytes) -> list[Ligne]:
    return [{"date": jour, "libelle": nom} for jour, nom in json.loads(contenu).items()]
