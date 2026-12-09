select
    safe.parse_date('%Y-%m-%d', date) as date_ferie,
    libelle
from {{ source('brut', 'jours_feries') }}
qualify row_number() over (partition by date order by collecte_utc desc) = 1
