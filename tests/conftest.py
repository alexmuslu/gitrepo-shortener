import sqlite3
from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).parent.parent / "migrations"


class FakeD1:
    """Runs D1 queries on an in-memory SQLite database. D1 is SQLite underneath."""

    def __init__(self):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            self.conn.executescript(migration.read_text())

    def prepare(self, sql):
        return FakeStatement(self.conn, sql)


class FakeStatement:
    def __init__(self, conn, sql, args=()):
        self.conn, self.sql, self.args = conn, sql, args

    def bind(self, *args):
        return FakeStatement(self.conn, self.sql, args)

    async def first(self, column):
        rows = self.conn.execute(self.sql, self.args).fetchall()
        return rows[0][column] if rows else None

    async def run(self):
        self.conn.execute(self.sql, self.args)
        self.conn.commit()


@pytest.fixture
def db():
    return FakeD1()