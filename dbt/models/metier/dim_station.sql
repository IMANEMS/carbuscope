{#
  Dimension lieu (station), historisée en SCD type 2 :
  une ligne par version, avec ses dates de validité. On ne perd jamais l'ancienne adresse,
  l'ancien type de route, etc. Une ligne spéciale « SANS_LIEU » sert aux prix sans lieu (Brent).
#}
select
    to_hex(md5(concat(station_id, '|', empreinte))) as cle_station,
    station_id,
    adresse,
    ville,
    cp,
    departement,
    est_ile_de_france,
    type_route,
    latitude,
    longitude,
    automate_24_24,
    services,
    valide_depuis,
    valide_jusqua,
    valide_jusqua is null as est_version_courante
from {{ ref('stg_stations') }}

union all

select
    'SANS_LIEU', 'SANS_LIEU', null, 'Marché mondial (Brent)', null, null, false, null,
    null, null, null, null, timestamp('2000-01-01'), null, true
