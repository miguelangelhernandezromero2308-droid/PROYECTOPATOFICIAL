"""
Pruebas adicionales de cobertura (Taller 6) - Parte 4:
hospedajes y servicios del proveedor, imágenes, documentos, proveedores,
reseñas, solicitudes de proveedor y seguridad de sesión.
"""

import io
from datetime import timedelta

import pytest

from app.core.security import create_access_token
from app.layers.business import documento_service, servicio_imagen_service

CLAVE = "Clave123!"
HOTEL = {"nombre": "Hotel Sol", "descripcion": "Frente al mar", "id_tp_turi": 1, "id_gama": 1, "id_ubi": 1}
HABITACION = {
    "nom_unidad": "Hab 101",
    "capacidad_personas": 2,
    "vlr_noche": 120000,
    "horario_checkin": "14:00",
    "horario_checkout": "12:00",
}


# ======================================================================
# Hospedajes y servicios del proveedor
# ======================================================================


def test_hospedaje_ciclo_completo(client, proveedor_total, base_servicios):
    h = proveedor_total()["headers"]
    r = client.post("/servicios/hospedajes/base", headers=h, json=HOTEL)
    assert r.status_code in (200, 201), r.text
    id_s = r.json()["id_servicio"]
    e = client.post(f"/servicios/hospedajes/{id_s}/espacios", headers=h, json=HABITACION)
    assert e.status_code in (200, 201), e.text
    id_h = e.json()["id_hospedaje"]

    publico = client.get("/servicios/hospedajes").json()
    assert publico[0]["habitaciones_disponibles"][0]["nom_unidad"] == "Hab 101"
    todos = client.get("/servicios/").json()
    assert todos[0]["gama_nombre"] == "Media" and todos[0]["imagen_principal"] is None

    assert (
        client.put(
            f"/servicios/hospedajes/base/{id_s}", headers=h, json={"nombre": "Hotel Luna", "id_gama": 1}
        ).status_code
        == 200
    )
    up = client.put(
        f"/servicios/hospedajes/espacios/{id_h}",
        headers=h,
        json={**HABITACION, "nom_unidad": "Hab 102", "vlr_noche": 150000},
    )
    assert up.status_code == 200

    mis = client.get("/servicios/mis-servicios", headers=h).json()
    assert mis[0]["tipo_servicio_nombre"] == "Servicio" and mis[0]["sub_items"][0]["nom_unidad"] == "Hab 102"
    d = client.patch(f"/servicios/{id_s}/disponibilidad", headers=h, json={"disponibilidad": False})
    assert d.status_code == 200 and d.json()["disponibilidad"] is False

    assert client.delete(f"/servicios/hospedajes/espacios/{id_h}", headers=h).status_code == 200
    assert client.delete(f"/servicios/hospedajes/base/{id_s}", headers=h).status_code == 200


def test_hospedaje_errores_de_propiedad_y_existencia(client, proveedor_total, crear_usuario, base_servicios):
    prov = proveedor_total("p1@correo.com")["headers"]
    otro = proveedor_total("p2@correo.com")["headers"]
    id_s = client.post("/servicios/hospedajes/base", headers=prov, json=HOTEL).json()["id_servicio"]
    id_h = client.post(f"/servicios/hospedajes/{id_s}/espacios", headers=prov, json=HABITACION).json()["id_hospedaje"]

    assert client.post("/servicios/hospedajes/999/espacios", headers=prov, json=HABITACION).status_code == 404
    assert client.post(f"/servicios/hospedajes/{id_s}/espacios", headers=otro, json=HABITACION).status_code == 404
    assert client.put("/servicios/hospedajes/base/999", headers=prov, json={"nombre": "x"}).status_code == 404
    assert client.put(f"/servicios/hospedajes/base/{id_s}", headers=otro, json={"nombre": "x"}).status_code == 404
    assert client.delete("/servicios/hospedajes/base/999", headers=prov).status_code == 404
    assert client.delete(f"/servicios/hospedajes/base/{id_s}", headers=otro).status_code == 404

    assert client.put("/servicios/hospedajes/espacios/999", headers=prov, json={"nom_unidad": "x"}).status_code == 404
    assert (
        client.put(f"/servicios/hospedajes/espacios/{id_h}", headers=otro, json={"nom_unidad": "x"}).status_code == 403
    )
    assert client.delete("/servicios/hospedajes/espacios/999", headers=prov).status_code == 404
    assert client.delete(f"/servicios/hospedajes/espacios/{id_h}", headers=otro).status_code == 403

    assert (
        client.patch(f"/servicios/{id_s}/disponibilidad", headers=otro, json={"disponibilidad": False}).status_code
        == 404
    )
    sin_perfil = crear_usuario("sp@correo.com", rol=3)["headers"]
    assert client.get("/servicios/mis-servicios", headers=sin_perfil).status_code == 403
    assert (
        client.patch(f"/servicios/{id_s}/disponibilidad", headers=sin_perfil, json={"disponibilidad": True}).status_code
        == 403
    )


