# CarbuScope – Observatoire des prix des carburants

Projet semestriel « Observatoire des prix » – Mastère Data S1 (.decode)
Réalisé par **Imane MOHAMMED SEGHIR**.

## C'est quoi ?

CarbuScope récupère automatiquement les prix des carburants de toutes les stations de France,
les compare au prix du pétrole (Brent) et aide une entreprise de livraison (Urbalivre, client fictif)
à savoir **où et quand faire le plein le moins cher**, et à **voir venir les hausses**.

## Les sources

| Source | Ce qu'elle donne | Accès |
|---|---|---|
| Prix des carburants (donnees.roulez-eco.fr) | Prix à la pompe de chaque station | Fichier ZIP/XML, sans clé |
| EIA | Prix du pétrole Brent ($ par baril) | API, clé gratuite |
| Frankfurter | Taux dollar → euro | API, sans clé |
| Jours fériés (calendrier.api.gouv.fr) | Dates des jours fériés | API, sans clé |

Un exemple de réponse de chaque source est rangé dans le dossier [`exemples/`](exemples/).

## L'architecture

![Architecture](docs/architecture.png)

1. **Récupérer** : des programmes Python vont chercher les données toutes les 15 minutes.
2. **Garder** : chaque réponse est gardée telle quelle (Cloud Storage + Firestore).
3. **Nettoyer et ranger** : conversion, suppression des doublons, calculs (BigQuery).
4. **Montrer** : tableau de bord (application web sur /tableau-de-bord) et API (FastAPI, /docs).
5. **Surveiller en direct** : alerte au client si un prix bouge anormalement (Telegram).

**Prefect** lance tout automatiquement (toutes les 15 minutes) et relance en cas d'erreur. La **supervision** vérifie les données et m'alerte en cas de panne.

Les choix sont expliqués dans les fiches de décision : [`docs/adr/`](docs/adr/).

## Organisation du dossier

```
carbuscope/
├── chaos/                 # modèle du fichier switches.json (zone chaos)
├── dbt/                   # entrepôt : couches nettoyé, métier, supervision + tests qualité
├── deploiement/           # script d'installation Google Cloud
├── docs/                  # fiche sujet, schéma, fiches de décision (ADR)
├── exemples/              # une réponse exemple par source
├── src/carbuscope/
│   ├── connecteurs/       # un connecteur par source
│   ├── chaos.py           # lecture de switches.json et des fichiers injectés
│   ├── http.py            # timeouts, réessais, limites d'appel
│   ├── journal.py         # logs JSON
│   ├── stockage.py        # zone brute (Cloud Storage)
│   ├── nosql.py           # Firestore
│   ├── chargement/        # zone brute → BigQuery (couche brut, MERGE sans doublon)
│   ├── api.py             # API FastAPI (Swagger sur /docs)
│   └── main.py            # ligne de commande
├── tests/                 # tests pytest (réponses simulées, cas d'erreur)
└── Dockerfile
```

## Installation sur son ordinateur (pour développer)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # puis mettre sa clé EIA dans .env
```

## Exécution

```bash
set -a && source .env && set +a
carbuscope collecte carburants     # prix à la pompe (fichiers dans ./data/brut)
carbuscope collecte quotidien      # EIA + Frankfurter + jours fériés
carbuscope charger                 # zone brute → BigQuery (mode gcp)
cd dbt && dbt build --profiles-dir .   # couches nettoyé et métier + tests
pytest                             # tests + couverture
ruff check . && ruff format --check .
```

## Configuration

Tout passe par des variables d'environnement (voir `.env.example`) : aucun secret dans le code.

| Variable | Rôle |
|---|---|
| `CARBUSCOPE_MODE` | `local` (dossier `./data`) ou `gcp` (Google Cloud) |
| `EIA_API_KEY` | clé de l'API EIA (dans Google Cloud : Secret Manager) |
| `GCP_PROJECT_ID` | ID du projet Google Cloud |
| `BUCKET_BRUT`, `BUCKET_CHAOS` | noms des buckets (par défaut `<projet>-brut` et `<projet>-chaos`) |

## Déploiement sur Google Cloud

Dans **Cloud Shell**, depuis le dossier du projet :

```bash
bash deploiement/installer_gcp.sh <ID_DU_PROJET>
```

Le script crée les buckets (brut et chaos), Firestore, les datasets BigQuery, le secret EIA,
un compte de service avec le minimum de droits, les collecteurs (Cloud Run Jobs) et leur
planification (Cloud Scheduler : carburants toutes les 15 min, le reste chaque jour à 17h30,
transformation toutes les heures), le compte « lecture-metier » et l'API.

## Zone chaos

Dans le bucket `<projet>-chaos` :
- `switches.json` : `"ok"`, `"down"` (source en panne) ou `"frozen"` (réponse figée), par source ;
- `<source>/` : un fichier déposé ici est traité comme une vraie réponse, puis rangé dans `<source>/traites/`.

## Avancement

- [x] Jalon 1 – Cadrage
- [x] Jalon 2 – Collecte
- [x] Jalon 3 – Entrepôt (modèle : [ADR 0003](docs/adr/0003-modele-de-donnees.md), tableau de bord : [guide](docs/tableau-de-bord.md))
- [ ] Jalon 4 – Industrialisation
- [ ] Jalon 5 – Soutenance
