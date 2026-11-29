from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as db:
        yield db


def create_schema() -> None:
    from app import models  # noqa: F401

    if engine.dialect.name == "postgresql":
        scoped_tables = (
            "members",
            "loans",
            "installments",
            "repayments",
            "repayment_allocations",
            "risk_assessments",
            "collection_actions",
            "loan_delinquency_snapshots",
        )
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(72918420355411)"))
            Base.metadata.create_all(bind=connection)
            for table in scoped_tables:
                connection.execute(text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
                connection.execute(text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
                connection.execute(text(f'DROP POLICY IF EXISTS branch_scope ON "{table}"'))
                connection.execute(
                    text(
                        f"""CREATE POLICY branch_scope ON "{table}"
                        USING (
                            current_setting('app.is_admin', true) = 'true'
                            OR branch_id::text = current_setting('app.branch_id', true)
                        )
                        WITH CHECK (
                            current_setting('app.is_admin', true) = 'true'
                            OR branch_id::text = current_setting('app.branch_id', true)
                        )
                        """
                    )
                )
            connection.execute(
                text(
                    """
                    CREATE OR REPLACE FUNCTION reject_audit_log_mutation()
                    RETURNS trigger AS $$
                    BEGIN
                        RAISE EXCEPTION 'audit_logs is append-only';
                    END;
                    $$ LANGUAGE plpgsql
                    """
                )
            )
            connection.execute(text("DROP TRIGGER IF EXISTS audit_logs_no_mutation ON audit_logs"))
            connection.execute(
                text(
                    """
                    CREATE TRIGGER audit_logs_no_mutation BEFORE UPDATE OR DELETE ON audit_logs
                    FOR EACH ROW EXECUTE FUNCTION reject_audit_log_mutation()
                    """
                )
            )
    elif engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    CREATE TRIGGER IF NOT EXISTS audit_logs_no_update
                    BEFORE UPDATE ON audit_logs
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_logs is append-only');
                    END
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TRIGGER IF NOT EXISTS audit_logs_no_delete
                    BEFORE DELETE ON audit_logs
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_logs is append-only');
                    END
                    """
                )
            )

