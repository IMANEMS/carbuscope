"""Stockage des fichiers : dans Google Cloud Storage, ou dans un dossier local pour les tests.

Convention de nommage de la zone brute :
    <source>/date=<AAAA-MM-JJ>/<lot_id>.<extension>
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol


def chemin_brut(source: str, lot_id: str, horodatage: datetime, extension: str) -> str:
    return f"{source}/date={horodatage:%Y-%m-%d}/{lot_id}.{extension}"


class Stockage(Protocol):
    def ecrire(
        self, chemin: str, contenu: bytes, content_type: str, metadonnees: dict[str, str]
    ) -> str: ...

    def lire(self, chemin: str) -> bytes | None: ...

    def lister(self, prefixe: str) -> list[str]: ...

    def deplacer(self, source: str, destination: str) -> None: ...


class StockageLocal:
    """Un dossier sur le disque, qui imite un bucket (utilisé pour les tests)."""

    def __init__(self, racine: str | Path) -> None:
        self.racine = Path(racine)

    def ecrire(
        self, chemin: str, contenu: bytes, content_type: str, metadonnees: dict[str, str]
    ) -> str:
        fichier = self.racine / chemin
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_bytes(contenu)
        return str(fichier)

    def lire(self, chemin: str) -> bytes | None:
        fichier = self.racine / chemin
        return fichier.read_bytes() if fichier.is_file() else None

    def lister(self, prefixe: str) -> list[str]:
        if not self.racine.exists():
            return []
        return sorted(
            p.relative_to(self.racine).as_posix()
            for p in self.racine.rglob("*")
            if p.is_file() and p.relative_to(self.racine).as_posix().startswith(prefixe)
        )

    def deplacer(self, source: str, destination: str) -> None:
        cible = self.racine / destination
        cible.parent.mkdir(parents=True, exist_ok=True)
        (self.racine / source).rename(cible)


class StockageGCS:
    """Un bucket Google Cloud Storage (chiffré par défaut, accès contrôlé par IAM)."""

    def __init__(self, nom_bucket: str, client=None) -> None:
        from google.cloud import storage

        self.client = client or storage.Client()
        self.bucket = self.client.bucket(nom_bucket)

    def ecrire(
        self, chemin: str, contenu: bytes, content_type: str, metadonnees: dict[str, str]
    ) -> str:
        blob = self.bucket.blob(chemin)
        blob.metadata = metadonnees
        # if_generation_match=0 : on refuse d'écraser un fichier brut existant.
        blob.upload_from_string(contenu, content_type=content_type, if_generation_match=0)
        return f"gs://{self.bucket.name}/{chemin}"

    def lire(self, chemin: str) -> bytes | None:
        blob = self.bucket.blob(chemin)
        return blob.download_as_bytes() if blob.exists() else None

    def lister(self, prefixe: str) -> list[str]:
        return sorted(b.name for b in self.client.list_blobs(self.bucket, prefix=prefixe))

    def deplacer(self, source: str, destination: str) -> None:
        blob = self.bucket.blob(source)
        self.bucket.copy_blob(blob, self.bucket, destination)
        blob.delete()
