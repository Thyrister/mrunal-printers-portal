"""Importing this package registers every table on Base.metadata.

`product` has no feature any more; its table is still referenced by foreign
keys on order_items and stock_adjustments, so it must stay registered.
"""
from app.models import (  # noqa: F401
    cost_calculation,
    customer,
    inventory,
    invoice,
    notification,
    order,
    order_attachment,
    print_job,
    product,
    settings,
    supplier,
    user,
    work,
)
