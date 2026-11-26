"""API de laboratorio CORREGIDA (version v2).

Misma funcionalidad que app_vulnerable.py, con las correcciones de referencia.
Sirve para comprobar que las pruebas autorizadas pasan despues de aplicar una correccion.
"""
import hashlib
from collections import defaultdict
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .db import TOKENS, create_db

MAX_FAILED_LOGINS = 5


class LoginIn(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=100)


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=100)


class UserUpdateIn(BaseModel):
    # Lista blanca: "role" y "national_id" no se pueden modificar por esta ruta
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, max_length=100)
    email: Optional[str] = Field(default=None, max_length=100)


def create_app() -> FastAPI:
    app = FastAPI(title="Lab API v2 (corregida)", version="2.0")
    db = create_db()
    failed = defaultdict(int)

    def user_from_token(authorization: Optional[str]):
        if not authorization or not authorization.startswith("Bearer "):
            return None
        uid = TOKENS.get(authorization.split(" ", 1)[1])
        if uid is None:
            return None
        return db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()

    def require_user(authorization: Optional[str]):
        user = user_from_token(authorization)
        if user is None:
            raise HTTPException(401, "no autenticado")
        return user

    @app.post("/login")
    def login(body: LoginIn):
        if failed[body.username] >= MAX_FAILED_LOGINS:
            raise HTTPException(429, "demasiados intentos")
        row = db.execute("SELECT * FROM users WHERE username=?", (body.username,)).fetchone()
        hashed = "sha256$" + hashlib.sha256(body.password.encode()).hexdigest()
        # Mensaje unico: no revela si el usuario existe
        if row is None or hashed != row["password_hash"]:
            failed[body.username] += 1
            raise HTTPException(401, "credenciales invalidas")
        failed[body.username] = 0
        token = {1: "tok-alice", 2: "tok-bob", 3: "tok-admin"}[row["id"]]
        return {"token": token}

    @app.get("/orders/{order_id}")
    def get_order(order_id: int, authorization: Optional[str] = Header(None)):
        user = require_user(authorization)
        order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        # Ownership: si no es suya (y no es admin) responde 404 para no revelar existencia
        if order is None or (order["user_id"] != user["id"] and user["role"] != "admin"):
            raise HTTPException(404, "no encontrado")
        return dict(order)

    @app.post("/orders")
    def create_order(body: OrderIn, authorization: Optional[str] = Header(None)):
        user = require_user(authorization)
        cur = db.execute(
            "INSERT INTO orders (user_id, product_id, quantity) VALUES (?,?,?)",
            (user["id"], body.product_id, body.quantity),
        )
        db.commit()
        return {"id": cur.lastrowid, "quantity": body.quantity}

    @app.get("/users/{user_id}")
    def get_user(user_id: int, authorization: Optional[str] = Header(None)):
        user = require_user(authorization)
        if user["id"] != user_id and user["role"] != "admin":
            raise HTTPException(403, "prohibido")
        row = db.execute("SELECT id, name, email FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no encontrado")
        # Solo campos necesarios (sin password_hash ni national_id)
        return dict(row)

    @app.put("/users/{user_id}")
    def update_user(user_id: int, body: UserUpdateIn, authorization: Optional[str] = Header(None)):
        user = require_user(authorization)
        if user["id"] != user_id and user["role"] != "admin":
            raise HTTPException(403, "prohibido")
        for field, value in body.model_dump(exclude_none=True).items():
            db.execute(f"UPDATE users SET {field}=? WHERE id=?", (value, user_id))
        db.commit()
        row = db.execute("SELECT id, name, email FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row)

    @app.get("/admin/users")
    def admin_users(authorization: Optional[str] = Header(None)):
        user = require_user(authorization)
        if user["role"] != "admin":
            raise HTTPException(403, "prohibido")
        rows = db.execute("SELECT id, username, email, role FROM users").fetchall()
        return [dict(r) for r in rows]

    @app.get("/search")
    def search(q: str = ""):
        # Consulta parametrizada
        rows = db.execute(
            "SELECT id, name FROM products WHERE published=1 AND name LIKE ?", (f"%{q}%",)
        ).fetchall()
        return [dict(r) for r in rows]

    # El endpoint /debug/config fue eliminado

    return app
