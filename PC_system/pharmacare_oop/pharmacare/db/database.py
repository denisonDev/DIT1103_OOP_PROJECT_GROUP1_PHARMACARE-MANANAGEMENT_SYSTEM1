"""PostgreSQL connection wrapper (Task 7) using psycopg2.

All SQL is executed with parameters (%s), never by gluing user text into the
query, which prevents SQL injection.
"""
from contextlib import contextmanager

from ..exceptions import DatabaseError

try:                                    # the demo and unit tests work without psycopg2
    import psycopg2
    import psycopg2.extras
except ImportError:                     # pragma: no cover
    psycopg2 = None


class Database:
    def __init__(self, config):
        self.config = config
        self._conn = None

    # ---- connection --------------------------------------------------------
    def connect(self):
        if psycopg2 is None:
            raise DatabaseError("The 'psycopg2' package is not installed. "
                                "Run:  pip install -r requirements.txt")
        try:
            self._conn = psycopg2.connect(connect_timeout=5, **self.config.dsn())
        except psycopg2.Error as exc:
            c = self.config
            raise DatabaseError(f"Could not connect to PostgreSQL ({c.host}:{c.port}/{c.dbname}): "
                                f"{self._message(exc)}") from exc

    @property
    def connected(self):
        return self._conn is not None and not self._conn.closed

    def close(self):
        if self.connected:
            self._conn.close()

    @staticmethod
    def _message(exc):
        """Clean error text (for RAISE EXCEPTION in triggers this is the trigger's own message)."""
        diag = getattr(exc, "diag", None)
        primary = getattr(diag, "message_primary", None) if diag else None
        return (primary or str(exc)).strip()

    # ---- running SQL ---------------------------------------------------------
    @contextmanager
    def cursor(self):
        """Transaction scope: commit on success, roll back on any error."""
        if not self.connected:
            self.connect()
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            yield cur
            self._conn.commit()
        except psycopg2.Error as exc:
            self._conn.rollback()
            raise DatabaseError(self._message(exc)) from exc
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cur.close()

    def execute(self, query, params=None, fetch=None):
        """Run one statement.  fetch='all' -> list of dicts, 'one' -> dict/None, None -> row count."""
        with self.cursor() as cur:
            cur.execute(query, params)
            if fetch == "all":
                return [dict(row) for row in cur.fetchall()]
            if fetch == "one":
                row = cur.fetchone()
                return dict(row) if row else None
            return cur.rowcount
