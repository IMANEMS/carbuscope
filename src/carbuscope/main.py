"""Point d'entrée en ligne de commande.

carbuscope collecte carburants     # toutes les 15 minutes
carbuscope collecte quotidien      # une fois par jour : EIA, Frankfurter, jours fériés
carbuscope collecte eia | frankfurter | jours_feries
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from carbuscope.config import Config
from carbuscope.connecteurs import (
    Connecteur,
    ConnecteurCarburants,
    ConnecteurEIA,
    ConnecteurFrankfurter,
    ConnecteurJoursFeries,
    executer,
)
from carbuscope.erreurs import ErreurCollecte
from carbuscope.http import creer_session
from carbuscope.journal import configurer_logs
from carbuscope.nosql import DepotFirestore, DepotNoSQL
from carbuscope.stockage import Stockage, StockageGCS, StockageLocal

log = logging.getLogger("carbuscope")

CIBLES = ("carburants", "eia", "frankfurter", "jours_feries", "quotidien")


def fabriques_connecteurs(
    cible: str, config: Config, maintenant: datetime
) -> list[tuple[str, Callable[[], Connecteur]]]:
    """Renvoie (nom de source, fabrique) : chaque connecteur est créé au dernier moment."""
    session = creer_session()
    annee = maintenant.year
    par_cible: dict[str, list[tuple[str, Callable[[], Connecteur]]]] = {
        "carburants": [("carburants", lambda: ConnecteurCarburants(session, maintenant))],
        "eia": [("eia_brent", lambda: ConnecteurEIA(session, config.eia_api_key, maintenant))],
        "frankfurter": [("frankfurter", lambda: ConnecteurFrankfurter(session, maintenant))],
        "jours_feries": [
            ("jours_feries", lambda: ConnecteurJoursFeries(session, annee, maintenant)),
            ("jours_feries", lambda: ConnecteurJoursFeries(session, annee + 1, maintenant)),
        ],
    }
    par_cible["quotidien"] = par_cible["eia"] + par_cible["frankfurter"] + par_cible["jours_feries"]
    return par_cible[cible]


def construire_stockages(config: Config) -> tuple[Stockage, Stockage, DepotNoSQL | None]:
    if config.mode == "gcp":
        return (
            StockageGCS(config.bucket_brut),
            StockageGCS(config.bucket_chaos),
            DepotFirestore(config.projet_gcp),
        )
    racine = config.dossier_local
    return StockageLocal(f"{racine}/brut"), StockageLocal(f"{racine}/chaos"), None


def collecter(cible: str, config: Config) -> int:
    """Lance la collecte. Une source en échec n'empêche pas les autres de tourner."""
    maintenant = datetime.now(UTC)
    brut, chaos_, nosql = construire_stockages(config)
    echecs = 0
    for source, fabrique in fabriques_connecteurs(cible, config, maintenant):
        try:
            executer(fabrique(), brut, chaos_, nosql)
        except ErreurCollecte as erreur:
            echecs += 1
            log.error("Collecte en échec", extra={"source": source, "erreur": str(erreur)})
        except Exception:
            echecs += 1
            log.exception("Erreur inattendue", extra={"source": source})
    # Code de sortie 1 en cas d'échec : Cloud Run marque l'exécution en erreur (supervision).
    return 1 if echecs else 0


def charger(config: Config, depuis: date) -> int:
    """Charge les fichiers bruts pas encore chargés dans la couche « brut » de BigQuery."""
    from carbuscope.chargement.chargeur import EntrepotBigQuery, charger_tout

    brut, _, _ = construire_stockages(config)
    try:
        lignes = charger_tout(brut, EntrepotBigQuery(config.projet_gcp), depuis)
    except Exception:
        log.exception("Chargement en échec")
        return 1
    log.info("Chargement terminé", extra={"lignes_ajoutees": lignes})
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="carbuscope")
    sous = parser.add_subparsers(dest="commande", required=True)
    collecte = sous.add_parser("collecte", help="récupérer les données d'une source")
    collecte.add_argument("cible", choices=CIBLES)
    chargement = sous.add_parser("charger", help="charger la zone brute dans BigQuery")
    chargement.add_argument(
        "--depuis",
        type=date.fromisoformat,
        default=None,
        help="date de début (AAAA-MM-JJ) ; par défaut les 3 derniers jours",
    )
    args = parser.parse_args(argv)

    configurer_logs()
    config = Config.depuis_env()
    if args.commande == "charger":
        depuis = args.depuis or (datetime.now(UTC).date() - timedelta(days=3))
        return charger(config, depuis)
    return collecter(args.cible, config)


if __name__ == "__main__":
    sys.exit(main())
