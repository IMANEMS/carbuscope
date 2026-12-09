-- Le dernier prix plausible de chaque station pour chaque produit (servi par l'API).
select
    prix.station_id,
    prix.code_produit,
    produit.libelle as produit,
    prix.prix_eur_litre,
    prix.maj_utc,
    timestamp_diff(current_timestamp(), prix.maj_utc, minute) as age_minutes,
    timestamp_diff(current_timestamp(), prix.maj_utc, day) <= {{ var('age_max_jours') }}
        as prix_recent,
    station.adresse,
    station.ville,
    station.cp,
    station.departement,
    station.est_ile_de_france,
    station.type_route,
    station.latitude,
    station.longitude
from {{ ref('stg_prix_carburants') }} as prix
join {{ ref('dim_produit') }} as produit on produit.code_produit = prix.code_produit
left join {{ ref('dim_station') }} as station
    on station.station_id = prix.station_id and station.est_version_courante
where prix.prix_plausible
qualify row_number() over (
    partition by prix.station_id, prix.code_produit order by prix.maj_utc desc
) = 1
