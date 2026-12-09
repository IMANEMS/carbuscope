-- Dimension temps : un jour par ligne, avec le jour de la semaine et les jours fériés.
with jours as (
    select jour
    from unnest(generate_date_array(date '2025-01-01', date_add(current_date('Europe/Paris'), interval 1 year))) as jour
)

select
    jours.jour as date_jour,
    extract(year from jours.jour) as annee,
    extract(month from jours.jour) as mois,
    format_date('%Y-%m', jours.jour) as annee_mois,
    mod(extract(dayofweek from jours.jour) + 5, 7) + 1 as num_jour_semaine,  -- 1 = lundi
    ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'][
        offset(mod(extract(dayofweek from jours.jour) + 5, 7))
    ] as nom_jour,
    extract(dayofweek from jours.jour) in (1, 7) as est_week_end,
    feries.date_ferie is not null as est_ferie,
    feries.libelle as libelle_ferie
from jours
left join {{ ref('stg_jours_feries') }} as feries
    on feries.date_ferie = jours.jour
