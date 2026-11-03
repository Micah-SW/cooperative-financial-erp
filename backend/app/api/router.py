"""
Top-Level API Router Aggregation.

Responsibility:
    - Aggregate version 1 API routers for inclusion in FastAPI application
"""

from fastapi import APIRouter

from app.api.v1 import (
    audit_logs,
    auth,
    bank,
    config,
    contributions,
    expenses,
    funds,
    health,
    members,
    projects,
    properties,
    reports,
    settlements,
    transactions,
    users,
)

api_router = APIRouter()

api_router.include_router(health.router, prefix="/health", tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(config.router, prefix="/config", tags=["Configuration"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(members.router, prefix="/members", tags=["Members"])
api_router.include_router(settlements.router, prefix="/settlements", tags=["Settlements"])
api_router.include_router(transactions.router, prefix="/transactions", tags=["Transactions"])
api_router.include_router(audit_logs.router, prefix="/audit-logs", tags=["Audit"])

# Milestone 3 Operational Workflows & Reporting
api_router.include_router(contributions.router, prefix="/contributions", tags=["Contributions"])
api_router.include_router(bank.router, prefix="/bank", tags=["Bank"])
api_router.include_router(properties.router, prefix="/properties", tags=["Properties"])
api_router.include_router(projects.router, prefix="/projects", tags=["Projects"])
api_router.include_router(funds.router, prefix="/funds", tags=["Funds"])
api_router.include_router(expenses.router, prefix="/expenses", tags=["Expenses"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reports"])
