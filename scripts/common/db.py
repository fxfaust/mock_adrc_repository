"""Connection helpers for the mock REDCap (Postgres) and Olink (MySQL) databases.

Host/port/credentials come from environment variables (via .env locally, see
.env.example) so the same scripts work both run locally (against localhost,
per docker-compose port mappings) and inside the cron-runner container
(against the compose service names).
"""

import mysql.connector
import psycopg2
from tenacity import retry, stop_after_attempt, wait_exponential

from common.env import require_env

# kwargs for tenacity decorator
_RETRY = dict(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    reraise=True, # reraise original exception instead of tenacity 'retry' error
)


@retry(**_RETRY) # unpack _RETRY dict as kwargs for tenacity decorator function
def get_redcap_conn():
    return psycopg2.connect(
        host=require_env("REDCAP_DB_HOST"),
        port=int(require_env("REDCAP_DB_PORT")),
        dbname=require_env("REDCAP_DB_NAME"),
        user=require_env("REDCAP_DB_USER"),
        password=require_env("REDCAP_DB_PASSWORD"),
    )


@retry(**_RETRY)
def get_olink_conn():
    return mysql.connector.connect(
        host=require_env("OLINK_DB_HOST"),
        port=int(require_env("OLINK_DB_PORT")),
        database=require_env("OLINK_DB_NAME"),
        user=require_env("OLINK_DB_USER"),
        password=require_env("OLINK_DB_PASSWORD"),
    )
