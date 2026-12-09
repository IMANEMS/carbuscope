"""Ce que tous les connecteurs ont en commun.

Déroulé d'une collecte (un « lot ») :
  1. on crée un identifiant de lot unique ;
  2. on lit l'interrupteur chaos de la source ("ok", "down" ou "frozen") ;
  3. on récupère la réponse : fichier injecté dans chaos/, sinon la vraie source ;
  4. on la garde TELLE QUELLE dans la zone brute (même si elle est fausse) ;
  5. on vérifie son format ; les réponses JSON vont aussi dans Firestore.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

from carbuscope import chaos
from carbuscope.erreurs import DonneesInvalides, SourceIndisponible
from carbuscope.http import telecharger
from carbuscope.nosql import DepotNoSQL
from carbuscope.stockage import Stockage, chemin_brut

log = logging.getLogger(__name__)


def nouveau_lot(source: str, maintenant: datetime) -> str:
    return f"{source}_{maintenant:%Y%m%dT%H%M%SZ}_{uuid.uuid4().hex[:8]}"


@dataclass(frozen=True)
class ResultatLot:
    source: str
    lot_id: str
    chemin: str
    origine: str  # "source", "chaos" (fichier injecté) ou "frozen" (réponse figée)
    taille: int
    valide: bool


class Connecteur(ABC):
    source: str
    extension: str
    content_type: str
    collection_nosql: str | None = None  # si renseigné, la réponse JSON va aussi dans Firestore

    def __init__(self, session: requests.Session, maintenant: datetime | None = None) -> None:
        self.session = session
        self.maintenant = maintenant or datetime.now(UTC)

    @abstractmethod
    def url(self) -> str: ...

    def params(self) -> dict[str, Any] | None:
        return None

    def telecharger(self) -> bytes:
        return telecharger(self.session, self.url(), self.params()).content

    def masquer_secrets(self, contenu: bytes) -> bytes:
        """Retire une éventuelle clé d'API recopiée par la source dans sa réponse."""
        return contenu

    @abstractmethod
    def valider(self, contenu: bytes) -> None:
        """Lève DonneesInvalides si la réponse n'a pas le format attendu."""

    def document_nosql(self, contenu: bytes) -> dict[str, Any]:
        return json.loads(contenu)


def _derniere_reponse(stockage_brut: Stockage, source: str) -> bytes | None:
    fichiers = stockage_brut.lister(f"{source}/")
    return stockage_brut.lire(fichiers[-1]) if fichiers else None


def executer(
    connecteur: Connecteur,
    stockage_brut: Stockage,
    stockage_chaos: Stockage,
    depot_nosql: DepotNoSQL | None = None,
) -> ResultatLot:
    source = connecteur.source
    maintenant = connecteur.maintenant
    lot_id = nouveau_lot(source, maintenant)
    contexte = {"source": source, "lot_id": lot_id}
    debut = time.monotonic()
    log.info("Début de la collecte", extra=contexte)

    etat = chaos.etat_source(stockage_chaos, source)
    injecte = None
    if etat == "down":
        log.error("Interrupteur chaos sur « down » : source considérée en panne", extra=contexte)
        raise SourceIndisponible(f"{source} : interrupteur chaos sur « down »")

    contenu: bytes | None = None
    origine = "source"
    if etat == "frozen":
        contenu = _derniere_reponse(stockage_brut, source)
        origine = "frozen"
        log.warning("Interrupteur chaos sur « frozen » : réponse figée", extra=contexte)
    if contenu is None:
        injecte = chaos.fichier_injecte(stockage_chaos, source)
        if injecte is not None:
            contenu, origine = injecte[1], "chaos"
            log.warning(
                "Fichier injecté dans la zone chaos", extra={**contexte, "fichier": injecte[0]}
            )
        else:
            contenu, origine = connecteur.telecharger(), "source"

    contenu = connecteur.masquer_secrets(contenu)
    chemin = chemin_brut(source, lot_id, maintenant, connecteur.extension)
    metadonnees = {
        "lot_id": lot_id,
        "source": source,
        "origine": origine,
        "url": connecteur.url(),
        "collecte_utc": maintenant.isoformat(),
        "sha256": hashlib.sha256(contenu).hexdigest(),
    }
    # Étape clé : la réponse brute est gardée AVANT toute vérification.
    emplacement = stockage_brut.ecrire(chemin, contenu, connecteur.content_type, metadonnees)
    if injecte is not None:
        chaos.marquer_traite(stockage_chaos, injecte[0], lot_id)

    try:
        connecteur.valider(contenu)
    except DonneesInvalides:
        log.error(
            "Réponse invalide (gardée dans la zone brute)",
            extra={**contexte, "chemin": emplacement},
        )
        raise

    if depot_nosql is not None and connecteur.collection_nosql:
        depot_nosql.enregistrer(
            connecteur.collection_nosql,
            lot_id,
            {
                "source": source,
                "lot_id": lot_id,
                "collecte_utc": maintenant,
                "origine": origine,
                "reponse": connecteur.document_nosql(contenu),
            },
        )

    resultat = ResultatLot(source, lot_id, emplacement, origine, len(contenu), True)
    log.info(
        "Fin de la collecte",
        extra={
            **contexte,
            "chemin": emplacement,
            "origine": origine,
            "octets": len(contenu),
            "duree_s": round(time.monotonic() - debut, 2),
        },
    )
    return resultat
