"""
Administrative Management CLI.

Provides safe administrative bootstrap and maintenance commands.

Usage:
    python -m app.cli bootstrap-admin [--username USERNAME] [--email EMAIL] [--full-name FULL_NAME]
    python -m app.cli bootstrap-config
"""

import argparse
import asyncio
import getpass
import logging
import os
import sys
import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit_service
from app.core.enums import AuditAction, ConfigValueType, UserRole
from app.core.security import hash_password
from app.database import async_session_factory
from app.models.system_config import SystemConfig
from app.models.user import User

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("coop_bootstrap")

BOOTSTRAP_CONFIG_DEFAULTS: list[dict[str, str]] = [
    {
        "config_key": "MEMBERSHIP_OPEN",
        "config_value": "false",
        "value_type": ConfigValueType.BOOLEAN.value,
        "description": "Whether new member registration is open (closed by default)",
    },
    {
        "config_key": "SHARE_VALUE",
        "config_value": "5000.00",
        "value_type": ConfigValueType.DECIMAL.value,
        "description": "Nominal value of one cooperative share in ETB",
    },
    {
        "config_key": "SHARES_PER_MEMBER",
        "config_value": "12",
        "value_type": ConfigValueType.INTEGER.value,
        "description": "Number of shares required per member",
    },
    {
        "config_key": "MEMBER_CONTRIBUTION_AMOUNT",
        "config_value": "300.00",
        "value_type": ConfigValueType.DECIMAL.value,
        "description": "Monthly member capital contribution amount in ETB",
    },
    {
        "config_key": "OPERATING_CONTRIBUTION_AMOUNT",
        "config_value": "50.00",
        "value_type": ConfigValueType.DECIMAL.value,
        "description": "Monthly operating fund contribution amount in ETB",
    },
    {
        "config_key": "CURRENCY_CODE",
        "config_value": "ETB",
        "value_type": ConfigValueType.STRING.value,
        "description": "Operating currency code for cooperative operations",
    },
    {
        "config_key": "COOPERATIVE_NAME",
        "config_value": "Ethiopian Women's Cooperative",
        "value_type": ConfigValueType.STRING.value,
        "description": "Official registered name of the cooperative",
    },
    {
        "config_key": "PARTIAL_WITHDRAWAL_ALLOWED",
        "config_value": "false",
        "value_type": ConfigValueType.BOOLEAN.value,
        "description": "Whether partial share/contribution withdrawals are allowed",
    },
]


async def _run_bootstrap_logic(
    session: AsyncSession,
    username: str,
    email: str,
    full_name: str,
    password: str | None = None,
) -> bool:
    # Check if an ADMIN already exists
    stmt = select(User).where(User.role == UserRole.ADMIN).limit(1)
    result = await session.execute(stmt)
    existing_admin = result.scalars().first()

    if existing_admin:
        logger.warning("An administrator account already exists. Duplicate bootstrap refused.")
        return False

    # Check username / email collision
    stmt_user = (
        select(User)
        .where((User.username == username) | (User.email == email))
        .limit(1)
    )
    res_user = await session.execute(stmt_user)
    if res_user.scalars().first():
        logger.warning(
            "User with username '%s' or email '%s' already exists. Bootstrap refused.",
            username,
            email,
        )
        return False

    if not password:
        # Check env var first
        password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD")
        if not password:
            if sys.stdin.isatty():
                password = getpass.getpass("Enter password for initial administrator (min 8 chars): ")
            else:
                logger.error("No password provided. Set BOOTSTRAP_ADMIN_PASSWORD environment variable.")
                return False

    if len(password) < 8:
        logger.error("Administrator password must be at least 8 characters.")
        return False

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        role=UserRole.ADMIN,
        hashed_password=hash_password(password),
        is_active=True,
    )
    session.add(user)
    await session.flush()

    await audit_service.log(
        session,
        user_id=user.id,
        action=AuditAction.CREATE,
        entity_type="User",
        entity_id=user.id,
        new_values={
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "is_active": user.is_active,
        },
    )
    await session.commit()
    logger.info("Administrator '%s' successfully bootstrapped.", username)
    return True


