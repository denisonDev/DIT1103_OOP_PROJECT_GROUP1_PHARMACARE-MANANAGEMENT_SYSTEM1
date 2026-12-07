"""Database configuration read from environment variables or a .env file.

No passwords live in the source code (Digital Public Goods: privacy & security).
"""
import os
from dataclasses import dataclass
from pathlib import Path


def load_env_file(path=".env"):
    """Load KEY=VALUE lines from a .env file into os.environ (if the file exists)."""
    file = Path(path)
    if not file.is_file():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class DBConfig:
    """Immutable connection settings."""
    host: str = "localhost"
    port: int = 5432
    dbname: str = "pharmacy_db"
    user: str = "postgres"
    password: str = ""

    @classmethod
    def from_env(cls):
        return cls(
            host=os.environ.get("PHARMACARE_DB_HOST", "localhost"),
            port=int(os.environ.get("PHARMACARE_DB_PORT", "5432")),
            dbname=os.environ.get("PHARMACARE_DB_NAME", "pharmacy_db"),
            user=os.environ.get("PHARMACARE_DB_USER", "postgres"),
            password=os.environ.get("PHARMACARE_DB_PASSWORD", ""),
        )

    def dsn(self):
        """Keyword arguments for psycopg2.connect (password omitted when empty)."""
        params = {"host": self.host, "port": self.port,
                  "dbname": self.dbname, "user": self.user}
        if self.password:
            params["password"] = self.password
        return params