def test_mis_servicios_incluye_el_detalle_de_cada_tipo(client, proveedor_total, base_servicios):
    h = proveedor_total()["headers"]
    base = {"nombre": "S", "descripcion": "d", "id_tp_turi": 1, "id_gama": 1, "id_ubi": 1}
    client.post("/servicios/recreacion/", headers=h, json={**base, "nom_actividad": "Rafting", "vlr_persona": 1000})
    client.post(
        "/servicios/transporte/", headers=h,
        json={**base, "tipo_vehiculo": "Bus", "capacidad_pasajeros": 10, "vlr_km": 1, "tarifa_base": 1},
    )  # fmt: skip
    client.post(
        "/servicios/guias/", headers=h,
        json={**base, "nombre_tour": "T", "vlr_tour": 1, "duracion_horas": 1, "capacidad_grupo": 1},
    )  # fmt: skip
    client.post("/servicios/gastronomia/restaurantes/base", headers=h, json=base)
    mis = client.get("/servicios/mis-servicios", headers=h).json()
    assert len(mis) == 4
    assert {m["id_tp_serv"] for m in mis} == {2, 3, 4, 5}
    assert all(m["detalle"] is not None for m in mis if m["id_tp_serv"] in (3, 4, 5))


# ======================================================================
# Imágenes de servicios (los archivos se guardan en una carpeta temporal)
# ======================================================================


