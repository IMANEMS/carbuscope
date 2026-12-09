# ADR 0001 – Choix de la plateforme cloud

- **Date** : 13/11/2026
- **Statut** : accepté
- **Auteur** : Imane MOHAMMED SEGHIR

## Le contexte

Le sujet impose de choisir une plateforme dans cette liste : Microsoft Fabric, Azure, Google BigQuery ou Snowflake.
Il me faut un stockage pour les fichiers bruts, une base NoSQL, un entrepôt SQL, un bus d'événements et de quoi faire tourner une API.

Je suis seule sur le projet. J'ai donc besoin d'une plateforme simple, avec peu de choses à gérer, et pas chère.
La plateforme doit aussi tenir jusqu'à la soutenance, avec au moins 6 semaines d'historique.

## Les options que j'ai regardées

| Option | Points forts | Points faibles |
|---|---|---|
| **Google Cloud (BigQuery)** | Offre gratuite chaque mois (10 Go stockés, 1 To de requêtes), 300 $ offerts, tout est déjà géré par Google | Il faut une carte bancaire pour s'inscrire |
| Snowflake | Très bon entrepôt SQL | L'essai gratuit dure 30 jours : il s'arrête avant la soutenance |
| Microsoft Fabric | Tout-en-un | Il faut une capacité payante, sauf si l'école fournit un accès |
| Azure (Synapse / Databricks) | Très complet | Plus de services à configurer, plus long à prendre en main seule |

## Ma décision

Je choisis **Google Cloud**, avec ces services :

| Besoin | Service |
|---|---|
| Garder les fichiers bruts | Cloud Storage |
| Base NoSQL | Firestore |
| Entrepôt SQL | BigQuery |
| API | FastAPI sur Cloud Run |
| Orchestrateur (Prefect) + Redpanda | Une petite machine virtuelle (e2-medium) |

## Pourquoi

1. **Le prix** : avec mon volume de données, BigQuery, Cloud Storage, Firestore et Cloud Run restent dans l'offre gratuite.
   Le seul vrai coût est la machine virtuelle qui fait tourner Prefect et Redpanda (environ 30 € par mois), payée par les 300 $ offerts pendant 90 jours.
2. **La simplicité** : je n'ai pas de serveurs de base de données à gérer, ce qui compte quand on est seule.
3. **Ça tient jusqu'à la soutenance**, contrairement à l'essai Snowflake.
4. **BigQuery sait découper les tables par date** (partitionnement), ce que le sujet demande.

## Les conséquences

- Je dois créer une **alerte de budget** (par exemple à 40 €) pour ne pas avoir de surprise.
- Le crédit de 300 $ s'arrête après 90 jours (mi-février 2027).
- **Plan B** si je ne veux pas payer après : utiliser la machine gratuite de Google (e2-micro) et remplacer Redpanda par Pub/Sub (gratuit jusqu'à 10 Go par mois). Si je le fais, j'écrirai une nouvelle ADR.
- Je dois aussi demander à l'école s'il existe des crédits Google Cloud pour les étudiants.
