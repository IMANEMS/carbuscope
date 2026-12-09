"""Logs au format JSON, une ligne par événement.

Cloud Logging lit directement ce format : le champ « severity » donne le niveau,
et les autres champs (source, lot_id...) deviennent filtrables.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

_CHAMPS_STANDARD = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message"}


class FormatJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ligne = {
            "horodatage": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        for cle, valeur in record.__dict__.items():
            if cle not in _CHAMPS_STANDARD and not cle.startswith("_"):
                ligne[cle] = valeur
        if record.exc_info:
            ligne["exception"] = self.formatException(record.exc_info)
        return json.dumps(ligne, ensure_ascii=False, default=str)


def configurer_logs(niveau: int = logging.INFO) -> None:
    gestionnaire = logging.StreamHandler(sys.stdout)
    gestionnaire.setFormatter(FormatJson())
    racine = logging.getLogger()
    racine.handlers[:] = [gestionnaire]
    racine.setLevel(niveau)
