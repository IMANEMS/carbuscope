{#
  Q4 – Quel jour de la semaine le gazole est-il le moins cher ?
  Définition : prix moyen du gazole en Île-de-France pour chaque jour de la semaine,
  sur les 4 dernières semaines, jours fériés exclus.
#}
select
    temps.num_jour_semaine,
    temps.nom_jour,
    avg(jour.prix_eur_litre) as prix_moyen_gazole,
    count(distinct jour.date_jour) as nb_jours
from {{ ref('prix_journalier') }} as jour
join {{ ref('dim_station') }} as station
    on station.station_id = jour.station_id and station.est_version_courante
join {{ ref('dim_temps') }} as temps on temps.date_jour = jour.date_jour
where jour.code_produit = 'GAZOLE'
    and jour.prix_recent
    and station.est_ile_de_france
    and not temps.est_ferie
    and jour.date_jour > date_sub(current_date('Europe/Paris'), interval 28 day)
group by 1, 2
