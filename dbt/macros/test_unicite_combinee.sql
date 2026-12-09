{# Test générique : la combinaison de colonnes doit être unique (le « grain » de la table). #}
{% test unicite_combinee(model, colonnes) %}
select {{ colonnes | join(', ') }}, count(*) as nb
from {{ model }}
group by {{ colonnes | join(', ') }}
having count(*) > 1
{% endtest %}
