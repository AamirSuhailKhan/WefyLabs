"""Transactional native migration proof; all fixture data and DDL are rolled back."""

import importlib.util
import json
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.config import settings
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.modules.follow_up.commitment_service import CommitmentService
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture


@pytest.mark.asyncio
async def test_native_schema_upgrade_preserves_arrays_json_and_unknown_deadlines():
    target = make_url(settings.DATABASE_URL)
    if not is_master_postgres_fixture(target):
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                head = await connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
                if head not in (
                    "0055_native_knowledge_vectors",
                    "0056_runtime_schema_integrity",
                    "0057_runtime_index_coverage",
                    "0058_explicit_schema_defaults",
                ):
                    pytest.skip(
                        "Requires reviewed schema baseline from 0055 through 0058"
                    )
                legacy = head == "0055_native_knowledge_vectors"
                country_id, source_id = uuid.uuid4(), str(uuid.uuid4())
                assert (
                    await connection.scalar(
                        text("SELECT count(*) FROM countries WHERE iso_alpha2='QZ'")
                    )
                    == 0
                )
                array_expression = (
                    "ARRAY['INR','USD']::varchar(3)[]"
                    if legacy
                    else "to_jsonb(ARRAY['INR','USD']::varchar(3)[])"
                )
                timezone_expression = (
                    "ARRAY['UTC']::varchar(100)[]"
                    if legacy
                    else "to_jsonb(ARRAY['UTC']::varchar(100)[])"
                )
                language_expression = (
                    "ARRAY['en']::varchar(10)[]"
                    if legacy
                    else "to_jsonb(ARRAY['en']::varchar(10)[])"
                )
                await connection.execute(
                    text(f"""INSERT INTO countries
                    (id,iso_alpha2,iso_alpha3,numeric_code,name,native_name,default_currency_code,
                     supported_currency_codes,default_timezone,supported_timezones,default_language_code,
                     supported_language_codes,phone_country_code,is_rtl,date_format,launch_status,is_enabled)
                    VALUES (:id,'QZ','QZZ','999','Synthetic migration fixture','Synthetic','INR',
                    {array_expression},'UTC',{timezone_expression},'en',{language_expression},'+999',false,'DD/MM/YYYY','PLANNED',false)"""),
                    {"id": country_id},
                )
                async with AsyncSession(
                    connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as db:
                    org = Organization(
                        name="Synthetic migration owner",
                        slug="migration-" + uuid.uuid4().hex,
                    )
                    broker = Broker(
                        name="Synthetic migration broker",
                        email=uuid.uuid4().hex + "@example.com",
                    )
                    db.add_all([org, broker])
                    await db.flush()
                    db.add(
                        OrganizationMember(organization_id=org.id, broker_id=broker.id)
                    )
                    lead = Lead(
                        organization_id=org.id,
                        broker_id=broker.id,
                        name="Synthetic migration lead",
                        phone="+971501234571",
                        status="active",
                    )
                    db.add(lead)
                    await db.flush()
                    payload = {"synthetic_fixture": True, "nested": {"retained": 3}}
                    await connection.execute(
                        text("""INSERT INTO knowledge_sources
                        (id,organization_id,name,source_type,priority_rank,is_active,robots_txt_respected,config,total_documents,created_at,updated_at)
                        VALUES (:id,:org,'Synthetic JSON fixture','manual',50,false,true,CAST(:payload AS json),0,now(),now())"""),
                        {
                            "id": source_id,
                            "org": str(org.id),
                            "payload": json.dumps(payload),
                        },
                    )
                    path = (
                        Path(__file__).parents[1]
                        / "alembic/versions/0056_runtime_schema_integrity.py"
                    )
                    spec = importlib.util.spec_from_file_location(
                        "master_native_integrity_migration", path
                    )
                    migration = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(migration)

                    def apply(sync):
                        migration.op = Operations(MigrationContext.configure(sync))
                        migration.upgrade()

                    if legacy:
                        await connection.execute(
                            text("UPDATE countries SET native_name=NULL WHERE id=:id"),
                            {"id": country_id},
                        )
                        with pytest.raises(RuntimeError, match="Required field"):
                            await connection.run_sync(apply)
                        assert (
                            await connection.scalar(
                                text(
                                    "SELECT pg_typeof(supported_currency_codes)::text FROM countries WHERE id=:id"
                                ),
                                {"id": country_id},
                            )
                            == "character varying[]"
                        )
                        await connection.execute(
                            text(
                                "UPDATE countries SET native_name='Synthetic' WHERE id=:id"
                            ),
                            {"id": country_id},
                        )
                    await connection.run_sync(apply)
                    values = await connection.scalar(
                        text(
                            "SELECT supported_currency_codes FROM countries WHERE id=:id"
                        ),
                        {"id": country_id},
                    )
                    if isinstance(values, str):
                        values = json.loads(values)
                    assert values == ["INR", "USD"]
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT config @> CAST(:expected AS jsonb) FROM knowledge_sources WHERE id=:id"
                            ),
                            {"id": source_id, "expected": json.dumps(payload)},
                        )
                        is True
                    )
                    promise = await CommitmentService(db).record_customer_commitment(
                        str(org.id),
                        str(lead.id),
                        str(broker.id),
                        "Synthetic promise with no stated deadline",
                        source_message_id="synthetic-migration-source",
                    )
                    assert promise.due_at is None
                    await db.flush()
                    assert (
                        await connection.scalar(
                            text("SELECT due_at IS NULL FROM commitments WHERE id=:id"),
                            {"id": promise.id},
                        )
                        is True
                    )
                    event_id = uuid.uuid4().hex
                    statement = text(
                        "INSERT INTO webhook_event_claims(id,provider,organization_id,provider_event_id,claimed_at) VALUES (:id,'synthetic',NULL,:event,now())"
                    )
                    await connection.execute(
                        statement, {"id": str(uuid.uuid4()), "event": event_id}
                    )
                    with pytest.raises(IntegrityError):
                        async with connection.begin_nested():
                            await connection.execute(
                                statement, {"id": str(uuid.uuid4()), "event": event_id}
                            )
                    print(
                        json.dumps(
                            {
                                "schema_before": head,
                                "arrays_and_json_preserved": True,
                                "unknown_deadline_preserved": True,
                                "nullable_scope_unique": True,
                                "all_changes_rolled_back": True,
                            }
                        )
                    )
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
