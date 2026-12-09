-- Dimension produit : la table de référence commune aux deux sources de prix.
select
    code_produit,
    libelle,
    famille,
    id_flux_carburants,
    code_eia,
    code_parent,
    unite_origine,
    code_parent is null as est_matiere_premiere
from {{ ref('produits') }}