@pytest.fixture
def carpeta_imagenes(tmp_path, monkeypatch):
    monkeypatch.setattr(servicio_imagen_service, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


def _foto(nombre="foto.png", contenido=b"\x89PNG-falso"):
    return {"archivo": (nombre, io.BytesIO(contenido), "image/png")}


def test_imagenes_subir_listar_y_eliminar(client, proveedor_total, crear_usuario, base_servicios, carpeta_imagenes):
    h = proveedor_total()["headers"]
    id_s = client.post("/servicios/hospedajes/base", headers=h, json=HOTEL).json()["id_servicio"]
    primera = client.post(f"/servicio-imagenes/{id_s}", headers=h, files=_foto())
    assert primera.status_code == 200, primera.text
    assert primera.json()["es_principal"] is True  # la primera imagen es la portada
    segunda = client.post(
        f"/servicio-imagenes/{id_s}", headers=h, files=_foto("otra.jpg"), data={"es_principal": "false"}
    )
    assert segunda.json()["es_principal"] is False
    assert len(list(carpeta_imagenes.iterdir())) == 2
    assert client.get("/servicios/").json()[0]["imagen_principal"].startswith("/static/servicios/")
    assert client.get("/servicios/mis-servicios", headers=h).json()[0]["imagen_principal"] is not None
    assert client.delete(f"/servicio-imagenes/{segunda.json()['id_img']}", headers=h).status_code == 200
    # no se puede dejar el destino sin portada
    assert client.delete(f"/servicio-imagenes/{primera.json()['id_img']}", headers=h).status_code == 400


def test_imagenes_validaciones(client, proveedor_total, crear_usuario, base_servicios, carpeta_imagenes, monkeypatch):
    h = proveedor_total("p1@correo.com")["headers"]
    otro = proveedor_total("p2@correo.com")["headers"]
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    id_s = client.post("/servicios/hospedajes/base", headers=h, json=HOTEL).json()["id_servicio"]

    assert client.post("/servicio-imagenes/999", headers=h, files=_foto()).status_code == 404
    assert client.post(f"/servicio-imagenes/{id_s}", headers=otro, files=_foto()).status_code == 403
    assert client.post(f"/servicio-imagenes/{id_s}", headers=h, files=_foto("virus.exe")).status_code == 400
    assert client.post(f"/servicio-imagenes/{id_s}", headers=h, files=_foto("sinextension")).status_code == 400
    monkeypatch.setattr(servicio_imagen_service, "MAX_TAMANO_BYTES", 5)
    assert client.post(f"/servicio-imagenes/{id_s}", headers=h, files=_foto(contenido=b"123456789")).status_code == 400
    monkeypatch.setattr(servicio_imagen_service, "MAX_TAMANO_BYTES", 5 * 1024 * 1024)

    # el administrador sí puede subir imágenes a cualquier servicio
    assert client.post(f"/servicio-imagenes/{id_s}", headers=admin, files=_foto()).status_code == 200
    # límite de 10 fotos
    monkeypatch.setattr(servicio_imagen_service, "MAX_IMAGENES_POR_SERVICIO", 1)
    assert client.post(f"/servicio-imagenes/{id_s}", headers=h, files=_foto()).status_code == 400
    assert client.delete("/servicio-imagenes/999", headers=h).status_code == 404


def test_eliminar_imagen_de_un_servicio_borrado(client, proveedor_total, base_servicios, carpeta_imagenes, db):
    from app.layers.models.servicio_imagen import ServicioImagen

    h = proveedor_total()["headers"]
    db.add(ServicioImagen(id_servicio=999, ruta_url="/static/servicios/x.png", tipo_arch="png"))
    db.commit()
    assert client.delete("/servicio-imagenes/1", headers=h).status_code == 404


# ======================================================================
# Documentos y proveedores (administración)
# ======================================================================


@pytest.fixture
def carpeta_documentos(tmp_path, monkeypatch):
    monkeypatch.setattr(documento_service, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


def test_documentos_subir_listar_y_revisar(client, crear_usuario, carpeta_documentos):
    turista = crear_usuario("t@correo.com")["headers"]
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    pdf = {"archivo": ("rut.pdf", io.BytesIO(b"%PDF"), "application/pdf")}
    ok = client.post("/documentos/", headers=turista, data={"tipo_doc": "RUT"}, files=pdf)
    assert ok.status_code == 200, ok.text
    assert ok.json()["estado"] == "PENDIENTE"
    exe = {"archivo": ("rut.exe", io.BytesIO(b"x"), "application/octet-stream")}
    malo = client.post("/documentos/", headers=turista, data={"tipo_doc": "RUT"}, files=exe)
    assert malo.status_code == 400
    assert len(client.get("/documentos/mis-documentos", headers=turista).json()) == 1
    assert len(client.get("/documentos/?estado=PENDIENTE", headers=admin).json()) == 1
    assert client.get("/documentos/", headers=turista).status_code == 403
    id_doc = ok.json()["id_doc"]
    rev = client.put(f"/documentos/{id_doc}/estado", headers=admin, json={"estado": "aprobado"})
    assert rev.status_code == 200 and rev.json()["estado"] == "APROBADO"
    assert client.put(f"/documentos/{id_doc}/estado", headers=admin, json={"estado": "QUIZAS"}).status_code == 400
    assert client.put("/documentos/999/estado", headers=admin, json={"estado": "APROBADO"}).status_code == 404


def test_proveedores_consulta_y_cambio_de_estado(client, proveedor_total, crear_usuario, db):
    prov = proveedor_total()
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    id_p = prov["id_prov"]
    assert len(client.get("/proveedores/").json()) == 1
    assert len(client.get("/proveedores/?estado=ACTIVO", headers=admin).json()) == 1
    assert client.get(f"/proveedores/{id_p}").json()["estado"] == "ACTIVO"
    assert client.get("/proveedores/999").status_code == 404
    perfil = client.get("/proveedores/mi-perfil", headers=prov["headers"]).json()
    assert perfil["id_prov"] == id_p and len(perfil["tipos_servicio_autorizados"]) == 0  # sin catálogo cargado
    r = client.put(f"/proveedores/{id_p}/estado", headers=admin, json={"estado": "suspendido"})
    assert r.status_code == 200 and r.json()["estado"] == "SUSPENDIDO"
    assert client.put(f"/proveedores/{id_p}/estado", headers=admin, json={"estado": "XX"}).status_code == 400
    assert client.put("/proveedores/999/estado", headers=admin, json={"estado": "ACTIVO"}).status_code == 404
    sin_perfil = crear_usuario("sp@correo.com", rol=3)["headers"]
    assert client.get("/proveedores/mi-perfil", headers=sin_perfil).status_code == 404
    assert (
        client.put(f"/proveedores/{id_p}/estado", headers=prov["headers"], json={"estado": "ACTIVO"}).status_code == 403
    )


# ======================================================================
# Reseñas
# ======================================================================


def test_resena_validaciones_de_texto(client, crear_usuario, servicio):
    u = crear_usuario()["headers"]
    s = servicio()
    corta = client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 5, "comentario": "Muy bueno"})
    assert corta.status_code == 400 and "20 caracteres" in corta.json()["detail"]
    espacios = client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 5, "comentario": " " * 30})
    assert espacios.status_code == 400
    solo_estrellas = client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 4, "comentario": ""})
    assert solo_estrellas.status_code == 201
    exacta = client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 4, "comentario": "x" * 20})
    assert exacta.status_code == 201  # exactamente 20 caracteres es válido
    larga = client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 4, "comentario": "x" * 1001})
    assert larga.status_code == 400
    assert client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 6}).status_code == 400
    assert client.post("/resenas/", headers=u, json={"id_servicio": 999, "clf_general": 5}).status_code == 404


