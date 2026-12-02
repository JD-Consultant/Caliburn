"""Configure Compose connections and initialize a newly created local database."""

import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import psycopg

DATABASE = "CALIBURN_REBUILD_DATABASE_URL"
CHECKPOINT = "CALIBURN_REBUILD_AGENT_CHECKPOINT_CONNINFO"
AGENT = "CALIBURN_REBUILD_AGENT_CONFIG"
MIGRATE = ["-m", "caliburn.migrate", "upgrade", "head"]
MIGRATE_HELP = "docker compose run --rm app python -m caliburn.migrate upgrade head"


def configure_agent() -> None:
    key = os.environ.pop("CALIBURN_QUICKSTART_OPENAI_API_KEY", "")
    if not key:
        return
    os.environ.setdefault("OPENAI_API_KEY", key)
    if os.environ["OPENAI_API_KEY"] and AGENT not in os.environ:
        local = Path("/opt/caliburn/local/agent.json")
        os.environ[AGENT] = (
            str(local) if local.is_file() else "/opt/caliburn/agent.example.json"
        )


def prepare_server(conninfo: str, checkpoints: str) -> None:
    from caliburn.status import checkpoint_status, database_status

    with psycopg.connect(conninfo, connect_timeout=5, autocommit=True) as database:
        # Hold the lock until disconnect, including across the durable install marker.
        database.execute(
            "SELECT pg_advisory_lock(hashtext('caliburn:docker:first-install'))"
        )
        pending, installing, has_objects, has_checkpoints = database.execute(
            """SELECT to_regnamespace('caliburn_docker_install_pending') IS NOT NULL,
                      to_regnamespace('caliburn_docker_install_started') IS NOT NULL,
                      EXISTS (SELECT FROM pg_class
                              WHERE relnamespace IN (to_regnamespace('public'),
                                                     to_regnamespace('agent_checkpoints'))),
                      to_regclass('agent_checkpoints.checkpoint_migrations')
                          IS NOT NULL"""
        ).fetchone()
        if pending:
            if has_objects:
                # A native migration or restore already populated this cluster.
                database.execute("DROP SCHEMA caliburn_docker_install_pending")
            else:
                # Allow retries if interrupted between Alembic and Saver migrations.
                database.execute(
                    "ALTER SCHEMA caliburn_docker_install_pending "
                    "RENAME TO caliburn_docker_install_started"
                )
                installing = True
        if (not installing or has_objects) and (
            database_status(os.environ[DATABASE])["status"] != "ready"
        ):
            raise SystemExit(f"Database upgrade required. Run: {MIGRATE_HELP}")
        if installing:
            # A separately configured checkpoint store has its own upgrade procedure.
            subprocess.run(
                [sys.executable, *MIGRATE, "--with-checkpoints"],
                env={DATABASE: os.environ[DATABASE], CHECKPOINT: checkpoints},
                check=True,
            )
            database.execute("DROP SCHEMA caliburn_docker_install_started")

    if CHECKPOINT not in os.environ and (
        installing or has_checkpoints or os.environ.get(AGENT)
    ):
        os.environ[CHECKPOINT] = checkpoints
        if checkpoint_status(checkpoints, required=True)["status"] != "ready":
            raise SystemExit(
                f"Checkpoint setup required. Run: {MIGRATE_HELP} --with-checkpoints"
            )


def configure_compose(command: list[str], password_file: str) -> None:
    password = (
        os.environ.pop("CALIBURN_POSTGRES_PASSWORD", "")
        or Path(password_file).read_text()
    )
    address = f"caliburn:{quote(password, safe='')}@postgres:5432/caliburn"
    conninfo = f"postgresql://{address}"
    checkpoints = f"{conninfo}?options=-csearch_path%3Dagent_checkpoints"
    os.environ[DATABASE] = f"postgresql+psycopg://{address}"
    configure_agent()
    if command[1:3] == ["-m", "caliburn.server"]:
        prepare_server(conninfo, checkpoints)
    elif CHECKPOINT not in os.environ:
        os.environ[CHECKPOINT] = checkpoints
        if (
            command[1:3] == ["-m", "caliburn.migrate"]
            and "--with-checkpoints" in command[3:]
        ):
            with psycopg.connect(conninfo, connect_timeout=5) as database:
                database.execute("CREATE SCHEMA IF NOT EXISTS agent_checkpoints")


if __name__ == "__main__":
    command = sys.argv[1:]
    if password_file := os.environ.pop("CALIBURN_POSTGRES_PASSWORD_FILE", ""):
        try:
            configure_compose(command, password_file)
        except psycopg.Error:
            raise SystemExit(
                "Cannot prepare the Compose database. "
                "Check the PostgreSQL service and its saved password."
            ) from None
    os.execvp(command[0], command)
