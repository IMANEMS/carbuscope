"""Base NoSQL (Firestore) : les réponses JSON des API, interrogeables par champ."""

from __future__ import annotations

from typing import Any, Protocol


class DepotNoSQL(Protocol):
    def enregistrer(self, collection: str, identifiant: str, document: dict[str, Any]) -> None: ...


class DepotMemoire:
    """Version en mémoire, pour les tests."""

    def __init__(self) -> None:
        self.documents: dict[str, dict[str, dict[str, Any]]] = {}

    def enregistrer(self, collection: str, identifiant: str, document: dict[str, Any]) -> None:
        self.documents.setdefault(collection, {})[identifiant] = document


class DepotFirestore:
    def __init__(self, projet: str | None = None, client=None) -> None:
        from google.cloud import firestore

        self.client = client or firestore.Client(project=projet)

    def enregistrer(self, collection: str, identifiant: str, document: dict[str, Any]) -> None:
        # set() avec un identifiant fixe (le n° de lot) : rejouer ne crée pas de doublon.
        self.client.collection(collection).document(identifiant).set(document)
