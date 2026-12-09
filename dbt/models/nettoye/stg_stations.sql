{#
  Stations nettoyées, avec leur historique (SCD type 2).
  La couche brute ajoute une ligne seulement quand un attribut change (empreinte différente) :
  chaque ligne est donc une « version » de la station, valable jusqu'à la version suivante.
#}
with releves as (
    select *
    from {{ source('brut', 'stations_releves') }}
    qualify row_number() over (partition by station_id, empreinte order by collecte_utc) = 1
),

typees as (
    select
        station_id,
        empreinte,
        safe_cast(latitude as float64) / 100000 as latitude,
        safe_cast(longitude as float64) / 100000 as longitude,
        cp,
        case
            when starts_with(cp, '20') then if(cp < '20200', '2A', '2B')
            when starts_with(cp, '97') then substr(cp, 1, 3)
            else substr(cp, 1, 2)
        end as departement,
        if(pop = 'A', 'Autoroute', 'Route') as type_route,
        adresse,
        initcap(ville) as ville,
        automate_24_24 = '1' as automate_24_24,
        services,
        collecte_utc as valide_depuis,
        lot_id
    from releves
)

select
    *,
    departement in ('75', '77', '78', '91', '92', '93', '94', '95') as est_ile_de_france,
    lead(valide_depuis) over (partition by station_id order by valide_depuis) as valide_jusqua
from typees
