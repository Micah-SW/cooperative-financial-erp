"""
Contribution Schedule & Arrears Monitoring Engine.

Provides automated generation of the 12-month contribution cycle calendar
and strict UBR-2 informational arrears calculation across aging buckets.
"""

import calendar
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit_event
from app.core.exceptions import NotFoundException, ValidationError
from app.models.contribution import Contribution
from app.models.contribution_schedule import ContributionSchedule
from app.models.member import Member
from app.schemas.capability_expansion import (
    ArrearsBucket,
    ArrearsSummaryResponse,
    MemberArrearsResponse,
)


class ArrearsService:
    """Service for managing contribution schedules and calculating member arrears."""

    async def generate_fiscal_year_schedules(
        self, db: AsyncSession, fiscal_year: int, created_by: uuid.UUID
    ) -> list[ContributionSchedule]:
        """Generate 12 monthly contribution schedules for a specified fiscal year."""
        if fiscal_year < 2000 or fiscal_year > 2100:
            raise ValidationError("Fiscal year must be between 2000 and 2100.")

        from app.services.controls import rules, lock
        await lock(db,exclusive=True)
        policy = await rules(db)
        created_schedules: list[ContributionSchedule] = []
        month_names = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"
        ]

        for month_idx in range(1, 13):
            # Check if cycle already exists
            stmt = select(ContributionSchedule).where(
                ContributionSchedule.fiscal_year == fiscal_year,
                ContributionSchedule.cycle_index == month_idx,
            )
            existing = (await db.execute(stmt)).scalar_one_or_none()
            if existing:
                created_schedules.append(existing)
                continue

            last_day = calendar.monthrange(fiscal_year, month_idx)[1]
            start_date = date(fiscal_year, month_idx, 1)
            end_date = date(fiscal_year, month_idx, last_day)
            due_date = date(fiscal_year, month_idx, min(policy.due_day, last_day))

            schedule = ContributionSchedule(
                id=uuid.uuid4(),
                fiscal_year=fiscal_year,
                cycle_index=month_idx,
                cycle_label=f"{month_names[month_idx - 1]} {fiscal_year}",
                period_start_date=start_date,
                period_end_date=end_date,
                due_date=due_date,
                grace_period_days=policy.grace_days,
                equity_amount=policy.refundable,
                operating_amount=policy.operating,
                total_amount=policy.refundable + policy.operating,
                is_active=True,
                created_by=created_by,
                created_at=datetime.now(UTC),
            )
            db.add(schedule)
            created_schedules.append(schedule)

        await db.flush()
        await log_audit_event(
            db,
            user_id=created_by,
            action="CREATE",
            entity_type="ContributionSchedule",
            entity_id=None,
            new_values={"fiscal_year": fiscal_year, "cycles_created": len(created_schedules)},
        )
        return created_schedules

    async def calculate_member_arrears(
        self, db: AsyncSession, member_id: uuid.UUID, as_of_date: date | None = None
    ) -> MemberArrearsResponse:
        """
        Calculate outstanding contribution obligations across standard aging buckets.

        STRICT UBR-2 QUARANTINE:
          - This report is purely informational and diagnostic.
          - Software MUST NOT automatically assess penalties, late fees, interest,
            or initiate member suspension based on this calculation.
        """
        ref_date = as_of_date or date.today()

        stmt_member = select(Member).where(Member.id == member_id)
        member = (await db.execute(stmt_member)).scalar_one_or_none()
        if not member:
            raise NotFoundException("Member not found.")

        # If member is not active (or exited), zero current arrears obligations
        if member.status.value != "ACTIVE" if hasattr(member.status, "value") else str(member.status) != "ACTIVE":
            return MemberArrearsResponse(
                member_id=member.id,
                member_number=member.member_number,
                full_name=member.full_name,
                total_arrears=Decimal("0.00"),
                overdue_cycles_count=0,
                aging_buckets=ArrearsBucket(
                    current_due=Decimal("0.00"),
                    days_31_60=Decimal("0.00"),
                    days_61_90=Decimal("0.00"),
                    days_90_plus=Decimal("0.00"),
                ),
                is_quarantined_informational=True,
                notes="Member status is not ACTIVE; no recurring obligations computed.",
            )

        # Retrieve all schedules due on or before ref_date, but after member date_joined
        sched_stmt = (
            select(ContributionSchedule)
            .where(
                ContributionSchedule.is_active == True,
                ContributionSchedule.due_date <= ref_date,
                ContributionSchedule.due_date >= member.date_joined,
            )
            .order_by(ContributionSchedule.due_date.asc())
        )
        schedules = (await db.execute(sched_stmt)).scalars().all()

        # Retrieve total verified contributions recorded for member
        contrib_stmt = (
            select(Contribution)
            .where(
                Contribution.member_id == member.id,
                Contribution.status == "VERIFIED",
                Contribution.contribution_date <= ref_date,
            )
            .order_by(Contribution.contribution_date.asc())
        )
        contributions = (await db.execute(contrib_stmt)).scalars().all()
        total_paid = sum((c.total_amount for c in contributions), Decimal("0.00"))

        # Watermark matching: allocate total_paid across chronological schedules
        remaining_payment = total_paid
        bucket_current = Decimal("0.00")
        bucket_31_60 = Decimal("0.00")
        bucket_61_90 = Decimal("0.00")
        bucket_90_plus = Decimal("0.00")
        unpaid_cycles_count = 0

        for sched in schedules:
            due_amount = sched.total_amount
            if remaining_payment >= due_amount:
                remaining_payment -= due_amount
            else:
                unpaid_amount = due_amount - remaining_payment
                remaining_payment = Decimal("0.00")
                unpaid_cycles_count += 1

                days_past_due = (ref_date - sched.due_date).days
                if days_past_due <= 30:
                    bucket_current += unpaid_amount
                elif days_past_due <= 60:
                    bucket_31_60 += unpaid_amount
                elif days_past_due <= 90:
                    bucket_61_90 += unpaid_amount
                else:
                    bucket_90_plus += unpaid_amount

        total_arrears = bucket_current + bucket_31_60 + bucket_61_90 + bucket_90_plus

        return MemberArrearsResponse(
            member_id=member.id,
            member_number=member.member_number,
            full_name=member.full_name,
            total_arrears=total_arrears,
            overdue_cycles_count=unpaid_cycles_count,
            aging_buckets=ArrearsBucket(
                current_due=bucket_current,
                days_31_60=bucket_31_60,
                days_61_90=bucket_61_90,
                days_90_plus=bucket_90_plus,
            ),
            is_quarantined_informational=True,
            notes="Informational arrears calculation per UBR-2; zero penalties or interest accrued.",
        )

    async def calculate_all_members_arrears_summary(
        self, db: AsyncSession, as_of_date: date | None = None
    ) -> ArrearsSummaryResponse:
        """Generate cooperative-wide arrears aging matrix across all active members."""
        ref_date = as_of_date or date.today()

        members_stmt = select(Member.id).where(Member.status == "ACTIVE").order_by(Member.member_number.asc())
        member_ids = (await db.execute(members_stmt)).scalars().all()

        details: list[MemberArrearsResponse] = []
        total_members_in_arrears = 0
        total_arrears_sum = Decimal("0.00")
        aging_summary = {
            "current_due": Decimal("0.00"),
            "days_31_60": Decimal("0.00"),
            "days_61_90": Decimal("0.00"),
            "days_90_plus": Decimal("0.00"),
        }

        for m_id in member_ids:
            res = await self.calculate_member_arrears(db, m_id, ref_date)
            details.append(res)
            if res.total_arrears > 0:
                total_members_in_arrears += 1
                total_arrears_sum += res.total_arrears
                aging_summary["current_due"] += res.aging_buckets.current_due
                aging_summary["days_31_60"] += res.aging_buckets.days_31_60
                aging_summary["days_61_90"] += res.aging_buckets.days_61_90
                aging_summary["days_90_plus"] += res.aging_buckets.days_90_plus

        return ArrearsSummaryResponse(
            as_of_date=ref_date,
            total_members_in_arrears=total_members_in_arrears,
            total_arrears_amount=total_arrears_sum,
            aging_summary=aging_summary,
            member_details=details,
        )


arrears_service = ArrearsService()