async def bootstrap_admin(
    username: str,
    email: str,
    full_name: str,
    password: str | None = None,
    session: AsyncSession | None = None,
) -> bool:
    """
    Safely bootstrap the initial administrator.

    Guarantees:
        - Refuses duplicate initial-admin creation if an ADMIN user already exists
        - Does not print passwords or secrets to logs or standard output
        - Records an audit log entry for account creation
    """
    if session is not None:
        return await _run_bootstrap_logic(session, username, email, full_name, password)

    async with async_session_factory() as new_session:
        return await _run_bootstrap_logic(new_session, username, email, full_name, password)


async def _run_bootstrap_config_logic(
    session: AsyncSession,
    admin_user_id: uuid.UUID | None = None,
    effective_from: date | None = None,
) -> dict[str, Any]:
    # 1. Resolve administrator actor
    if admin_user_id is None:
        stmt = (
            select(User)
            .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
            .order_by(User.created_at.asc())
            .limit(1)
        )
        admin = (await session.execute(stmt)).scalar_one_or_none()
        if not admin:
            logger.error("No active administrator found. Run 'bootstrap-admin' before 'bootstrap-config'.")
            return {"success": False, "created": [], "skipped": [], "error": "No active admin"}
        actor_id = admin.id
    else:
        actor_id = admin_user_id

    eff_date = effective_from or date.today()
    created: list[str] = []
    skipped: list[str] = []

    # 2. Iterate and create missing keys only
    for item in BOOTSTRAP_CONFIG_DEFAULTS:
        key = item["config_key"]
        stmt_existing = (
            select(SystemConfig)
            .where(SystemConfig.config_key == key)
            .limit(1)
        )
        existing = (await session.execute(stmt_existing)).scalars().first()

        if existing:
            logger.info("Config key '%s' already exists. Skipping (idempotent).", key)
            skipped.append(key)
            continue

        new_cfg = SystemConfig(
            id=uuid.uuid4(),
            config_key=key,
            config_value=item["config_value"],
            value_type=item["value_type"],
            description=item["description"],
            effective_from=eff_date,
            effective_to=None,
            created_by=actor_id,
        )
        session.add(new_cfg)
        await session.flush()

        await audit_service.log(
            session,
            user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="SystemConfig",
            entity_id=new_cfg.id,
            new_values={
                "config_key": key,
                "config_value": item["config_value"],
                "value_type": item["value_type"],
                "effective_from": eff_date.isoformat(),
            },
        )
        created.append(key)

    await session.commit()
    logger.info("Configuration bootstrap completed: %d created, %d skipped.", len(created), len(skipped))
    return {"success": True, "created": created, "skipped": skipped}


async def bootstrap_config(
    admin_user_id: uuid.UUID | None = None,
    effective_from: date | None = None,
    session: AsyncSession | None = None,
) -> dict[str, Any]:
    """
    Idempotent bootstrap for cooperative configuration values.

    Guarantees:
        - Creates missing keys only; never overwrites existing history
        - Safe to run repeatedly (subsequent runs skip existing keys)
        - Logs AuditAction.CREATE for each created configuration setting
        - Enforces closed-by-default membership (MEMBERSHIP_OPEN=false)
    """
    if session is not None:
        return await _run_bootstrap_config_logic(session, admin_user_id, effective_from)

    async with async_session_factory() as new_session:
        return await _run_bootstrap_config_logic(new_session, admin_user_id, effective_from)


