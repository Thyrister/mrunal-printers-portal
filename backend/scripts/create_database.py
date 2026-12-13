"""Create the application's database role and database if they do not exist.

Used by the Windows start script (and handy anywhere without psql on the PATH).
Connects as a Postgres administrator, so it only needs the admin password:

    python scripts/create_database.py --app-password APPSECRET \
        --app-user mrunal_user --database mrunal_printers

The administrator's password is read from the PG_ADMIN_PASSWORD environment
variable (or --admin-password), never needed on a command line when scripted.

Safe to run again: an existing role keeps its password unless --reset-password is
given, and an existing database is left alone. Exit code 0 on success, 2 when it
cannot connect (so a script can ask for the password again).
"""
import argparse
import asyncio
import os
import sys

import asyncpg


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def run(args: argparse.Namespace) -> int:
    try:
        conn = await asyncpg.connect(
            host=args.host, port=args.port, user=args.admin_user,
            password=args.admin_password or None, database=args.admin_database, timeout=10,
        )
    except (OSError, asyncpg.PostgresError, asyncio.TimeoutError) as exc:
        print(f"Could not connect to Postgres at {args.host}:{args.port} as {args.admin_user}: {exc}", file=sys.stderr)
        return 2
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", args.app_user)
        if not exists:
            await conn.execute(
                f"CREATE ROLE {quote_ident(args.app_user)} LOGIN PASSWORD {quote_literal(args.app_password)}"
            )
            print(f"Created database user {args.app_user}.")
        elif args.reset_password:
            await conn.execute(
                f"ALTER ROLE {quote_ident(args.app_user)} LOGIN PASSWORD {quote_literal(args.app_password)}"
            )
            print(f"Reset the password of database user {args.app_user}.")
        else:
            print(f"Database user {args.app_user} already exists.")
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", args.database):
            await conn.execute(f"CREATE DATABASE {quote_ident(args.database)} OWNER {quote_ident(args.app_user)}")
            print(f"Created database {args.database}.")
        else:
            print(f"Database {args.database} already exists.")
    finally:
        await conn.close()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=5432)
    p.add_argument("--admin-user", default="postgres")
    p.add_argument("--admin-password", default=os.environ.get("PG_ADMIN_PASSWORD", ""))
    p.add_argument("--admin-database", default="postgres")
    p.add_argument("--app-user", default="mrunal_user")
    p.add_argument("--app-password", required=True)
    p.add_argument("--database", default="mrunal_printers")
    p.add_argument("--reset-password", action="store_true", help="also set the password of an existing user")
    return asyncio.run(run(p.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
