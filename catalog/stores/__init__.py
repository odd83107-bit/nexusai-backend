from . import brimag, bug, citydeal, dynamica, electricshop, lastprice, ucp, woocommerce

# vertical -> crawlers. A store is only ever searched for its own verticals.
STORES_BY_VERTICAL = {
    "electronics": [*woocommerce.STORES, *ucp.STORES, bug, lastprice, citydeal, brimag, dynamica, electricshop],
}
