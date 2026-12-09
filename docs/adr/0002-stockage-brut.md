# ADR 0002 – Stockage brut (zone brute et base NoSQL)

- **Date** : 08/12/2026
- **Statut** : accepté
- **Auteur** : Imane MOHAMMED SEGHIR

## Le contexte

Je dois garder chaque réponse des sources **telle que reçue**, pour pouvoir tout recalculer si une
transformation est fausse, et pour retrouver la réponse exacte d'un lot pendant une enquête
(jours de chaos). Le sujet demande aussi une base NoSQL où des données JSON sont interrogeables.

## Ma décision

| Besoin | Choix |
|---|---|
| Zone brute | Bucket Cloud Storage `<projet>-brut` |
| Données JSON interrogeables | Firestore, une collection par source d'API |
| Zone chaos | Bucket séparé `<projet>-chaos` |

**Convention de nommage** : `<source>/date=<AAAA-MM-JJ>/<lot_id>.<extension>`

Exemple : `carburants/date=2026-12-08/carburants_20261208T130000Z_3f9a1c2e.zip`

Le **n° de lot** (`lot_id`) contient la source, l'heure UTC de la collecte et un code aléatoire.
Il est aussi écrit dans les métadonnées du fichier, avec l'origine (`source`, `chaos` ou `frozen`),
l'URL appelée et l'empreinte SHA-256 du contenu. Chaque ligne de log porte le même `lot_id` :
à partir d'un log, on retrouve le fichier brut, et inversement.

## Pourquoi

1. **Le brut est gardé avant toute vérification.** Même une réponse fausse est conservée,
   puis signalée : on peut toujours enquêter et rejouer.
2. **Un fichier brut n'est jamais écrasé** (`if_generation_match=0`).
3. **Le découpage par date** (`date=...`) permet de relire facilement une journée.
4. **Firestore** : gratuit à mon volume, sans serveur à gérer, et on peut chercher dans les JSON
   (par exemple toutes les réponses EIA d'une date). On y met les API JSON (EIA, Frankfurter,
   jours fériés). Le flux des carburants (ZIP/XML de 12 Mo) reste seulement dans Cloud Storage.
5. **Sécurité** : buckets privés (accès public interdit), accès uniforme par IAM, chiffrement
   automatique par Google, aucune donnée personnelle. La clé EIA est dans Secret Manager,
   et elle est **masquée** dans la réponse de l'EIA (qui la recopie) avant d'être stockée.

## Planification provisoire (jalon 2)

En attendant Prefect (jalon 4), la collecte est lancée par **Cloud Scheduler** :
- `collecte-carburants` : toutes les 15 minutes ;
- `collecte-quotidienne` (EIA, Frankfurter, jours fériés) : chaque jour à 17h30, après la
  publication du taux par la BCE.

## Les conséquences

- Le volume brut grossit d'environ 96 fichiers ZIP par jour pour les carburants.
- Le chargement dans BigQuery (jalon 3) lira ces fichiers et ne gardera que les prix qui ont changé.
