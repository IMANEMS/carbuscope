"""Les erreurs propres au projet."""


class ErreurCollecte(Exception):
    """Erreur générique d'une collecte."""


class SourceIndisponible(ErreurCollecte):
    """La source ne répond pas (panne, erreur HTTP, ou interrupteur chaos sur « down »)."""


class DonneesInvalides(ErreurCollecte):
    """La source a répondu, mais la réponse n'a pas le format attendu."""
