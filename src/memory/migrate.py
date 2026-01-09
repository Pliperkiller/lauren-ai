"""Database migration script."""

import sys
from pathlib import Path
from loguru import logger
from sqlalchemy import text

from .database import Database


def migrate_add_user_profile(db_path: str | None = None):
    """Add user_profile table to existing database."""
    logger.info("Starting migration: add_user_profile")

    db = Database(db_path)

    # Read migration SQL
    migration_file = (
        Path(__file__).parent.parent.parent / "migrations" / "001_add_user_profile.sql"
    )

    if not migration_file.exists():
        logger.error(f"Migration file not found: {migration_file}")
        sys.exit(1)

    with open(migration_file) as f:
        sql = f.read()

    # Execute migration
    try:
        with db.engine.connect() as conn:
            # Split by ; and execute each statement
            statements = [s.strip() for s in sql.split(";") if s.strip()]

            for statement in statements:
                logger.info(f"Executing: {statement[:100]}...")
                conn.execute(text(statement))
                conn.commit()

        logger.info("Migration completed successfully!")
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Ejecutar migración
    logger.info("Running database migration...")
    migrate_add_user_profile()
    logger.info("Migration complete!")
