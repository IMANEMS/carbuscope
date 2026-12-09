-- SCD2 : chaque station doit avoir exactement une version courante, sans chevauchement.
select station_id, countif(est_version_courante) as nb_courantes
from {{ ref('dim_station') }}
where station_id != 'SANS_LIEU'
group by station_id
having countif(est_version_courante) != 1
