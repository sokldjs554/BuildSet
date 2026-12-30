"""Provision a distinct organization through trusted database access only."""

from getpass import getpass
import argparse
import re
import secrets
from pydantic import SecretStr
from .app import db, USER, audit, derive


def create(org, handle, password):
    if org in ("buildset", "health") or not all(
        re.fullmatch(USER, a) for a in (org, handle)
    ):
        raise ValueError("invalid or reserved organization or username")
    if not 12 <= len(password) <= 128:
        raise ValueError("invalid password length")
    salt = secrets.token_bytes(16)
    with db(org) as c:
        c.execute("select pg_advisory_xact_lock(1201132)")
        if c.execute("select 1 from accounts limit 1").fetchone():
            raise ValueError("organization exists")
        c.execute(
            "insert into accounts values(%s,%s,%s,%s,true)",
            (org, handle, salt, derive(SecretStr(password), salt)),
        )
        audit(c, dict(org=org, handle=handle), "provisioned")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("organization")
    p.add_argument("handle")
    a = p.parse_args()
    password = getpass()
    if getpass("Repeat password: ") != password:
        raise ValueError("passwords differ")
    create(a.organization, a.handle, password)
