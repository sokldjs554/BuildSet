"""Per-organization archival export and transactional restore to an empty target."""

import argparse
import datetime
import hashlib
import json
import os
import secrets
import tempfile
import time
import urllib.request
import zlib
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from psycopg import sql

TABLES = ("accounts", "projects", "members", "runs", "decisions", "audit")
MAGIC = b"BuildSetArchive1"


def derive(private, public):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=MAGIC).derive(
        private.exchange(X25519PublicKey.from_public_bytes(public))
    )


def initialize(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    secret = X25519PrivateKey.generate()
    vault = folder / "recovery.key"
    vault.write_bytes(secret.private_bytes_raw())
    values = {"TEAM_ARCHIVE_PUBLIC": secret.public_key().public_bytes_raw().hex()}
    for file, name in [
        ("first-invite", "TEAM_OWNER_HASH"),
        ("pull-token", "TEAM_PULL_HASH"),
    ]:
        t = secrets.token_urlsafe(36)
        (folder / file).write_text(t)
        values[name] = hashlib.sha256(t.encode()).hexdigest()
    (folder / "settings.json").write_text(json.dumps(values))


def snapshot(c, org, public_hex):
    c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    c.execute("select set_config('bs.org',%s,true)", (org,))
    data = {"org": org, "v": 1, "tables": {}}
    for table in TABLES:
        rows = c.execute(
            sql.SQL(
                "select row_to_json(t) as entry from bs.{} as t where org=%s"
            ).format(sql.Identifier(table)),
            (org,),
        ).fetchall()
        data["tables"][table] = [r["entry"] for r in rows]
    secret = X25519PrivateKey.generate()
    iv = os.urandom(12)
    header = MAGIC + secret.public_key().public_bytes_raw() + iv
    raw = zlib.compress(json.dumps(data, separators=(",", ":")).encode())
    return header + AESGCM(derive(secret, bytes.fromhex(public_hex))).encrypt(
        iv, raw, header
    )


def unpack(blob, private):
    if not blob.startswith(MAGIC):
        raise ValueError("invalid archive")
    i = len(MAGIC)
    key = derive(X25519PrivateKey.from_private_bytes(private), blob[i : i + 32])
    j = i + 44
    data = json.loads(
        zlib.decompress(AESGCM(key).decrypt(blob[j - 12 : j], blob[j:], blob[:j]))
    )
    if data["v"] != 1 or set(data["tables"]) != set(TABLES):
        raise ValueError("unsupported format")
    for rows in data["tables"].values():
        if any(row["org"] != data["org"] for row in rows):
            raise ValueError("cross-organization data")
    for row in data["tables"]["runs"]:
        if hashlib.sha256(bytes.fromhex(row["payload"][2:])).hexdigest() != row["sha"]:
            raise ValueError("invalid run")
    return data


def restore(c, data):
    c.execute("select set_config('bs.org',%s,true)", (data["org"],))
    c.execute("lock table bs.accounts in exclusive mode")
    for t in TABLES:
        name = sql.Identifier(t)
        if c.execute(
            sql.SQL("select 1 from bs.{} where org=%s limit 1").format(name),
            (data["org"],),
        ).fetchone():
            raise ValueError("destination occupied")
        c.execute(
            sql.SQL(
                "insert into bs.{} select * from json_populate_recordset(NULL::bs.{},%s::json)"
            ).format(name, name),
            (json.dumps(data["tables"][t]),),
        )


def save(folder, blob, keep=14):
    if keep < 1:
        raise ValueError("invalid retention")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / (stamp + ".bsx")
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        tmp.write(blob)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)
    for old in sorted(folder.glob("????????T????????????Z.bsx"), reverse=True)[keep:]:
        old.unlink()
    return path


def pull(url, keys, folder, keep=14):
    if not url.startswith(("https://", "http://127.0.0.1:")):
        raise ValueError("HTTPS required")
    req = urllib.request.Request(
        url.rstrip("/") + "/archive",
        headers={
            "Authorization": "Bearer " + (keys / "pull-token").read_text().strip(),
            "X-BuildSet": "1",
            "Content-Type": "application/json",
        },
        data=b"{}",
    )

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    with urllib.request.build_opener(NoRedirect).open(req, timeout=80) as r:
        blob = r.read()
    data = unpack(blob, (keys / "recovery.key").read_bytes())
    if data["org"] != "buildset":
        raise ValueError("unexpected organization")
    path = save(folder, blob, keep)
    print(path.name, len(blob), len(data["tables"]["runs"]), flush=True)
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["keys", "pull", "watch", "restore", "verify"])
    p.add_argument("keys", type=Path)
    p.add_argument("--url")
    p.add_argument("--path", type=Path, default=Path("archives"))
    p.add_argument("--keep", type=int, default=14)
    args = p.parse_args()
    if args.action == "keys":
        initialize(args.keys)
    elif args.action == "pull":
        pull(args.url, args.keys, args.path, args.keep)
    elif args.action == "watch":
        while True:
            try:
                pull(args.url, args.keys, args.path, args.keep)
            except Exception as exc:
                print("backup failed", type(exc).__name__, flush=True)
                time.sleep(900)
            else:
                time.sleep(86400)
    else:
        data = unpack(args.path.read_bytes(), (args.keys / "recovery.key").read_bytes())
        if args.action == "restore":
            import psycopg

            with psycopg.connect(os.environ["TEAM_DESTINATION"]) as c:
                restore(c, data)
        print({k: len(v) for k, v in data["tables"].items()})


if __name__ == "__main__":
    main()
