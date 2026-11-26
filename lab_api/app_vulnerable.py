"""API de laboratorio INTENCIONALMENTE VULNERABLE (version v1).

Solo para uso educativo en el taller, con datos sinteticos y sin exponerla a una red.
Cada fallo esta marcado con [VULN-XX] para que el equipo conozca la "verdad de referencia".
NO usar este codigo en ningun sistema real.
"""
import hashlib
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Request

from .db import FAKE_SECRETS, TOKENS, create_db


def create_app() -> FastAPI:
    app = FastAPI(title="Lab API v1 (vulnerable)", version="1.0")
    db = create_db()

    def user_from_token(authorization: Optional[str]):
        if not authorization or not authorization.startswith("Bearer "):
            return None
        uid = TOKENS.get(authorization.split(" ", 1)[1])
        if uid is None:
            return None
        return db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()

    @app.post("/login")
    async def login(request: Request):
        body = await request.json()
        row = db.execute("SELECT * FROM users WHERE username=?", (body.get("username"),)).fetchone()
        # [VULN-05] Mensajes distintos: permite enumerar usuarios validos
        if row is None:
            raise HTTPException(401, "usuario no existe")
        hashed = "sha256$" + hashlib.sha256(str(body.get("password")).encode()).hexdigest()
        # [VULN-06] Sin limite de intentos ni bloqueo: permite fuerza bruta
        if hashed != row["password_hash"]:
            raise HTTPException(401, "clave incorrecta")
        token = {1: "tok-alice", 2: "tok-bob", 3: "tok-admin"}[row["id"]]
        return {"token": token}

    @app.get("/orders/{order_id}")
    def get_order(order_id: int, authorization: Optional[str] = Header(None)):
        user = user_from_token(authorization)
        if user is None:
            raise HTTPException(401, "no autenticado")
        order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise HTTPException(404, "no encontrado")
        # [VULN-01] No se verifica que la orden pertenezca al usuario (BOLA / IDOR)
        return dict(order)

    @app.post("/orders")
    async def create_order(request: Request, authorization: Optional[str] = Header(None)):
        user = user_from_token(authorization)
        if user is None:
            raise HTTPException(401, "no autenticado")
        body = await request.json()
        # [VULN-03] Sin validacion de tipos ni rangos (cantidad negativa o enorme)
        cur = db.execute(
            "INSERT INTO orders (user_id, product_id, quantity) VALUES (?,?,?)",
            (user["id"], body.get("product_id"), body.get("quantity")),
        )
        db.commit()
        return {"id": cur.lastrowid, "quantity": body.get("quantity")}

    @app.get("/users/{user_id}")
    def get_user(user_id: int, authorization: Optional[str] = Header(None)):
        user = user_from_token(authorization)
        if user is None:
            raise HTTPException(401, "no autenticado")
        row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no encontrado")
        # [VULN-02] Devuelve la fila completa: password_hash y national_id expuestos
        return dict(row)

    @app.put("/users/{user_id}")
    async def update_user(user_id: int, request: Request, authorization: Optional[str] = Header(None)):
        user = user_from_token(authorization)
        if user is None:
            raise HTTPException(401, "no autenticado")
        body = await request.json()
        # [VULN-08] Asignacion masiva: acepta cualquier campo (incluido "role")
        for field, value in body.items():
            if field in {"name", "email", "role", "national_id"}:
                db.execute(f"UPDATE users SET {field}=? WHERE id=?", (value, user_id))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return {"id": row["id"], "name": row["name"], "email": row["email"], "role": row["role"]}

    @app.get("/admin/users")
    def admin_users():
        # [VULN-04] Sin autenticacion ni verificacion de rol en un endpoint administrativo
        rows = db.execute("SELECT id, username, email, role FROM users").fetchall()
        return [dict(r) for r in rows]

    @app.get("/search")
    def search(q: str = ""):
        # [VULN-07] Concatenacion directa de la entrada en SQL (inyeccion SQL)
        query = f"SELECT id, name FROM products WHERE published=1 AND name LIKE '%{q}%'"
        try:
            rows = db.execute(query).fetchall()
        except Exception as exc:
            raise HTTPException(500, f"error SQL: {exc}")
        return [dict(r) for r in rows]

    @app.get("/debug/config")
    def debug_config():
        # [VULN-09] Endpoint de depuracion expuesto que devuelve secretos
        return FAKE_SECRETS

    return app
