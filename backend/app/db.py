from contextlib import contextmanager
import json
import logging

import psycopg
from psycopg.rows import dict_row

from backend.app.config import get_settings


@contextmanager
def connection():
    try:
        conn = psycopg.connect(get_settings().database_url, row_factory=dict_row, connect_timeout=5)
    except psycopg.OperationalError:
        logging.getLogger("rag").error(json.dumps({"event": "database_connection_failed"}))
        raise
    with conn:
        yield conn