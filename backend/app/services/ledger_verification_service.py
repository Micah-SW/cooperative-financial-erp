"""
Ledger Verification & Financial Reconciliation Service.

Responsibility:
    - Independent verification of double-entry accounting invariants (NIST SP 800-92 / SOX 404 / OWASP)
    - Journal entry header-line equilibrium (sum(Dr) == sum(Cr) on every entry)
    - Trial Balance equilibrium across chart of accounts (Assets + Expenses == Liabilities + Equity + Revenue)
    - Reconciliation of Account 3010 (Member Share Capital Equity) against active share registry in coop.shares
    - Cryptographic audit trail chain continuity check
    - Automated post-restoration disaster recovery drill validation
"""

import logging
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import verify_audit_log_integrity
from app.models.ledger import JournalEntry, JournalLine
from app.services.ledger_service import ledger_service

logger = logging.getLogger("coop_ledger_verification")


class LedgerVerificationService:
    """Automated double-entry equilibrium and ledger reconciliation service."""

    async def verify_ledger_integrity(self, db: AsyncSession) -> dict[str, Any]:
        """
        Perform an exhaustive, automated financial reconciliation drill.

        Returns:
            dict containing overall status (PASS/FAIL), individual check statuses,
            measured totals, variance amounts, and diagnostic details.
        """
        checks: dict[str, Any] = {}
        errors: list[str] = []

        # ---------------------------------------------------------------------
        # Check 1: Journal Entry Header-Line Equilibrium
        # Every entry must have >= 2 lines and sum(debits) == sum(credits) > 0
        # ---------------------------------------------------------------------
        unbalanced_query = (
            select(
                JournalEntry.id,
                JournalEntry.idempotency_key,
                func.count(JournalLine.id).label("line_count"),
                func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")).label("total_debits"),
                func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")).label("total_credits"),
            )
            .outerjoin(JournalLine, JournalEntry.id == JournalLine.journal_entry_id)
            .group_by(JournalEntry.id, JournalEntry.idempotency_key)
            .having(
                (func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")) != func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")))
                | (func.count(JournalLine.id) < 2)
            )
        )
        unbalanced_res = await db.execute(unbalanced_query)
        unbalanced_entries = unbalanced_res.fetchall()

        if unbalanced_entries:
            for row in unbalanced_entries:
                entry_ref = row.idempotency_key or str(row.id)
                errors.append(
                    f"Unbalanced entry {entry_ref} (id={row.id}): "
                    f"lines={row.line_count}, debits={row.total_debits}, credits={row.total_credits}"
                )
            checks["journal_equilibrium"] = {
                "status": "FAIL",
                "unbalanced_count": len(unbalanced_entries),
                "entries": [str(r.id) for r in unbalanced_entries],
            }
        else:
            checks["journal_equilibrium"] = {
                "status": "PASS",
                "unbalanced_count": 0,
            }

        # ---------------------------------------------------------------------
        # Check 2: Total General Ledger Debit / Credit Equilibrium
        # ---------------------------------------------------------------------
        total_dr_cr_query = select(
            func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")).label("total_debits"),
            func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")).label("total_credits"),
        )
        total_res = await db.execute(total_dr_cr_query)
        row_totals = total_res.first()
        total_debits = row_totals.total_debits if row_totals else Decimal("0.00")
        total_credits = row_totals.total_credits if row_totals else Decimal("0.00")
        gl_variance = total_debits - total_credits

        if gl_variance != Decimal("0.00"):
            errors.append(
                f"General Ledger Trial Balance Out of Equilibrium: Debits={total_debits}, "
                f"Credits={total_credits}, Variance={gl_variance}"
            )
            checks["trial_balance_equilibrium"] = {
                "status": "FAIL",
                "total_debits": str(total_debits),
                "total_credits": str(total_credits),
                "variance": str(gl_variance),
            }
        else:
            checks["trial_balance_equilibrium"] = {
                "status": "PASS",
                "total_debits": str(total_debits),
                "total_credits": str(total_credits),
                "variance": "0.00",
            }

        # ---------------------------------------------------------------------
        # Check 3: Share Capital Ledger Account 3010 vs Member Share Registry
        # ---------------------------------------------------------------------
        try:
            recon = await ledger_service.reconcile_share_capital(db)
            if not recon.is_reconciled:
                errors.append(
                    f"Share Capital Discrepancy: Registry total={recon.registry_total}, "
                    f"Account 3010 ledger total={recon.ledger_balance}, Variance={recon.variance}"
                )
                checks["share_capital_reconciliation"] = {
                    "status": "FAIL",
                    "registry_shares": str(recon.registry_total),
                    "ledger_account_3010": str(recon.ledger_balance),
                    "variance": str(recon.variance),
                }
            else:
                checks["share_capital_reconciliation"] = {
                    "status": "PASS",
                    "registry_shares": str(recon.registry_total),
                    "ledger_account_3010": str(recon.ledger_balance),
                    "variance": "0.00",
                }
        except Exception as e:  # noqa: BLE001
            errors.append(f"Share Capital Reconciliation Error: {e}")
            checks["share_capital_reconciliation"] = {
                "status": "FAIL",
                "error": str(e),
            }

        # ---------------------------------------------------------------------
        # Check 4: Cryptographic Audit Trail Hash Chaining Integrity
        # ---------------------------------------------------------------------
        audit_res = await verify_audit_log_integrity(db)
        if not audit_res["verified"]:
            errors.extend([f"Audit trail: {e}" for e in audit_res["errors"]])
            checks["audit_trail_integrity"] = {
                "status": "FAIL",
                "total_records": audit_res["total_records"],
                "errors": audit_res["errors"],
            }
        else:
            checks["audit_trail_integrity"] = {
                "status": "PASS",
                "total_records": audit_res["total_records"],
                "checkpoints_verified": audit_res["checkpoints_verified"],
            }

        # ---------------------------------------------------------------------
        # Overall Verdict
        # ---------------------------------------------------------------------
        overall_status = "PASS" if len(errors) == 0 else "FAIL"

        return {
            "status": overall_status,
            "checks": checks,
            "errors": errors,
        }


ledger_verification_service = LedgerVerificationService()
