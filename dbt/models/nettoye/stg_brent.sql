-- Prix du Brent nettoyé : une ligne par jour ouvré, en dollars par baril.
select
    safe.parse_date('%Y-%m-%d', periode) as date_prix,
    safe_cast(valeur as float64) as prix_usd_baril,
    lot_id,
    collecte_utc
from {{ source('brut', 'brent') }}
where serie = 'RBRTE'
qualify row_number() over (partition by periode order by collecte_utc desc) = 1
