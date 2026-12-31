"""
Top-Level API Router Aggregation.

Responsibility:
    - Aggregate version 1 API routers for inclusion in FastAPI application
"""

from app.api.v1 import executive, enterprise, field, onboarding, stages
from fastapi import APIRouter, Depends

from app.core.dependencies import require_role
from app.core.enums import UserRole

from app.api.v1 import (
    advanced_reports,
    approvals,
    audit_logs,
    auth,
    bank,
    bank_batches,
    break_glass,
    config,
    contributions,
    expenses,
    funds,
    governance,
    health,
    leases,
    maintenance,
    members,
    mfa,
    portal,
    project_phases,
    projects,
    properties,
    receipts,
    reports,
    reviews,
    schedules,
    settlements,
    transactions,
    users,
    vault,
)

api_router = APIRouter()

# Personal accounts use the portal. Individual routes can further narrow staff access.
staff = [Depends(require_role(
    UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER,
    UserRole.CASHIER, UserRole.AUDITOR, UserRole.VIEWER,
))]


api_router.include_router(health.router, prefix="/health", tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(mfa.router, prefix="/auth/mfa", tags=["MFA"])
api_router.include_router(break_glass.router, prefix="/break-glass", tags=["Break-Glass"])
api_router.include_router(config.router, dependencies=staff, prefix="/config", tags=["Configuration"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(members.router, dependencies=staff, prefix="/members", tags=["Members"])
api_router.include_router(settlements.router, dependencies=staff, prefix="/settlements", tags=["Settlements"])
api_router.include_router(transactions.router, dependencies=staff, prefix="/transactions", tags=["Transactions"])
api_router.include_router(audit_logs.router, prefix="/audit-logs", tags=["Audit"])

# Milestone 3 Operational Workflows & Reporting
api_router.include_router(contributions.router, dependencies=staff, prefix="/contributions", tags=["Contributions"])
api_router.include_router(bank.router, dependencies=staff, prefix="/bank", tags=["Bank"])
api_router.include_router(properties.router, dependencies=staff, prefix="/properties", tags=["Properties"])
api_router.include_router(project_phases.router, dependencies=staff, prefix="/projects", tags=["Project Phases & Retentions"])
api_router.include_router(projects.router, dependencies=staff, prefix="/projects", tags=["Projects"])
api_router.include_router(funds.router, dependencies=staff, prefix="/funds", tags=["Funds"])
api_router.include_router(expenses.router, dependencies=staff, prefix="/expenses", tags=["Expenses"])
api_router.include_router(reports.router, dependencies=staff, prefix="/reports", tags=["Reports"])

# Milestone 8 Capability Expansion Modules
api_router.include_router(portal.router, prefix="/portal", tags=["Member Portal"])
api_router.include_router(schedules.router, dependencies=staff, prefix="/schedules", tags=["Contribution Schedules"])
api_router.include_router(receipts.router, prefix="/receipts", tags=["Digital Receipts"])
api_router.include_router(bank_batches.router, dependencies=staff, prefix="/bank", tags=["Bank Batches & Splits"])
api_router.include_router(leases.router, dependencies=staff, prefix="/leases", tags=["Commercial Leases"])
api_router.include_router(maintenance.router, dependencies=staff, prefix="/maintenance", tags=["Maintenance"])
api_router.include_router(approvals.router, dependencies=staff, prefix="/approvals", tags=["Maker-Checker Approvals"])
api_router.include_router(governance.router, prefix="/governance", tags=["Board Governance"])
api_router.include_router(vault.router, prefix="/vault", tags=["Document Vault"])
api_router.include_router(advanced_reports.router, dependencies=staff, prefix="/reports/advanced", tags=["Advanced Reports"])

api_router.include_router(reviews.router, prefix="/reviews", tags=["Reviews"])

api_router.include_router(executive.router, prefix="/executive", tags=["Executive review"])

api_router.include_router(enterprise.router,prefix="/enterprise",tags=["Enterprise"])

api_router.include_router(stages.router,prefix="/field/stages",tags=["Operational reviews"])
api_router.include_router(field.router,prefix="/field",tags=["Field work"])

api_router.include_router(onboarding.router,prefix="/onboarding",tags=["Onboarding"])
