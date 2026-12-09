# ADR 0003 – Modèle de données de l'entrepôt

- **Date** : 08/12/2026
- **Statut** : accepté
- **Auteur** : Imane MOHAMMED SEGHIR

## Le contexte

L'entrepôt doit répondre aux 6 questions du client, garder tout l'historique (« combien coûtait X
à la date D ? »), comparer deux sources de prix qui n'ont ni le même produit, ni la même monnaie,
ni la même unité, et rester rapide et peu cher.

## Ma décision

### Trois couches (datasets BigQuery)

| Couche | Contenu | Rempli par |
|---|---|---|
| `brut` | Les réponses lues ligne par ligne, **valeurs en texte, sans correction** | `carbuscope charger` (Python, MERGE sans doublon) |
| `nettoye` | Types corrects, heure UTC, produit reconnu, prix plausible ou non, Brent en €/L | dbt |
| `metier` | Modèle en étoile, prix journaliers, indicateurs Q1 à Q6 | dbt |
| `supervision` | État des sources, SLA de fraîcheur | dbt |

### Modèle en étoile

![Modèle de données](modele-donnees.png)

- **Table de faits `fait_prix`** – **grain : un prix publié par une source, pour un produit, en un
  lieu, à un horodatage.** Pompe : station × produit × heure de mise à jour. Brent : pétrole brut × jour.
- **`dim_produit`** : la table de référence commune aux deux sources (code GAZOLE = id 1 du flux ;
  PETROLE_BRUT = série RBRTE de l'EIA ; le pétrole brut est le parent des carburants).
- **`dim_station`** (lieu) : **historisée en SCD type 2**. Une nouvelle version est créée seulement
  quand un attribut change (adresse, route/autoroute…), avec `valide_depuis` / `valide_jusqua`.
  Un prix est relié à la version de la station valable au moment de sa collecte.
- **`dim_temps`** : un jour par ligne, jour de la semaine, week-end, jours fériés.
- **`dim_source`** : les deux sources de prix, avec leur licence.

### Règles de normalisation (couche nettoyé)

| Problème | Règle |
|---|---|
| Devise | Brent en $ → € avec le taux BCE du jour (dernier taux connu sur 10 jours le week-end) |
| Unité | baril → litre : ÷ 158,987 |
| Fuseau | heure du flux (Paris, sans fuseau) → UTC |
| Coordonnées | ÷ 100 000 |
| Doublons | une seule ligne par station × produit × heure de mise à jour |
| Prix aberrants | gardés mais marqués `prix_plausible = false` (hors 0,50–5 €/L), exclus des indicateurs |

### Partitionnement

| Table | Partition | Regroupement (clustering) | Pourquoi |
|---|---|---|---|
| `brut.prix_carburants` | jour de collecte | carburant, station | le chargement et les reprises lisent par jour |
| `nettoye.stg_prix_carburants` | jour de mise à jour | produit, station | modèle incrémental |
| `metier.fait_prix` | `date_prix` | produit, station | l'API et les indicateurs filtrent presque toujours par période et produit |
| `metier.prix_journalier` | `date_jour` | produit, station | idem |

La mesure avant / après est décrite dans [`docs/mesures/partitionnement.md`](../mesures/partitionnement.md).

### Deux rôles d'accès

| Rôle | Compte | Droits |
|---|---|---|
| Ingénierie | `collecte@…` | écrit dans les buckets, Firestore et tous les datasets |
| Lecture métier | `lecture-metier@…` | **lecture seule** du dataset `metier` (API, tableau de bord) |

## Pourquoi

1. Le brut reste en texte : une erreur de nettoyage se corrige en relançant dbt, sans recollecter.
2. Le modèle suit les questions du client (produit, lieu, temps), pas la forme des fichiers sources.
3. La SCD2 garde l'historique des stations sans copier une ligne par jour.
4. Le partitionnement limite les octets lus, donc le temps et le coût.

## Les conséquences

- Si une station revient exactement à d'anciens attributs, la version n'est pas recréée
  (limite connue, acceptée : cas très rare).
- L'indicateur Q2 n'est fiable qu'après plusieurs semaines d'historique.
