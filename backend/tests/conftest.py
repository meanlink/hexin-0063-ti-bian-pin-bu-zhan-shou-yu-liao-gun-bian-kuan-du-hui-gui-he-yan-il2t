import os

TEST_DATABASE = "hexin_tests"
BASE = "postgresql://hexin@/hexin?host=/tmp&port=55432"
os.environ["DATABASE_URL"] = BASE.replace("/hexin?", f"/{TEST_DATABASE}?")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:56379/0")
os.environ.setdefault("PROJECT_ID", "hexin-test")
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-long-enough-32-bytes")
os.environ.setdefault("SEED_DEMO", "false")

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from core.bootstrap import migrate
from core.config import DATABASE_URL
from domain import seed


@pytest.fixture(scope="session", autouse=True)
def database():
    admin = BASE.replace("/hexin?", "/postgres?")
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
            sql.Identifier(TEST_DATABASE)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DATABASE)))
    migrate()
    yield


@pytest.fixture()
def clean(database):
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connection:
        with connection.transaction(force_rollback=True):
            connection.execute("TRUNCATE station_head_installations RESTART IDENTITY CASCADE")
            connection.execute("TRUNCATE users RESTART IDENTITY CASCADE")
            connection.execute("TRUNCATE jobs RESTART IDENTITY CASCADE")
            connection.execute("TRUNCATE binding_rolls RESTART IDENTITY CASCADE")
            for role in ("admin","operator","viewer"):
                connection.execute("INSERT INTO users(username,password,role) VALUES (%s,%s,%s)",
                                   (role,role,role))
            seed.seed(connection)
            yield connection
