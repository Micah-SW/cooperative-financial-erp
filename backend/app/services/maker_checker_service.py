"""
Maker-Checker & Tiered Approval Workflow Service.

Enforces segregation of duties, tiered monetary thresholds, dual-authorization
on high-value disbursements (> ETB 50,000), strict prohibition of self-approval
(approver != creator), and NIST SP 800-92 auditable event linkages.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import log_audit_event
from app.core.enums import AuditAction, UserRole
from app.core.exceptions import AuthorizationError, NotFoundException, ValidationError
from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.user import User
from app.schemas.capability_expansion import (
    ApprovalPolicyCreate,
    ApprovalRequestCreate,
)


class MakerCheckerService:
    """Service managing tiered approval policies, requests, and dual-authorization workflows."""

    async def seed_default_policies(self, db: AsyncSession, admin_id: uuid.UUID) -> list[ApprovalPolicy]:
        """Bootstrap canonical tiered approval policies for all transaction categories."""
        existing_stmt = select(ApprovalPolicy)
        existing = (await db.execute(existing_stmt)).scalars().all()
        if existing:
            return list(existing)

        categories = ["EXPENSE", "SETTLEMENT", "FUND_TRANSFER", "CONTRACT_MILESTONE"]
        created = []
        for cat in categories:
            # Tier 1: <= 10,000 ETB (Officer/Treasurer/Admin)
            p1 = ApprovalPolicy(
                id=uuid.uuid4(),
                transaction_category=cat,
                min_amount=Decimal("0.00"),
                max_amount=Decimal("10000.00"),
                required_role_level_1="OFFICER",
                required_role_level_2=None,
                requires_dual_approval=False,
                is_active=True,
                created_by=admin_id,
            )
            # Tier 2: 10,000.01 - 50,000 ETB (Treasurer/Admin)
            p2 = ApprovalPolicy(
                id=uuid.uuid4(),
                transaction_category=cat,
                min_amount=Decimal("10000.01"),
                max_amount=Decimal("50000.00"),
                required_role_level_1="TREASURER",
                required_role_level_2=None,
                requires_dual_approval=False,
                is_active=True,
                created_by=admin_id,
            )
            # Tier 3: > 50,000 ETB (Dual: L1 Treasurer, L2 Admin)
            p3 = ApprovalPolicy(
                id=uuid.uuid4(),
                transaction_category=cat,
                min_amount=Decimal("50000.01"),
                max_amount=None,
                required_role_level_1="TREASURER",
                required_role_level_2="ADMIN",
                requires_dual_approval=True,
                is_active=True,
                created_by=admin_id,
            )
            db.add_all([p1, p2, p3])
            created.extend([p1, p2, p3])

        await db.flush()
        return created

    async def create_policy(
        self, db: AsyncSession, policy_in: ApprovalPolicyCreate, user_id: uuid.UUID
    ) -> ApprovalPolicy:
        """Create a new custom approval policy."""
        if policy_in.max_amount is not None and policy_in.max_amount <= policy_in.min_amount:
            raise ValidationError("max_amount must be greater than min_amount.")

        if policy_in.requires_dual_approval and not policy_in.required_role_level_2:
            raise ValidationError("Dual approval policy requires required_role_level_2.")

        policy = ApprovalPolicy(
            id=uuid.uuid4(),
            transaction_category=policy_in.transaction_category,
            min_amount=policy_in.min_amount,
            max_amount=policy_in.max_amount,
            required_role_level_1=policy_in.required_role_level_1,
            required_role_level_2=policy_in.required_role_level_2,
            requires_dual_approval=policy_in.requires_dual_approval,
            is_active=True,
            created_by=user_id,
        )
        db.add(policy)
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="APPROVAL_POLICY",
            entity_id=policy.id,
            after_state={
                "category": policy.transaction_category,
                "min": str(policy.min_amount),
                "max": str(policy.max_amount) if policy.max_amount else None,
                "dual": policy.requires_dual_approval,
            },
        )
        return policy

    async def list_policies(
        self, db: AsyncSession, category: str | None = None, is_active: bool = True
    ) -> list[ApprovalPolicy]:
        """List active approval policies."""
        stmt = select(ApprovalPolicy).where(ApprovalPolicy.is_active == is_active)
        if category:
            stmt = stmt.where(ApprovalPolicy.transaction_category == category)
        stmt = stmt.order_by(ApprovalPolicy.transaction_category, ApprovalPolicy.min_amount)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def match_policy(
        self, db: AsyncSession, category: str, amount: Decimal
    ) -> ApprovalPolicy:
        """Find the matching active approval policy for a transaction category and amount."""
        stmt = (
            select(ApprovalPolicy)
            .where(
                ApprovalPolicy.transaction_category == category,
                ApprovalPolicy.is_active.is_(True),
                ApprovalPolicy.min_amount <= amount,
            )
            .order_by(ApprovalPolicy.min_amount.desc())
        )
        candidates = (await db.execute(stmt)).scalars().all()
        for cand in candidates:
            if cand.max_amount is None or amount <= cand.max_amount:
                return cand

        # Fallback: find any policy for this category
        fallback_stmt = (
            select(ApprovalPolicy)
            .where(ApprovalPolicy.transaction_category == category, ApprovalPolicy.is_active.is_(True))
            .order_by(ApprovalPolicy.min_amount.asc())
        )
        fallback = (await db.execute(fallback_stmt)).scalars().first()
        if fallback:
            return fallback

        raise NotFoundException(f"No active approval policy found for category '{category}' and amount {amount}.")

    async def create_request(
        self, db: AsyncSession, request_in: ApprovalRequestCreate, user_id: uuid.UUID
    ) -> ApprovalRequest:
        """Submit a new Maker-Checker authorization request."""
        policy = await self.match_policy(db, request_in.category, request_in.amount)

        request = ApprovalRequest(
            id=uuid.uuid4(),
            entity_type=request_in.entity_type,
            entity_id=request_in.entity_id,
            amount=request_in.amount,
            policy_id=policy.id,
            current_status="PENDING_L1",
            created_by=user_id,
        )
        db.add(request)
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="APPROVAL_REQUEST",
            entity_id=request.id,
            after_state={
                "entity_type": request.entity_type,
                "entity_id": str(request.entity_id),
                "amount": str(request.amount),
                "policy_id": str(policy.id),
                "status": request.current_status,
                "requires_dual": policy.requires_dual_approval,
            },
        )
        return request

    async def get_request(self, db: AsyncSession, request_id: uuid.UUID) -> ApprovalRequest:
        """Fetch approval request with loaded policy."""
        stmt = (
            select(ApprovalRequest)
            .options(
                selectinload(ApprovalRequest.policy),
                selectinload(ApprovalRequest.creator),
                selectinload(ApprovalRequest.l1_approver),
                selectinload(ApprovalRequest.l2_approver),
            )
            .where(ApprovalRequest.id == request_id)
        )
        req = (await db.execute(stmt)).scalar_one_or_none()
        if not req:
            raise NotFoundException("Approval request not found.")
        return req

    async def approve_request(
        self, db: AsyncSession, request_id: uuid.UUID, user: User, notes: str | None = None
    ) -> ApprovalRequest:
        """
        Approve request at Level 1 or Level 2.
        Enforces:
          - No self-approval (creator != approver)
          - No duplicate approval (approver_2 != approver_1)
          - Role authorization checks
        """
        req = await self.get_request(db, request_id)

        # 1. Strict self-approval prevention
        if user.id == req.created_by:
            raise AuthorizationError("Maker-Checker violation: Creator cannot approve own request.")

        policy = req.policy
        user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)

        if req.current_status == "PENDING_L1":
            # Check user role authorization
            allowed_roles = {policy.required_role_level_1, UserRole.ADMIN.value}
            if policy.required_role_level_1 == "OFFICER":
                allowed_roles.add("TREASURER")
            if user_role_str not in allowed_roles:
                raise AuthorizationError(
                    f"User role '{user_role_str}' not authorized for Level 1 approval. Required: {policy.required_role_level_1}."
                )

            req.l1_approver_id = user.id
            req.l1_approved_at = datetime.now(UTC)
            req.l1_notes = notes

            if policy.requires_dual_approval:
                req.current_status = "PENDING_L2"
            else:
                req.current_status = "APPROVED"

            req.updated_at = datetime.now(UTC)
            await db.flush()

            await log_audit_event(
                db=db,
                user_id=user.id,
                action=AuditAction.APPROVE,
                entity_type="APPROVAL_REQUEST",
                entity_id=req.id,
                after_state={
                    "level": 1,
                    "status": req.current_status,
                    "l1_approver_id": str(user.id),
                    "notes": notes,
                },
            )
            return req

        elif req.current_status == "PENDING_L2":
            if not policy.requires_dual_approval:
                raise ValidationError("Request does not require Level 2 approval.")

            # Distinct approvers invariant
            if user.id == req.l1_approver_id:
                raise AuthorizationError("Dual-approval violation: Level 2 approver must be distinct from Level 1 approver.")

            # Check Level 2 role
            req_role = policy.required_role_level_2 or "ADMIN"
            allowed_roles = {req_role, UserRole.ADMIN.value}
            if user_role_str not in allowed_roles:
                raise AuthorizationError(
                    f"User role '{user_role_str}' not authorized for Level 2 approval. Required: {req_role}."
                )

            req.l2_approver_id = user.id
            req.l2_approved_at = datetime.now(UTC)
            req.l2_notes = notes
            req.current_status = "APPROVED"
            req.updated_at = datetime.now(UTC)
            await db.flush()

            await log_audit_event(
                db=db,
                user_id=user.id,
                action=AuditAction.APPROVE,
                entity_type="APPROVAL_REQUEST",
                entity_id=req.id,
                after_state={
                    "level": 2,
                    "status": req.current_status,
                    "l2_approver_id": str(user.id),
                    "notes": notes,
                },
            )
            return req

        else:
            raise ValidationError(f"Cannot approve request in status '{req.current_status}'.")

    async def reject_request(
        self, db: AsyncSession, request_id: uuid.UUID, user: User, rejection_reason: str
    ) -> ApprovalRequest:
        """Reject an approval request with mandatory reason."""
        req = await self.get_request(db, request_id)

        if req.current_status not in ("PENDING_L1", "PENDING_L2"):
            raise ValidationError(f"Cannot reject request in status '{req.current_status}'.")

        # Creator cannot reject/approve their own request
        if user.id == req.created_by:
            raise AuthorizationError("Maker-Checker violation: Creator cannot reject own request as reviewer.")

        req.current_status = "REJECTED"
        req.rejection_reason = rejection_reason
        req.updated_at = datetime.now(UTC)
        await db.flush()

        await log_audit_event(
            db=db,
            user_id=user.id,
            action=AuditAction.REJECT,
            entity_type="APPROVAL_REQUEST",
            entity_id=req.id,
            after_state={
                "status": "REJECTED",
                "rejected_by": str(user.id),
                "reason": rejection_reason,
            },
        )
        return req

    async def list_requests(
        self,
        db: AsyncSession,
        status: str | None = None,
        entity_type: str | None = None,
    ) -> list[ApprovalRequest]:
        """List approval requests with optional filters."""
        stmt = (
            select(ApprovalRequest)
            .options(
                selectinload(ApprovalRequest.policy),
                selectinload(ApprovalRequest.creator),
                selectinload(ApprovalRequest.l1_approver),
                selectinload(ApprovalRequest.l2_approver),
            )
            .order_by(ApprovalRequest.created_at.desc())
        )
        if status:
            stmt = stmt.where(ApprovalRequest.current_status == status)
        if entity_type:
            stmt = stmt.where(ApprovalRequest.entity_type == entity_type)
        result = await db.execute(stmt)
        return list(result.scalars().all())


maker_checker_service = MakerCheckerService()
