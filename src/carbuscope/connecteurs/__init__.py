"""Un connecteur par source."""

from carbuscope.connecteurs.base import Connecteur, ResultatLot, executer
from carbuscope.connecteurs.carburants import ConnecteurCarburants
from carbuscope.connecteurs.eia import ConnecteurEIA
from carbuscope.connecteurs.frankfurter import ConnecteurFrankfurter
from carbuscope.connecteurs.jours_feries import ConnecteurJoursFeries

__all__ = [
    "Connecteur",
    "ConnecteurCarburants",
    "ConnecteurEIA",
    "ConnecteurFrankfurter",
    "ConnecteurJoursFeries",
    "ResultatLot",
    "executer",
]
