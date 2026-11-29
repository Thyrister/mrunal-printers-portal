# The legacy `products` table is still referenced by foreign keys on order_items
# and stock_adjustments. Nothing imports its model since the Products feature
# was removed, so register it here or SQLAlchemy cannot resolve those FKs.
from app.models import product  # noqa: F401
from app.models import invoice  # noqa: F401
