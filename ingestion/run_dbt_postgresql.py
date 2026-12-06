import os
import sys
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]

config = dotenv_values(
    ROOT / ".env.postgres.dbt",
    interpolate=False
)

required = [
    "POSTGRES_HOST",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DATABASE"
]

if not all(config.get(key) for key in required):
    raise ValueError("Missing dbt configuration")

if not config["POSTGRES_USER"].startswith("atmosync_dbt_svc."):
    raise ValueError("Unexpected dbt account")

env = os.environ.copy()

for key in required:
    if key != "POSTGRES_PASSWORD":
        env[key] = config[key]

env["DBT_ENV_SECRET_POSTGRES_PASSWORD"] = config["POSTGRES_PASSWORD"]

command = [
    "dbt",
    *sys.argv[1:],
    "--project-dir", str(ROOT / "dbt"),
    "--profiles-dir", str(ROOT / "dbt/profiles_postgres"),
    "--target", "postgres"
]

result = subprocess.run(
    command,
    env=env,
    cwd=ROOT
)

raise SystemExit(result.returncode)