#!/usr/bin/env python3
"""
dev_launch.py — Irish Grown local development launcher

Spins up a temporary PostgreSQL container via Docker, loads the schema and
seed data, starts the Flask dev server, and opens the marketplace in your
browser.  Everything is torn down cleanly on Ctrl+C.

Usage:
    python dev_launch.py

Requirements:
    - Docker running
    - uv (or a .venv with dependencies installed)
    - Port 5000 free (Flask) and 5433 free (temporary Postgres)
"""

import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT      = Path(__file__).parent
VENV_PYTHON = ROOT / ".venv" / "bin" / "python"
FLASK_PORT  = 5000
PG_PORT     = 5433          # host port for the temporary container
PG_PASSWORD = "devpassword"
PG_USER     = "irishgrown_app"
PG_DB       = "irish_grown"
CONTAINER   = "irish_grown_dev_db"

# ── Helpers ───────────────────────────────────────────────────────────────────

def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, **kwargs)

def banner(msg):
    print(f"\n\033[1;32m▶  {msg}\033[0m")

def info(msg):
    print(f"   {msg}")

def warn(msg):
    print(f"\033[33m   ⚠  {msg}\033[0m")

def wait_for_port(host, port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False

def psql(sql, **kwargs):
    env = {
        **os.environ,
        "PGPASSWORD": PG_PASSWORD,
    }
    run(
        ["psql", "-h", "127.0.0.1", "-p", str(PG_PORT),
         "-U", PG_USER, "-d", PG_DB, "-c", sql],
        env=env, **kwargs
    )

def psql_file(path, **kwargs):
    env = {**os.environ, "PGPASSWORD": PG_PASSWORD}
    run(
        ["psql", "-h", "127.0.0.1", "-p", str(PG_PORT),
         "-U", PG_USER, "-d", PG_DB, "-f", str(path)],
        env=env, **kwargs
    )

# ── Checks ────────────────────────────────────────────────────────────────────

def check_docker():
    try:
        run(["docker", "info"], capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("\033[31mError: Docker is not running. Please start Docker and try again.\033[0m")
        sys.exit(1)

def check_python():
    if not VENV_PYTHON.exists():
        print("\033[31mError: .venv not found. Run:  uv sync\033[0m")
        sys.exit(1)

def check_port_free(port, name):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            print(f"\033[31mError: Port {port} is already in use ({name}).\033[0m")
            sys.exit(1)
    except OSError:
        pass

# ── Docker Postgres ───────────────────────────────────────────────────────────

def start_postgres():
    banner("Starting temporary PostgreSQL container")
    # Remove any leftover container from a previous run
    subprocess.run(["docker", "rm", "-f", CONTAINER],
                   capture_output=True)
    run([
        "docker", "run", "--name", CONTAINER,
        "-e", f"POSTGRES_USER={PG_USER}",
        "-e", f"POSTGRES_PASSWORD={PG_PASSWORD}",
        "-e", f"POSTGRES_DB={PG_DB}",
        "-p", f"{PG_PORT}:5432",
        "-d", "postgres:16-alpine",
    ], capture_output=True)
    info(f"Container '{CONTAINER}' started, waiting for Postgres to accept connections…")
    if not wait_for_port("127.0.0.1", PG_PORT, timeout=45):
        print("\033[31mError: Postgres did not become ready in time.\033[0m")
        stop_postgres()
        sys.exit(1)
    # Extra wait for Postgres to fully initialise inside the container
    time.sleep(2)
    info("Postgres is ready.")

def load_schema_and_seed():
    banner("Loading schema and seed data")
    schema = ROOT / "schema.sql"
    seed   = ROOT / "seed.sql"
    if not schema.exists():
        print(f"\033[31mError: {schema} not found.\033[0m")
        stop_postgres()
        sys.exit(1)
    psql_file(schema, capture_output=True)
    info("schema.sql loaded.")
    if seed.exists():
        psql_file(seed, capture_output=True)
        info("seed.sql loaded.")
    else:
        warn("seed.sql not found — database will be empty.")

def stop_postgres():
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)

# ── Flask ─────────────────────────────────────────────────────────────────────

def build_env():
    import secrets
    env = {
        **os.environ,
        "APP_KEY":       secrets.token_hex(32),
        "DB_HOST":       "127.0.0.1",
        "DB_PORT":       str(PG_PORT),
        "DB_NAME":       PG_DB,
        "DB_USER":       PG_USER,
        "DB_PASSWORD":   PG_PASSWORD,
        "IMAGE_SERVER_URL": "http://localhost:3001",
        "RATELIMIT_ENABLED": "False",
        "FLASK_ENV":     "development",
    }
    return env

def start_flask(env):
    banner("Starting Flask development server")
    python = str(VENV_PYTHON)
    proc = subprocess.Popen(
        [python, "-m", "flask", "--app", "app", "run",
         "--port", str(FLASK_PORT), "--debug"],
        cwd=ROOT,
        env=env,
    )
    info(f"Flask PID {proc.pid}, waiting for port {FLASK_PORT}…")
    if not wait_for_port("127.0.0.1", FLASK_PORT, timeout=20):
        warn("Flask did not respond in time — check output above for errors.")
    return proc

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    flask_proc = None

    def shutdown(sig=None, frame=None):
        print("\n")
        banner("Shutting down…")
        if flask_proc:
            flask_proc.terminate()
            try:
                flask_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                flask_proc.kill()
            info("Flask stopped.")
        stop_postgres()
        info(f"Docker container '{CONTAINER}' removed.")
        print("\n\033[1;32mAll done. Bye!\033[0m\n")
        sys.exit(0)

    signal.signal(signal.SIGINT,  shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print("\n\033[1;37m╔══════════════════════════════════════╗")
    print("║   Irish Grown — Local Dev Launcher   ║")
    print("╚══════════════════════════════════════╝\033[0m")

    check_docker()
    check_python()
    check_port_free(PG_PORT,    "PostgreSQL container")
    check_port_free(FLASK_PORT, "Flask")

    start_postgres()
    load_schema_and_seed()

    env = build_env()
    flask_proc = start_flask(env)

    url = f"http://127.0.0.1:{FLASK_PORT}"
    banner(f"Opening {url}")
    warn("Image server is not running — product images won't load, but all other pages work fine.")
    info("Press Ctrl+C to stop Flask and remove the database container.\n")
    time.sleep(1)
    webbrowser.open(url)

    # Keep alive until signal
    flask_proc.wait()
    shutdown()

if __name__ == "__main__":
    main()
