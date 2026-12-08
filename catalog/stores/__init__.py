from . import bug, firstprice

# vertical -> crawler modules. A store is only ever searched for its own verticals.
STORES_BY_VERTICAL = {
    "electronics": [firstprice, bug],
}