async def _run_bootstrap_coa_logic(
    session: AsyncSession,
    admin_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    from app.services.ledger_service import ledger_service

    if admin_user_id is None:
        stmt = (
            select(User)
            .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
            .order_by(User.created_at.asc())
            .limit(1)
        )
        admin = (await session.execute(stmt)).scalar_one_or_none()
        actor_id = admin.id if admin else None
    else:
        actor_id = admin_user_id

    counts = await ledger_service.bootstrap_chart_of_accounts(session, admin_user_id=actor_id)
    await session.commit()
    logger.info("Chart of accounts bootstrap completed: %d created, %d skipped.", counts["created"], counts["skipped"])
    return {"success": True, **counts}


async def bootstrap_coa(
    admin_user_id: uuid.UUID | None = None,
    session: AsyncSession | None = None,
) -> dict[str, Any]:
    """
    Idempotent bootstrap for canonical Chart of Accounts.

    Guarantees:
        - Creates 9 canonical accounts if missing
        - Skips existing accounts by unique code
        - Logs AuditAction.CREATE for each seeded account
    """
    if session is not None:
        return await _run_bootstrap_coa_logic(session, admin_user_id)

    async with async_session_factory() as new_session:
        return await _run_bootstrap_coa_logic(new_session, admin_user_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cooperative Financial ERP Management CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    bootstrap_admin_parser = subparsers.add_parser(
        "bootstrap-admin", help="Create the initial administrator account"
    )
    bootstrap_admin_parser.add_argument(
        "--username",
        default=os.environ.get("BOOTSTRAP_ADMIN_USERNAME", "admin"),
        help="Administrator username",
    )
    bootstrap_admin_parser.add_argument(
        "--email",
        default=os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@coop.local"),
        help="Administrator email",
    )
    bootstrap_admin_parser.add_argument(
        "--full-name",
        default="System Administrator",
        help="Administrator full name",
    )

    subparsers.add_parser("bootstrap-config", help="Initialize required cooperative system configuration")
    subparsers.add_parser("bootstrap-coa", help="Initialize canonical Chart of Accounts")
    subparsers.add_parser("verify-audit", help="Verify cryptographic audit log hash chain and checkpoints")
    subparsers.add_parser("verify-ledger", help="Verify general ledger equilibrium and share capital reconciliation")
    subparsers.add_parser("bootstrap-trustees", help="Initialize or reset designated cooperative trustees with default passphrases")

    set_trustee = subparsers.add_parser("set-trustee-passphrase", help="Set or rotate a cooperative trustee passphrase")
    set_trustee.add_argument("--trustee", "--trustee-email", dest="trustee", required=True, help="Trustee email or trustee UUID")
    set_trustee.add_argument("--passphrase", required=True, help="New passphrase for trustee")

    bg_init = subparsers.add_parser("break-glass-initiate", help="Initiate 2-person break-glass emergency recovery")
    bg_init.add_argument("--target-user", required=True, help="Target username, email, or user UUID")
    bg_init.add_argument("--initiator-name", default="Security Officer", help="Full name of initiator")
    bg_init.add_argument("--initiator-email", default="security@coop.local", help="Email of initiator")
    bg_init.add_argument("--reason", required=True, help="Emergency operational justification")

    bg_appr = subparsers.add_parser("break-glass-approve", help="Trustee approval for break-glass incident")
    bg_appr.add_argument("--incident", "--incident-number", dest="incident", required=True, help="Incident number or incident UUID")
    bg_appr.add_argument("--trustee", "--trustee-email", dest="trustee", required=True, help="Trustee email or trustee UUID")
    bg_appr.add_argument("--passphrase", required=True, help="Trustee passphrase")
    bg_appr.add_argument("--notes", default=None, help="Approval notes")

    bg_stat = subparsers.add_parser("break-glass-status", help="List break-glass incidents")
    bg_stat.add_argument("--status", default=None, help="Filter by incident status")

    args = parser.parse_args()

    if args.command == "bootstrap-admin":
        success = asyncio.run(
            bootstrap_admin(
                username=args.username,
                email=args.email,
                full_name=args.full_name,
            )
        )
        sys.exit(0 if success else 1)
    elif args.command == "bootstrap-config":
        result = asyncio.run(bootstrap_config())
        sys.exit(0 if result.get("success") else 1)
    elif args.command == "bootstrap-coa":
        result = asyncio.run(bootstrap_coa())
        sys.exit(0 if result.get("success") else 1)
    elif args.command == "verify-audit":
        success = asyncio.run(cli_verify_audit())
        sys.exit(0 if success else 1)
    elif args.command == "verify-ledger":
        success = asyncio.run(cli_verify_ledger())
        sys.exit(0 if success else 1)
    elif args.command == "bootstrap-trustees":
        success = asyncio.run(cli_bootstrap_trustees())
        sys.exit(0 if success else 1)
    elif args.command == "set-trustee-passphrase":
        success = asyncio.run(cli_set_trustee_passphrase(trustee_identifier=args.trustee, passphrase=args.passphrase))
        sys.exit(0 if success else 1)
    elif args.command == "break-glass-initiate":
        success = asyncio.run(
            cli_break_glass_initiate(
                target=args.target_user,
                name=args.initiator_name,
                email=args.initiator_email,
                reason=args.reason,
            )
        )
        sys.exit(0 if success else 1)
    elif args.command == "break-glass-approve":
        success = asyncio.run(
            cli_break_glass_approve(
                incident=args.incident,
                trustee=args.trustee,
                passphrase=args.passphrase,
                notes=args.notes,
            )
        )
        sys.exit(0 if success else 1)
    elif args.command == "break-glass-status":
        success = asyncio.run(cli_break_glass_status(status_filter=args.status))
        sys.exit(0 if success else 1)


async def cli_verify_audit() -> bool:
    async with async_session_factory() as session:
        res = await audit_service.verify_chain(session)
        print("=== Cryptographic Audit Trail Verification ===")
        print(f"Status              : {'PASS' if res['verified'] else 'FAIL'}")
        print(f"Total Records       : {res['total_records']}")
        print(f"Verified Records    : {res['verified_records']}")
        print(f"Checkpoints Verified: {res['checkpoints_verified']}")
        if res["errors"]:
            print(f"Errors ({len(res['errors'])}):")
            for err in res["errors"]:
                print(f"  - {err}")
        return res["verified"]


async def cli_verify_ledger() -> bool:
    from app.services.ledger_verification_service import ledger_verification_service

    async with async_session_factory() as session:
        res = await ledger_verification_service.verify_ledger_integrity(session)
        print("=== Financial Ledger Reconciliation & Equilibrium Drill ===")
        print(f"Overall Status: {res['status']}")
        for name, data in res["checks"].items():
            print(f"  [{data['status']}] {name}: {data}")
        if res["errors"]:
            print("Errors detected:")
            for err in res["errors"]:
                print(f"  - {err}")
        return res["status"] == "PASS"


async def cli_bootstrap_trustees() -> bool:
    """Bootstrap or reset designated cooperative trustees with verified default passphrases."""
    from app.core.security import hash_password
    from app.models.break_glass import Trustee

    default_trustees = [
        {
            "id": uuid.UUID("11111111-1111-1111-1111-111111111101"),
            "full_name": "W/ro Abebech Tadesse",
            "role_title": "Board Chairperson",
            "email": "trustee.chair@coop.et",
            "passphrase": "TrusteeChair2026!",
        },
        {
            "id": uuid.UUID("11111111-1111-1111-1111-111111111102"),
            "full_name": "W/ro Almaz Bekele",
            "role_title": "Supervisory Committee Chair",
            "email": "trustee.supervisory@coop.et",
            "passphrase": "TrusteeSupervisory2026!",
        },
        {
            "id": uuid.UUID("11111111-1111-1111-1111-111111111103"),
            "full_name": "Ato Dawit Yohannes",
            "role_title": "Legal Counsel & External Auditor",
            "email": "trustee.legal@coop.et",
            "passphrase": "TrusteeLegal2026!",
        },
    ]

    async with async_session_factory() as session:
        print("=== Bootstrapping Designated Cooperative Trustees ===")
        for t_info in default_trustees:
            stmt = select(Trustee).where(
                (Trustee.id == t_info["id"]) | (Trustee.email == t_info["email"])
            )
            res = await session.execute(stmt)
            trustee = res.scalars().first()

            hashed = hash_password(t_info["passphrase"])
            if trustee:
                trustee.full_name = t_info["full_name"]
                trustee.role_title = t_info["role_title"]
                trustee.email = t_info["email"]
                trustee.public_key_or_token_hash = hashed
                trustee.is_active = True
                print(f"  [UPDATED] {trustee.full_name} ({trustee.email}) - {trustee.role_title}")
            else:
                trustee = Trustee(
                    id=t_info["id"],
                    full_name=t_info["full_name"],
                    role_title=t_info["role_title"],
                    email=t_info["email"],
                    public_key_or_token_hash=hashed,
                    is_active=True,
                )
                session.add(trustee)
                print(f"  [CREATED] {trustee.full_name} ({trustee.email}) - {trustee.role_title}")

        await session.commit()
        print("Trustee credential provisioning complete. Standard passphrases active.")
        return True


async def cli_set_trustee_passphrase(trustee_identifier: str, passphrase: str) -> bool:
    """Set or rotate the passphrase for an individual cooperative trustee."""
    from app.core.security import hash_password
    from app.models.break_glass import Trustee

    async with async_session_factory() as session:
        is_uuid = False
        try:
            val_uuid = uuid.UUID(trustee_identifier)
            is_uuid = True
        except ValueError:
            pass

        if is_uuid:
            stmt = select(Trustee).where(Trustee.id == val_uuid)
        else:
            stmt = select(Trustee).where(Trustee.email == trustee_identifier)

        res = await session.execute(stmt)
        trustee = res.scalars().first()
        if not trustee:
            print(f"Error: Trustee '{trustee_identifier}' not found.")
            return False

        trustee.public_key_or_token_hash = hash_password(passphrase)
        trustee.is_active = True
        await session.commit()
        print(f"Passphrase updated successfully for trustee: {trustee.full_name} ({trustee.email})")
        return True


async def cli_break_glass_initiate(target: str, name: str, email: str, reason: str) -> bool:
    from app.services.break_glass_service import break_glass_service

    async with async_session_factory() as session:
        inc = await break_glass_service.initiate_incident(
            session,
            target_user_identifier=target,
            initiator_name=name,
            initiator_email=email,
            reason=reason,
            client_ip="127.0.0.1",
        )
        await session.commit()
        print("=== Break-Glass Incident Initiated ===")
        print(f"Incident Number   : {inc.incident_number}")
        print(f"Target User ID    : {inc.target_user_id}")
        print(f"Status            : {inc.status}")
        print(f"Approvals Required: {inc.approvals_required}")
        print(f"Expires At        : {inc.expires_at.isoformat()}")
        print("Share the Incident Number with designated trustees for 2-person authorization.")
        return True


async def cli_break_glass_approve(
    incident: str, trustee: str, passphrase: str, notes: str | None = None
) -> bool:
    from app.services.break_glass_service import break_glass_service

    async with async_session_factory() as session:
        res = await break_glass_service.approve_incident(
            session,
            incident_identifier=incident,
            trustee_identifier=trustee,
            passphrase=passphrase,
            ip_address="127.0.0.1",
            notes=notes,
        )
        await session.commit()
        print("=== Break-Glass Approval Recorded ===")
        print(f"Incident          : {res['incident_number']}")
        print(f"Status            : {res['status']}")
        print(f"Approvals Recorded: {res['approvals_recorded']}/{res['approvals_required']}")
        print(f"Quorum Met        : {res['is_quorum_met']}")
        if res.get("emergency_token"):
            print(f"\nEMERGENCY RECOVERY TOKEN (15m validity):\n{res['emergency_token']}\n")
        print(f"Message           : {res['message']}")
        return True


async def cli_break_glass_status(status_filter: str | None = None) -> bool:
    from app.services.break_glass_service import break_glass_service

    async with async_session_factory() as session:
        incidents = await break_glass_service.list_incidents(session, status_filter=status_filter)
        print(f"=== Break-Glass Incidents ({len(incidents)}) ===")
        for inc in incidents:
            print(
                f"[{inc.status}] {inc.incident_number} (Target: {inc.target_user_id}, "
                f"Initiator: {inc.initiator_email}, Expires: {inc.expires_at})"
            )
        return True


if __name__ == "__main__":
    main()

