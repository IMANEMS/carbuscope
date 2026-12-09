# Tableau de bord CarbuScope (application web)

Le tableau de bord est une page web servie par l'API, sur Cloud Run :
**https://carbuscope-api-733481940675.europe-west1.run.app/tableau-de-bord**

Il lit les données avec un seul appel (`/tableau-de-bord/donnees`). L'API lance les requêtes
BigQuery en parallèle et garde le résultat 5 minutes en mémoire (rapide et pas cher).
Il lit seulement les datasets `metier` et `supervision`, avec le compte « lecture-metier ».

## Les 4 onglets

| Onglet | Pour qui | Ce qu'on voit | Questions |
|---|---|---|---|
| Où faire le plein | Responsable de flotte, chaque jour | Recommandation du jour, économie par plein et par mois, carte des stations à 5 km des dépôts, classement, alertes client | Q1, alertes |
| Budget et tendances | Directeur financier, chaque mois | Budget du mois, économie possible, prix par jour (anomalies), jour le moins cher, surcoût autoroute, prix par département | Q3, Q4, Q5, Q6 |
| Pétrole et pompe | Les deux | Brent en €/L, part du pétrole dans un litre, délai de répercussion, taux de rapprochement | Q2, alerte Brent |
| Santé de la plateforme | Équipe data | Respect du SLA de fraîcheur (45 min, 95 %), âge des prix heure par heure, état des sources | Supervision |

## Recherche par ville

En haut de l'onglet « Où faire le plein », une barre de recherche : on tape une ville ou un code postal
d'Île-de-France (ex. « Le Bourget », « 93350 ») et on choisit le carburant.
La page affiche les stations à moins de 5 km du centre de la commune, de la moins chère à la plus chère,
le prix moyen de la commune et la moyenne d'Île-de-France, avec la carte.

- `/recherche/communes?q=bourg` : suggestions (sans tenir compte des accents ni des majuscules).
- `/recherche/prix?ville=Le Bourget&cp=93350&produit=GAZOLE` : prix autour de la commune
  (calcul de distance avec les fonctions géographiques de BigQuery, `ST_DWITHIN`).

Idée proposée par un camarade : utile pour les chauffeurs pendant les tournées, pas seulement près des dépôts.

## Choix de conception

- La décision d'abord : la première chose affichée est « où faire le plein aujourd'hui » et combien on économise.
- Pas d'axe tronqué : quand les écarts sont petits (prix par département, par jour), la barre montre l'écart avec le moins cher.
- Pas de graphique à deux axes : le Brent et le gazole sont montrés séparément, et la part du pétrole dans un litre est calculée.
- Quand l'historique est trop court (Q2, Q4, Q5), la page le dit et montre l'avancement, au lieu d'un graphique trompeur.
- Les couleurs d'état (vert, orange, rouge) sont toujours accompagnées d'une icône et d'un texte.