def test_resena_mia_y_panel_del_proveedor(client, proveedor_total, crear_usuario, db, base_servicios):
    from app.layers.models.servicio import Servicio

    prov = proveedor_total()
    turista = crear_usuario("t@correo.com")["headers"]
    s = Servicio(
        nombre="Hotel", descripcion="x", id_tp_serv=1, id_tp_turi=1, id_gama=1, id_prov=prov["id_prov"], id_ubi=1
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    assert client.get(f"/resenas/servicio/{s.id_servicio}/mia", headers=turista).json() is None
    texto = "Una experiencia excelente, todo estuvo muy limpio."
    client.post(
        "/resenas/", headers=turista, json={"id_servicio": s.id_servicio, "clf_general": 5, "comentario": texto}
    )
    assert client.get(f"/resenas/servicio/{s.id_servicio}/mia", headers=turista).json()["clf_general"] == 5
    # reseñar de nuevo actualiza la existente
    otra = client.post(
        "/resenas/", headers=turista, json={"id_servicio": s.id_servicio, "clf_general": 3, "comentario": texto}
    )
    assert "actualizada" in otra.json()["mensaje"]

    h = prov["headers"]
    lista = client.get("/resenas/mis-servicios", headers=h).json()
    assert lista[0]["clf_general"] == 3 and lista[0]["criterios"] == []
    id_r = lista[0]["id_resena"]
    r = client.patch(f"/resenas/{id_r}/responder", headers=h, json={"respuesta_proveedor": " Gracias por visitarnos "})
    assert r.status_code == 200 and r.json()["respuesta_proveedor"] == "Gracias por visitarnos"
    assert client.patch(f"/resenas/{id_r}/responder", headers=h, json={"respuesta_proveedor": "  "}).status_code == 400
    assert client.patch("/resenas/999/responder", headers=h, json={"respuesta_proveedor": "Hola"}).status_code == 404
    otro = proveedor_total("otro@correo.com")["headers"]
    assert (
        client.patch(f"/resenas/{id_r}/responder", headers=otro, json={"respuesta_proveedor": "Hola"}).status_code
        == 403
    )
    sin_perfil = crear_usuario("sp@correo.com", rol=3)["headers"]
    assert client.get("/resenas/mis-servicios", headers=sin_perfil).status_code == 403
    assert (
        client.patch(f"/resenas/{id_r}/responder", headers=sin_perfil, json={"respuesta_proveedor": "Hola"}).status_code
        == 403
    )


def test_detalles_de_resena_ciclo_completo_y_errores(client, crear_usuario, servicio):
    u = crear_usuario()["headers"]
    s = servicio()
    client.post("/resenas/", headers=u, json={"id_servicio": s, "clf_general": 4, "comentario": "x" * 25})
    id_resena = client.get(f"/resenas/servicio/{s}").json()["resenas"][0]["id_resena"]
    r = client.post("/detalles-resena", json={"id_resena": id_resena, "criterio": " Limpieza ", "calificacion": 4.55})
    assert r.status_code == 201, r.text
    id_d = r.json()["id_detalle_resena"]
    assert r.json()["criterio"] == "Limpieza"
    assert len(client.get(f"/detalles-resena/resena/{id_resena}").json()) == 1
    assert client.get(f"/detalles-resena/{id_d}").json()["criterio"] == "Limpieza"
    up = client.put(f"/detalles-resena/{id_d}", json={"criterio": "Atención", "calificacion": 5})
    assert up.status_code == 200 and up.json()["calificacion"] == 5
    assert (
        client.post("/detalles-resena", json={"id_resena": id_resena, "criterio": "x", "calificacion": 9}).status_code
        == 400
    )
    assert (
        client.post("/detalles-resena", json={"id_resena": id_resena, "criterio": "  ", "calificacion": 3}).status_code
        == 400
    )
    assert (
        client.post("/detalles-resena", json={"id_resena": 999, "criterio": "x", "calificacion": 3}).status_code == 404
    )
    assert client.get("/detalles-resena/resena/999").status_code == 404
    assert client.get("/detalles-resena/999").status_code == 404
    assert client.put("/detalles-resena/999", json={"criterio": "x"}).status_code == 404
    assert client.put(f"/detalles-resena/{id_d}", json={"calificacion": 0}).status_code == 400
    assert client.delete(f"/detalles-resena/{id_d}").status_code == 200
    assert client.delete(f"/detalles-resena/{id_d}").status_code == 404


# ======================================================================
# Solicitudes de proveedor y condiciones de servicio
# ======================================================================


def _solicitud(nit="900123456", **extra):
    datos = {
        "nit": nit,
        "razon_social": "Hoteles SAS",
        "telefono_contacto": "3001234567",
        "cuenta_bancaria": "123456789",
        "banco": "Bancolombia",
        "tipos_servicio_ids": [1],
    }
    datos.update(extra)
    return datos


def test_solicitud_proveedor_validaciones(client, crear_usuario, proveedor_total):
    t = crear_usuario("t@correo.com")["headers"]
    assert client.post("/solicitudes-proveedor/", headers=t, json=_solicitud(tipos_servicio_ids=[])).status_code == 400
    assert client.post("/solicitudes-proveedor/", headers=t, json=_solicitud()).status_code == 200
    assert (
        client.post("/solicitudes-proveedor/", headers=t, json=_solicitud(nit="800")).status_code == 400
    )  # ya en revisión
    otro = crear_usuario("otro@correo.com")["headers"]
    assert client.post("/solicitudes-proveedor/", headers=otro, json=_solicitud()).status_code == 400  # NIT repetido
    ya_prov = proveedor_total()["headers"]
    assert client.post("/solicitudes-proveedor/", headers=ya_prov, json=_solicitud(nit="700")).status_code == 400


def test_revision_de_solicitudes_aprobar_rechazar_y_errores(client, crear_usuario):
    t = crear_usuario("t@correo.com")
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    sol = client.post(
        "/solicitudes-proveedor/", headers=t["headers"], json=_solicitud(tipos_servicio_ids=[1, 2])
    ).json()
    id_sp = sol["id_sp"]
    assert len(client.get("/solicitudes-proveedor/", headers=admin).json()) == 1
    assert (
        client.put(f"/solicitudes-proveedor/{id_sp}/revision", headers=admin, json={"estado": "TAL VEZ"}).status_code
        == 400
    )
    assert (
        client.put("/solicitudes-proveedor/999/revision", headers=admin, json={"estado": "APROBADA"}).status_code == 404
    )
    ok = client.put(
        f"/solicitudes-proveedor/{id_sp}/revision",
        headers=admin,
        json={"estado": "APROBADA", "observaciones": "Todo en regla"},
    )
    assert ok.status_code == 200
    assert (
        client.put(f"/solicitudes-proveedor/{id_sp}/revision", headers=admin, json={"estado": "APROBADA"}).status_code
        == 400
    )
    # rechazar luego de aprobar revoca el rol de proveedor
    rech = client.put(f"/solicitudes-proveedor/{id_sp}/revision", headers=admin, json={"estado": "RECHAZADA"})
    assert rech.status_code == 200
    login = client.post("/auth/login-json", json={"email": "t@correo.com", "password": CLAVE})
    nuevo = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/auth/me", headers=nuevo).json()["id_rol"] == 1
    # aprobar otra vez reutiliza el perfil de proveedor ya existente
    de_nuevo = client.put(f"/solicitudes-proveedor/{id_sp}/revision", headers=admin, json={"estado": "APROBADA"})
    assert de_nuevo.status_code == 200


def test_condiciones_de_servicio_asignar_y_quitar(client, proveedor_total, crear_usuario, base_servicios):
    prov = proveedor_total("p1@correo.com")["headers"]
    otro = proveedor_total("p2@correo.com")["headers"]
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    pol = client.post("/politicas/", headers=admin, json={"nombre": "P", "descripcion": "d"}).json()["id_poli"]
    cond = client.post(
        "/condiciones/", headers=admin, json={"nombre": "C", "descripcion": "d", "tipo": "USO", "id_poli": pol}
    ).json()["id_condi"]
    id_s = client.post("/servicios/hospedajes/base", headers=prov, json=HOTEL).json()["id_servicio"]
    r = client.post("/servicio-condiciones/", headers=prov, json={"id_servicio": id_s, "id_condi": cond})
    assert r.status_code == 200, r.text
    assert (
        client.post("/servicio-condiciones/", headers=otro, json={"id_servicio": id_s, "id_condi": cond}).status_code
        == 403
    )
    assert client.delete("/servicio-condiciones/999", headers=prov).status_code == 404
    assert client.delete(f"/servicio-condiciones/{r.json()['id_servicio_condi']}", headers=otro).status_code == 403
    assert client.delete(f"/servicio-condiciones/{r.json()['id_servicio_condi']}", headers=prov).status_code == 200


# ======================================================================
# Autenticación: casos que faltaban
# ======================================================================


def test_registro_con_correo_repetido_es_rechazado(client, crear_usuario):
    crear_usuario("ana@correo.com")
    datos = {"nombre": "Ana", "apellido": "Perez", "email": "ANA@correo.com", "password": CLAVE}
    assert client.post("/auth/register", json=datos).status_code == 400


def test_cambiar_contrasena(client, crear_usuario):
    u = crear_usuario("ana@correo.com")["headers"]
    base = "/auth/change-password"
    assert (
        client.put(base, headers=u, json={"current_password": "Incorrecta1!", "new_password": "Nueva456!"}).status_code
        == 400
    )
    assert client.put(base, headers=u, json={"current_password": CLAVE, "new_password": CLAVE}).status_code == 400
    assert client.put(base, headers=u, json={"current_password": CLAVE, "new_password": "debil"}).status_code == 400
    ok = client.put(base, headers=u, json={"current_password": CLAVE, "new_password": "Nueva456!"})
    assert ok.status_code == 200
    assert client.post("/auth/login-json", json={"email": "ana@correo.com", "password": "Nueva456!"}).status_code == 200


def test_restablecer_contrasena_con_token_invalido_o_clave_debil(client, crear_usuario):
    crear_usuario("ana@correo.com")
    assert (
        client.post("/auth/reset-password", json={"token": "inventado", "new_password": "Nueva456!"}).status_code == 400
    )
    token = client.post("/auth/forgot-password", json={"email": "ana@correo.com"}).json()["token_desarrollo"]
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "debil"}).status_code == 400
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "Nueva456!"}).status_code == 200
    # el enlace es de un solo uso
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "Otra789!"}).status_code == 400


def test_login_por_formulario_de_swagger(client, crear_usuario):
    crear_usuario("ana@correo.com")
    r = client.post("/auth/login", data={"username": "ana@correo.com", "password": CLAVE})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


def test_tokens_mal_formados_son_rechazados(client, crear_usuario):
    u = crear_usuario("ana@correo.com")
    sin_sub = create_access_token({"email": "ana@correo.com"})
    sub_texto = create_access_token({"sub": "abc"})
    sub_inexistente = create_access_token({"sub": "9999"})
    for token in (sin_sub, sub_texto, sub_inexistente):
        r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401
    # un token válido con duración explícita sí funciona
    bueno = create_access_token({"sub": str(u["id"])}, expires_delta=timedelta(minutes=5))
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {bueno}"}).status_code == 200
