"""Zone chaos : là où l'équipe pédagogique peut perturber les sources.

Deux mécanismes, dans le bucket chaos :
  - switches.json : un interrupteur par source : "ok", "down" ou "frozen" ;
  - <source>/ : un fichier déposé ici est traité comme une vraie réponse de la source,
    puis rangé dans <source>/traites/ pour ne pas être relu.
"""

from __future__ import annotations

import json
import logging

from carbuscope.stockage import Stockage

ETATS = {"ok", "down", "frozen"}
FICHIER_INTERRUPTEURS = "switches.json"

log = logging.getLogger(__name__)


def lire_interrupteurs(stockage_chaos: Stockage) -> dict[str, str]:
    contenu = stockage_chaos.lire(FICHIER_INTERRUPTEURS)
    if contenu is None:
        return {}
    try:
        interrupteurs = json.loads(contenu)
    except json.JSONDecodeError:
        log.error("switches.json illisible : toutes les sources restent sur « ok »")
        return {}
    valides = {}
    for source, etat in interrupteurs.items():
        if etat in ETATS:
            valides[source] = etat
        else:
            log.error("Interrupteur inconnu ignoré", extra={"source": source, "etat": etat})
    return valides


def etat_source(stockage_chaos: Stockage, source: str) -> str:
    return lire_interrupteurs(stockage_chaos).get(source, "ok")


def _est_une_explication(chemin: str) -> bool:
    """Le mode d'emploi (LISEZ-MOI.txt) et les fichiers cachés ne sont pas des injections."""
    nom = chemin.rsplit("/", 1)[-1]
    return nom.upper().startswith("LISEZ-MOI") or nom.startswith(".") or nom == ""


def fichier_injecte(stockage_chaos: Stockage, source: str) -> tuple[str, bytes] | None:
    """Renvoie le plus ancien fichier déposé dans chaos/<source>/, s'il y en a un."""
    candidats = [
        c
        for c in stockage_chaos.lister(f"{source}/")
        if not c.startswith(f"{source}/traites/") and not _est_une_explication(c)
    ]
    if not candidats:
        return None
    chemin = candidats[0]
    contenu = stockage_chaos.lire(chemin)
    return (chemin, contenu) if contenu is not None else None


def marquer_traite(stockage_chaos: Stockage, chemin: str, lot_id: str) -> None:
    source, _, nom = chemin.partition("/")
    stockage_chaos.deplacer(chemin, f"{source}/traites/{lot_id}__{nom.replace('/', '_')}")
