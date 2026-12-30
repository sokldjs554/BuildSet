"""Initialize the dedicated database using its schema owner once per release."""

import os
from pathlib import Path

import psycopg


def migrate():
    with psycopg.connect(os.environ["TEAM_DSN"]) as db:
        db.execute("select pg_advisory_xact_lock(914728531)")
        db.execute(Path(__file__).with_name("schema.sql").read_text())


if __name__ == "__main__":
    migrate()
