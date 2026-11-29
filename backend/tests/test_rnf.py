"""
Pruebas de Requisitos No Funcionales (Taller 6) - PAT.
Cada función lleva el ID del caso RNF de la matriz (CP-RNF-xx).
Se ejecutan junto con las demás:  pytest tests/ --cov=app
"""

import time
from datetime import timedelta

import pytest
from sqlmodel import select

from app.core.config import settings
from app.core.security import create_access_token
from app.layers.models.auth import User

CLAVE = "Clave123!"


# ---------------- RNF-04: contraseñas cifradas y con complejidad mínima ----------------


@pytest.mark.parametrize(
    "clave",
    [
        "Ab1!",  # menos de 8 caracteres
        "sinmayuscula1!",  # sin mayúscula
        "SinNumero!!",  # sin número
        "SinEspecial12",  # sin carácter especial
    ],
)
def test_CP_RNF_04_01_rechaza_contrasena_debil(client, clave):
    r = client.post(
        "/auth/register", json={"nombre": "Ana", "apellido": "Perez", "email": "debil@correo.com", "password": clave}
    )
    assert r.status_code == 400


def test_CP_RNF_04_02_contrasena_se_guarda_cifrada_con_bcrypt(client, db):
    r = client.post(
        "/auth/register", json={"nombre": "Ana", "apellido": "Perez", "email": "cifrada@correo.com", "password": CLAVE}
    )
    assert r.status_code == 201
    u = db.exec(select(User).where(User.email == "cifrada@correo.com")).first()
    assert u.password_hash != CLAVE
    assert u.password_hash.startswith("$2")  # prefijo de bcrypt


# ---------------- RNF-05: autenticación segura (JWT) ----------------


def test_CP_RNF_05_01_token_vencido_es_rechazado(client):
    token = create_access_token({"sub": "1"}, expires_delta=timedelta(minutes=-1))
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_CP_RNF_05_02_token_alterado_es_rechazado(client, crear_usuario):
    u = crear_usuario("ana@correo.com")
    token = u["headers"]["Authorization"].split(" ")[1]
    alterado = token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb")
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {alterado}"})
    assert r.status_code == 401


def test_CP_RNF_05_03_token_expira_en_maximo_60_minutos():
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES <= 60


# ---------------- RNF-06: protección contra SQL Injection ----------------


@pytest.mark.parametrize("clave", ["' OR '1'='1", "x'; DROP TABLE user;--"])
def test_CP_RNF_06_01_login_con_inyeccion_sql_no_entra(client, crear_usuario, clave):
    crear_usuario("ana@correo.com")
    r = client.post("/auth/login-json", json={"email": "ana@correo.com", "password": clave})
    assert r.status_code == 401
    # la base sigue funcionando: el usuario real todavía puede entrar
    ok = client.post("/auth/login-json", json={"email": "ana@correo.com", "password": CLAVE})
    assert ok.status_code == 200


# ---------------- RNF-03: consultas en menos de 2 segundos ----------------


@pytest.mark.parametrize("ruta", ["/servicios/", "/servicios/hospedajes", "/servicios/gastronomia/restaurantes"])
def test_CP_RNF_03_01_consulta_responde_en_menos_de_2_segundos(client, ruta):
    inicio = time.perf_counter()
    r = client.get(ruta)
    duracion = time.perf_counter() - inicio
    assert r.status_code == 200
    assert duracion < 2.0


# ---------------- RNF-16: documentación técnica de la API ----------------


def test_CP_RNF_16_01_openapi_documenta_todos_los_endpoints(client):
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert len(spec["paths"]) > 0
    for ruta, operaciones in spec["paths"].items():
        for metodo, op in operaciones.items():
            assert op.get("tags"), f"{metodo.upper()} {ruta} no tiene etiqueta de módulo"


# ---------------- RNF-20: protección de datos personales ----------------


def test_CP_RNF_20_01_la_api_no_expone_el_hash_de_la_contrasena(client, crear_usuario):
    u = crear_usuario("ana@correo.com")
    cuerpo = client.get("/auth/me", headers=u["headers"]).json()
    assert "password_hash" not in cuerpo
    assert "password" not in cuerpo
