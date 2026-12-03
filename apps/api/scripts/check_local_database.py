"""Verify the application DB, optionally repair only DATABASE_URL after a Docker IP change.

Run from apps/api:
    .venv/Scripts/python.exe scripts/check_local_database.py
    .venv/Scripts/python.exe scripts/check_local_database.py --repair
Never resets credentials, changes services/containers, migrates, or deletes data.

--repair is local Docker Desktop only: it reads `docker inspect` and the docker-desktop
WSL address. It writes the resolved DATABASE_URL, including the database password, into
the local apps/api/.env. That file is git-ignored and must stay so. Never print, log,
commit, paste or share its contents.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))
os.chdir(API_DIR)

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.core.config import Settings


def verify(url):
    engine = create_engine(url, connect_args={"connect_timeout": 4}, hide_parameters=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            identity = dict(conn.execute(text("SELECT current_database() AS database, current_user AS username, version() AS version")).mappings().one())
            if identity["database"] != "opportunityos":
                raise ValueError("Unexpected database identity")
            count = conn.execute(text("SELECT count(*) FROM opportunities")).scalar()
            return identity, count
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repair", action="store_true", help="Update only DATABASE_URL after verifying Docker's existing credentials; writes the password into the local, git-ignored apps/api/.env")
    args = parser.parse_args()
    configured = make_url(Settings().database_url)
    try:
        identity, count = verify(configured)
        print(f"Application connection verified: database={identity['database']}, user={identity['username']}, opportunities={count}.")
        print("No settings or data changed.")
        return 0
    except Exception:
        print("Configured application connection failed; credentials have not been printed.")
    if not args.repair:
        print("Use --repair to check the existing local Docker credentials and update only DATABASE_URL.")
        return 1
    try:
        container = json.loads(subprocess.check_output(["docker", "inspect", "opportunityos-postgres"], text=True, stderr=subprocess.DEVNULL))[0]
        values = dict(v.split("=", 1) for v in container["Config"]["Env"] if "=" in v)
        if values.get("POSTGRES_DB") != "opportunityos" or not values.get("POSTGRES_PASSWORD"):
            raise ValueError("Container does not identify the expected database and configured credentials")
        interfaces = subprocess.check_output(["wsl", "-d", "docker-desktop", "ip", "-4", "-o", "addr", "show", "eth0"], text=True, stderr=subprocess.DEVNULL)
        address = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/", interfaces)
        if not address:
            raise ValueError("Docker Desktop's current address was not available")
        bindings = container["NetworkSettings"]["Ports"]["5432/tcp"]
        port = int(bindings[0]["HostPort"])
        candidate = configured.set(host=address[1], port=port, database=values["POSTGRES_DB"], username=values["POSTGRES_USER"], password=values["POSTGRES_PASSWORD"])
        identity, count = verify(candidate)
        if "PostgreSQL 17" not in identity["version"] or identity["username"] != values["POSTGRES_USER"]:
            raise ValueError("Verified server identity does not match the intended Docker instance")
        # The password goes only into the local, git-ignored apps/api/.env; never print it.
        path = API_DIR / ".env"
        lines = path.read_bytes().splitlines(keepends=True)
        positions = [i for i, line in enumerate(lines) if line.startswith(b"DATABASE_URL=")]
        if len(positions) != 1:
            raise ValueError("Expected exactly one DATABASE_URL line")
        i = positions[0]
        ending = b"\r\n" if lines[i].endswith(b"\r\n") else b"\n" if lines[i].endswith(b"\n") else b""
        lines[i] = ("DATABASE_URL=" + candidate.render_as_string(hide_password=False)).encode() + ending
        path.write_bytes(b"".join(lines))
        verify(make_url(Settings().database_url))
        print(f"DATABASE_URL repaired and verified through SQLAlchemy. Existing opportunities: {count}. Restart the API.")
        return 0
    except Exception:
        print("Safe repair could not be verified. No passwords, services, containers or data were reset. Check Docker configuration with the database owner.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
