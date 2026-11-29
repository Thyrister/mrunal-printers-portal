"""The catalogue of permissions and what each role gets out of the box.

Admins (and the super admin) always hold every permission; they are not stored
and cannot be edited, so nobody can lock themselves out. The manager and
operator permissions are the defaults below, and an admin can change them in
Settings. Changes are stored as per-role overrides (``role_permissions``), so
a permission added later simply starts from its default.

Settings and user management are admin-only and not part of the catalogue.
"""
from dataclasses import dataclass

ADMIN_ROLES: frozenset[str] = frozenset({"super_admin", "admin"})
EDITABLE_ROLES: tuple[str, ...] = ("manager", "operator")


@dataclass(frozen=True)
class Permission:
    key: str
    label: str
    group: str
    description: str


PERMISSIONS: tuple[Permission, ...] = (
    Permission("dashboard.view", "View the dashboard", "Dashboard",
               "Open the dashboard page and its charts. Money figures on it also need Financials: view."),
    Permission("customers.view", "View customers", "Sales", "See the customer list and details."),
    Permission("customers.manage", "Add and edit customers", "Sales", "Create customers and change their details."),
    Permission("orders.view", "View orders", "Sales", "See sales and purchase orders (without money unless Financials: view is on)."),
    Permission("orders.manage", "Create and edit orders", "Sales",
               "Create and edit orders, confirm them, mark purchase orders received or completed, share tracking links."),
    Permission("suppliers.view", "View suppliers", "Purchasing", "See the supplier list and details."),
    Permission("suppliers.manage", "Add and edit suppliers", "Purchasing", "Create suppliers and change their details."),
    Permission("jobs.view_all", "See every job card", "Production",
               "Without this a user sees only the job cards waiting at their assigned production stages."),
    Permission("jobs.manage", "Manage job cards", "Production",
               "Create job cards, edit every section and change a job card's overall status. "
               "Without this a user edits only their own stage's section."),
    Permission("inventory.view", "View inventory", "Inventory", "See stock levels, movements and purchases."),
    Permission("inventory.manage", "Manage inventory", "Inventory", "Add items, record purchases and adjust stock."),
    Permission("financials.view", "View financials", "Finance",
               "See money: order values, rates, taxes, payments, stock costs and the dashboard's revenue figures."),
    Permission("financials.manage", "Edit financials", "Finance",
               "Set prices, rates and tax on orders, record payments to suppliers and enter stock costs."),
    Permission("billing.view", "View billing and invoices", "Finance", "Open the Billing page and download invoices."),
    Permission("billing.manage", "Issue invoices", "Finance", "Issue invoices from sales orders."),
    Permission("costing.use", "Use the cost calculator", "Tools", "Open and use the cost calculator and its rates."),
    Permission("logs.view", "View activity logs", "Tools", "Read the audit trail of who changed what."),
    Permission("reports.view", "View work reports", "Tools",
               "See what each person worked on per day, week, month or quarter: stages, sheets, wastage and materials."),
    Permission("records.cancel", "Cancel and delete records", "Tools",
               "Cancel orders, jobs and invoices, remove payments, delete customers and suppliers."),
)

KEYS: frozenset[str] = frozenset(p.key for p in PERMISSIONS)

# A permission that cannot work without another one. Granting the first grants
# the second, and revoking the second revokes the first.
IMPLIES: dict[str, str] = {
    "customers.manage": "customers.view",
    "suppliers.manage": "suppliers.view",
    "orders.manage": "orders.view",
    "jobs.manage": "jobs.view_all",
    "inventory.manage": "inventory.view",
    "financials.manage": "financials.view",
    "billing.view": "financials.view",
    "billing.manage": "billing.view",
}

DEFAULTS: dict[str, frozenset[str]] = {
    # Everything operational, but no money, no dashboard and no admin tools.
    "manager": frozenset({
        "customers.view", "customers.manage",
        "orders.view", "orders.manage",
        "suppliers.view", "suppliers.manage",
        "jobs.view_all", "jobs.manage",
        "inventory.view", "inventory.manage",
    }),
    # Only the job cards at their assigned stages.
    "operator": frozenset(),
}


def normalise(granted: set[str] | frozenset[str]) -> frozenset[str]:
    """Drop unknown keys and add whatever the chosen permissions depend on."""
    result = {k for k in granted if k in KEYS}
    changed = True
    while changed:
        changed = False
        for perm, needs in IMPLIES.items():
            if perm in result and needs not in result:
                result.add(needs)
                changed = True
    return frozenset(result)


def effective(role: str, overrides: dict[str, bool]) -> frozenset[str]:
    """What a role may do: its defaults with the stored overrides applied.

    A dependency is settled in favour of the explicit choice: a permission whose
    prerequisite was switched off is dropped, otherwise the prerequisite is added.
    """
    if role in ADMIN_ROLES:
        return KEYS
    granted = set(DEFAULTS.get(role, frozenset()))
    revoked: set[str] = set()
    for key, allowed in overrides.items():
        if key not in KEYS:
            continue
        if allowed:
            granted.add(key)
        else:
            granted.discard(key)
            revoked.add(key)
    changed = True
    while changed:
        changed = False
        for perm, needs in IMPLIES.items():
            if perm not in granted:
                continue
            if needs in revoked:
                granted.discard(perm)
                changed = True
            elif needs not in granted:
                granted.add(needs)
                changed = True
    return frozenset(granted)
