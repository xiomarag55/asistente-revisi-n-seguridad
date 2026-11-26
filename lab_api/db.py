"""Base de datos SINTETICA en memoria para la API de laboratorio.

Todos los datos son inventados. No representan personas ni organizaciones reales.
"""
import hashlib
import sqlite3


def _h(password: str) -> str:
    return "sha256$" + hashlib.sha256(password.encode()).hexdigest()


# Tokens de laboratorio (sinteticos) -> id de usuario
TOKENS = {
    "tok-alice": 1,
    "tok-bob": 2,
    "tok-admin": 3,
}

# Secretos FALSOS, solo para demostrar una fuga de configuracion
FAKE_SECRETS = {
    "DB_PASSWORD": "lab-fake-db-password",
    "JWT_SECRET": "lab-fake-jwt-secret",
    "API_KEY": "lab-fake-api-key-0000",
}


def create_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username TEXT UNIQUE,
            name TEXT,
            email TEXT,
            national_id TEXT,
            password_hash TEXT,
            role TEXT DEFAULT 'user'
        );
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            product_id INTEGER,
            quantity INTEGER
        );
        CREATE TABLE products (
            id INTEGER PRIMARY KEY,
            name TEXT,
            internal_cost REAL,
            published INTEGER DEFAULT 1
        );
        """
    )
    conn.executemany(
        "INSERT INTO users VALUES (?,?,?,?,?,?,?)",
        [
            (1, "alice", "Alice Lab", "alice@lab.test", "ID-0001", _h("alice-lab-pass"), "user"),
            (2, "bob", "Bob Lab", "bob@lab.test", "ID-0002", _h("bob-lab-pass"), "user"),
            (3, "admin", "Admin Lab", "admin@lab.test", "ID-0003", _h("admin-lab-pass"), "admin"),
        ],
    )
    conn.executemany(
        "INSERT INTO orders VALUES (?,?,?,?)",
        [(1, 1, 10, 2), (2, 2, 11, 1)],
    )
    conn.executemany(
        "INSERT INTO products VALUES (?,?,?,?)",
        [
            (10, "Cuaderno", 1.5, 1),
            (11, "Lapiz", 0.3, 1),
            (12, "Prototipo interno", 99.0, 0),  # no publicado
        ],
    )
    conn.commit()
    return conn
