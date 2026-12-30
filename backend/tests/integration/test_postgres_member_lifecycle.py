"""
PostgreSQL Member Lifecycle Integration Test.
Automates the full registration, duplicate detection, queries, exit lifecycle,
and audit trails against PostgreSQL using savepoint isolation.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import UserRole
from app.core.security import create_access_token, hash_password
from app.models.system_config import SystemConfig
from app.models.user import User

pytestmark = pytest.mark.postgres


@pytest.mark.asyncio
async def test_member_lifecycle_e2e_on_postgres(
    pg_client: AsyncClient,
    pg_session: AsyncSession,
):
    """Verify full member admission, share issuance, duplicate rejection, and exit on real PostgreSQL."""
    test_id = uuid.uuid4().hex[:6]
    admin_username = f"admin_{test_id}"
    admin_user = User(
        id=uuid.uuid4(),
        username=admin_username,
        email=f"{admin_username}@coop.local",
        hashed_password=hash_password("AdminPass123!"),
        full_name=f"Admin {test_id}",
        role=UserRole.ADMIN,
        is_active=True,
    )
    pg_session.add(admin_user)
    await pg_session.flush()

    today = date.today()
    base_date = today

    # Seed required config
    configs = [
        SystemConfig(
            config_key="MEMBERSHIP_OPEN",
            config_value="true",
            value_type="BOOLEAN",
            description="Lifecycle fixture",
            effective_from=base_date,
            created_by=admin_user.id,
        ),
        SystemConfig(
            config_key="SHARE_VALUE",
            config_value="5000.00",
            value_type="DECIMAL",
            description="Lifecycle fixture",
            effective_from=base_date,
            created_by=admin_user.id,
        ),
        SystemConfig(
            config_key="SHARES_PER_MEMBER",
            config_value="12",
            value_type="INTEGER",
            description="Lifecycle fixture",
            effective_from=base_date,
            created_by=admin_user.id,
        ),
    ]
    for cfg in configs:
        pg_session.add(cfg)
    await pg_session.flush()

    admin_token = create_access_token(
        data={"sub": str(admin_user.id), "username": admin_username, "role": UserRole.ADMIN.value}
    )
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Probe readiness
    resp_ready = await pg_client.get("/ready")
    assert resp_ready.status_code == 200

    # 2. Create member
    member_num = f"MEM-{test_id.upper()}"
    create_payload = {
        "member_number": member_num,
        "full_name": f"Integration Member {test_id}",
        "phone": "+251911002233",
        "email": f"member_{test_id}@example.com",
        "date_joined": base_date.isoformat(),
    }
    resp_create = await pg_client.post("/api/v1/members", json=create_payload, headers=headers)
    assert resp_create.status_code == 201
    created_data = resp_create.json()
    assert created_data["member_number"] == member_num
    assert created_data["current_share_count"] == 12
    assert Decimal(created_data["current_share_value"]) == Decimal("60000.00")
    member_id = created_data["id"]

    # 3. Duplicate rejection
    resp_dup = await pg_client.post("/api/v1/members", json=create_payload, headers=headers)
    assert resp_dup.status_code == 409
    assert resp_dup.json()["detail"]["error_code"] == "DUPLICATE"

    # 4. Detail query
    resp_get = await pg_client.get(f"/api/v1/members/{member_id}", headers=headers)
    assert resp_get.status_code == 200
    assert resp_get.json()["id"] == member_id

    # 5. Exit workflow
    exit_date = base_date + timedelta(days=30)
    exit_payload = {
        "exit_date": exit_date.isoformat(),
        "exit_reason": "Relocation test",
    }
    resp_exit = await pg_client.post(f"/api/v1/members/{member_id}/exit", json=exit_payload, headers=headers)
    assert resp_exit.status_code == 200
    exit_data = resp_exit.json()
    assert exit_data["status"] == "EXITED"
    assert exit_data["current_share_count"] == 0
    assert exit_data["current_share_value"] == "0.00"
    assert len(exit_data["shares"]) == 2
