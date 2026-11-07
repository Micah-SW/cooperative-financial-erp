"""
Advanced Financial Intelligence & General Ledger Reporting API Router.

Provides:
  - Comparative Multi-Period Reports (variance in ETB and %)
  - Direct-Method Cash Flow Statement reconciled to Account 1010
  - Restricted Fund Summary Matrix across 5 canonical funds
  - Real-time Trial Balance Equilibrium Check (sum(Dr) == sum(Cr))
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.models.user import User
from app.schemas.capability_expansion import (
    CashFlowStatementResponse,
    ComparativeReportResponse,
    FundSummaryMatrixResponse,
    TrialBalanceEquilibriumResponse,
)
from app.services.advanced_report_service import advanced_report_service

router = APIRouter()


@router.get("/comparative", response_model=ComparativeReportResponse)
async def get_comparative_report(
    period_a_start: date = Query(...),
    period_a_end: date = Query(...),
    period_b_start: date = Query(...),
    period_b_end: date = Query(...),
    period_a_label: str = Query(default="Current Period"),
    period_b_label: str = Query(default="Prior Period"),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> ComparativeReportResponse:
    """Generate comparative financial report between two distinct periods with ETB and % variances."""
    return await advanced_report_service.comparative_report(
        db,
        period_a_start=period_a_start,
        period_a_end=period_a_end,
        period_b_start=period_b_start,
        period_b_end=period_b_end,
        period_a_label=period_a_label,
        period_b_label=period_b_label,
    )


@router.get("/cash-flow", response_model=CashFlowStatementResponse)
async def get_cash_flow_statement(
    start_date: date = Query(...),
    end_date: date = Query(...),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> CashFlowStatementResponse:
    """
    Generate Direct-Method Cash Flow Statement.
    Reconciles Operating, Investing, and Financing flows to Account 1010 Bank / Cash Control.
    """
    return await advanced_report_service.cash_flow_statement(
        db,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/fund-summary", response_model=FundSummaryMatrixResponse)
async def get_fund_summary_matrix(
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = Depends(get_db),
) -> FundSummaryMatrixResponse:
    """
    Generate Restricted Fund Summary Matrix.
    Displays opening balance, movements, transfers, and general ledger reconciliation.
    """
    return await advanced_report_service.fund_summary_matrix(db, as_of_date=as_of_date)


@router.get("/equilibrium", response_model=TrialBalanceEquilibriumResponse)
async def get_trial_balance_equilibrium(
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrialBalanceEquilibriumResponse:
    """
    Perform real-time trial balance equilibrium and accounting health check.
    Verifies sum(Debits) == sum(Credits) and Assets == Liabilities + Equity + (Revenue - Expenses).
    """
    return await advanced_report_service.trial_balance_equilibrium(db, as_of_date=as_of_date)
