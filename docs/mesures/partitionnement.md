# Mesure de l'optimisation : partitionnement de `fait_prix`

**But** : montrer que le partitionnement par jour réduit les données lues (compétence 8).

## Méthode

On compare la même requête (prix moyen du gazole sur 7 jours) sur :
- `metier.fait_prix` : partitionnée par `date_prix`, regroupée par `code_produit, station_id` ;
- `metier.fait_prix_sans_partition` : une copie sans partition ni regroupement.

Dans Cloud Shell :

```bash
# 1. Créer la copie sans partition (une seule fois)
bq query --use_legacy_sql=false \
  'CREATE OR REPLACE TABLE metier.fait_prix_sans_partition AS SELECT * FROM metier.fait_prix'

# 2. Mesurer les octets lus SANS lancer la requête (--dry_run, gratuit)
REQ="SELECT AVG(prix_eur_litre) FROM metier.TABLE
     WHERE date_prix >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY) AND code_produit = 'GAZOLE'"
bq query --use_legacy_sql=false --dry_run "${REQ/TABLE/fait_prix_sans_partition}"
bq query --use_legacy_sql=false --dry_run "${REQ/TABLE/fait_prix}"
```

## Résultats

| Date de mesure | Table | Octets lus | Durée |
|---|---|---|---|
| _à remplir_ | sans partition | | |
| _à remplir_ | avec partition + clustering | | |

> Plus l'historique grandit, plus l'écart augmente : la table sans partition est lue en entier,
> la table partitionnée ne lit que les 7 jours demandés. Refaire la mesure avant la soutenance.
