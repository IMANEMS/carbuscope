{#
  Q6 – Combien va nous coûter le carburant ce mois-ci, comparé au mois dernier ?
  Définition : prix moyen mensuel du gazole en Île-de-France × consommation de la flotte
  (variable conso_mensuelle_litres, 9 000 L par défaut), et écart avec le mois précédent.
#}
with mensuel as (
    select temps.annee_mois, avg(jour.prix_eur_litre) as prix_moyen_gazole
    from {{ ref('prix_journalier') }} as jour
    join {{ ref('dim_station') }} as station
        on station.station_id = jour.station_id and station.est_version_courante
    join {{ ref('dim_temps') }} as temps on temps.date_jour = jour.date_jour
    where jour.code_produit = 'GAZOLE' and jour.prix_recent and station.est_ile_de_france
    group by temps.annee_mois
)

select
    annee_mois,
    prix_moyen_gazole,
    {{ var('conso_mensuelle_litres') }} as litres_par_mois,
    prix_moyen_gazole * {{ var('conso_mensuelle_litres') }} as cout_estime_eur,
    prix_moyen_gazole * {{ var('conso_mensuelle_litres') }}
        - lag(prix_moyen_gazole * {{ var('conso_mensuelle_litres') }})
            over (order by annee_mois) as ecart_mois_precedent_eur
from mensuel
