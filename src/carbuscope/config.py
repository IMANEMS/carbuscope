"""Configuration lue dans les variables d'environnement (jamais de secret dans le code)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    mode: str  # "gcp" (Google Cloud) ou "local" (dossier sur l'ordinateur, pour tester)
    projet_gcp: str | None
    bucket_brut: str
    bucket_chaos: str
    dossier_local: str
    eia_api_key: str | None

    @classmethod
    def depuis_env(cls) -> Config:
        projet = os.getenv("GCP_PROJECT_ID")
        return cls(
            mode=os.getenv("CARBUSCOPE_MODE", "local"),
            projet_gcp=projet,
            bucket_brut=os.getenv("BUCKET_BRUT", f"{projet}-brut"),
            bucket_chaos=os.getenv("BUCKET_CHAOS", f"{projet}-chaos"),
            dossier_local=os.getenv("DOSSIER_LOCAL", "data"),
            eia_api_key=os.getenv("EIA_API_KEY"),
        )
