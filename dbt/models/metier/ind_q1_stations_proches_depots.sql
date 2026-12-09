{#
  Q1 – Où est le gazole le moins cher en ce moment, près de nos deux dépôts ?
  Définition : prix courant du gazole des stations à moins de 5 km de chaque dépôt
  (distance à vol d'oiseau), prix récents uniquement, classées du moins cher au plus cher.
#}
select
    depots.code_depot,
    depots.nom as depot,
    depots.latitude as depot_latitude,
    depots.longitude as depot_longitude,
    prix.station_id,
    prix.adresse,
    prix.ville,
    prix.type_route,
    prix.latitude,
    prix.longitude,
    prix.prix_eur_litre,
    prix.maj_utc,
    round(st_distance(
        st_geogpoint(prix.longitude, prix.latitude),
        st_geogpoint(depots.longitude, depots.latitude)
    ) / 1000, 2) as distance_km,
    rank() over (partition by depots.code_depot order by prix.prix_eur_litre) as rang
from {{ ref('prix_courants') }} as prix
cross join {{ ref('depots_client') }} as depots
where prix.code_produit = 'GAZOLE'
    and prix.prix_recent
    and st_dwithin(
        st_geogpoint(prix.longitude, prix.latitude),
        st_geogpoint(depots.longitude, depots.latitude),
        {{ var('rayon_depots_km') }} * 1000
    )
