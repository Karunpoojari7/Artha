"""Tests for Alembic migrations and relational data integrity constraints."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from app.models import BankAccount, FinancialConnection, RiskAssessment, Transaction, User


def test_alembic_upgrade_and_downgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "alembic_test.sqlite"
    monkeypatch.setenv("ARTHA_DATABASE_URL", f"sqlite:///{db_file}")
    get_settings.cache_clear()

    backend_dir = Path(__file__).resolve().parents[1] / "backend"
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    command.upgrade(alembic_cfg, "head")
    engine = create_engine(f"sqlite:///{db_file}")
    tables = set(inspect(engine).get_table_names())
    expected = {
        "users",
        "financial_connections",
        "bank_accounts",
        "consents",
        "consent_events",
        "transactions",
        "risk_assessments",
        "alerts",
        "incidents",
        "incident_evidence",
        "threat_indicators",
        "audit_events",
    }
    assert expected.issubset(tables)

    command.downgrade(alembic_cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}

    command.upgrade(alembic_cfg, "head")
    assert expected.issubset(set(inspect(engine).get_table_names()))
    engine.dispose()
    get_settings.cache_clear()


def test_transaction_deduplication_and_risk_score_bounds(test_engine) -> None:
    now = datetime.now(UTC)
    with Session(test_engine) as session:
        user = User(id=uuid.uuid4(), email="synthetic_user@example.test")
        session.add(user)
        session.flush()

        conn = FinancialConnection(
            id=uuid.uuid4(), user_id=user.id, provider_id="demo_provider", status="active"
        )
        session.add(conn)
        session.flush()

        account = BankAccount(
            id=uuid.uuid4(),
            connection_id=conn.id,
            institution_id="demo_bank",
            account_token="acct_tok_001",
        )
        session.add(account)
        session.flush()

        txn = Transaction(
            id=uuid.uuid4(),
            account_id=account.id,
            provider_transaction_id="prov_txn_001",
            amount_minor=2450000,
            currency="INR",
            direction="debit",
            occurred_at=now,
            source="synthetic",
        )
        session.add(txn)
        session.commit()

        # Duplicate provider_transaction_id on the same account must fail
        dup = Transaction(
            id=uuid.uuid4(),
            account_id=account.id,
            provider_transaction_id="prov_txn_001",
            amount_minor=2450000,
            currency="INR",
            direction="debit",
            occurred_at=now,
            source="synthetic",
        )
        session.add(dup)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        # Risk score out of [0, 100] must fail
        bad_risk = RiskAssessment(
            id=uuid.uuid4(),
            transaction_id=txn.id,
            score=Decimal("105.00"),
            risk_level="high",
            model_version="iforest-demo-0.1",
            rule_version="rules-0.1",
            reasons=[{"code": "TEST", "description": "Out of range"}],
        )
        session.add(bad_risk)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
