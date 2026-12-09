{#
  Q3 – Combien ça coûte en plus de faire le plein sur l'autoroute ?
  Définition : sur les 7 derniers jours, prix moyen par produit des stations d'autoroute
  et des autres stations (prix récents), écart en euros et en pourcentage.
#}
with prix as (
    select jour.code_produit, station.type_route, jour.prix_eur_litre
    from {{ ref('prix_journalier') }} as jour
    join {{ ref('dim_station') }} as station
        on station.station_id = jour.station_id and station.est_version_courante
    where jour.prix_recent
        and jour.date_jour > date_sub(current_date('Europe/Paris'), interval 7 day)
)

select
    code_produit,
    avg(if(type_route = 'Autoroute', prix_eur_litre, null)) as prix_moyen_autoroute,
    avg(if(type_route = 'Route', prix_eur_litre, null)) as prix_moyen_route,
    avg(if(type_route = 'Autoroute', prix_eur_litre, null))
        - avg(if(type_route = 'Route', prix_eur_litre, null)) as ecart_eur_litre,
    safe_divide(
        avg(if(type_route = 'Autoroute', prix_eur_litre, null)),
        avg(if(type_route = 'Route', prix_eur_litre, null))
    ) - 1 as ecart_pct
from prix
group by code_produit
