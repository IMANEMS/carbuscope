-- Taux de change BCE : combien d'euros pour 1 dollar, un par jour ouvré.
select
    safe.parse_date('%Y-%m-%d', date) as date_taux,
    safe_cast(taux as float64) as eur_pour_1_usd,
    lot_id,
    collecte_utc
from {{ source('brut', 'taux_change') }}
where devise_depart = 'USD' and devise_arrivee = 'EUR'
qualify row_number() over (partition by date order by collecte_utc desc) = 1
