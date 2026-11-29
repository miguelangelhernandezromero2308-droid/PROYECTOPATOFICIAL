"""
Pruebas adicionales de cobertura (Taller 6) - Parte 1:
administración de usuarios, recreación, guías y transporte.
Verifican el comportamiento real del código (casos felices y errores de permisos/datos).
"""

import pytest  # noqa: F401


CLAVE = "Clave123!"


# ======================================================================
# Administración de usuarios (HU admin)
# ======================================================================


def test_admin_crea_lista_y_filtra_usuarios(client, crear_usuario, tabla_rol):
    admin = crear_usuario("admin@correo.com", rol=2)
    nuevo = {"nombre": "Luis", "apellido": "Gomez", "email": "luis@correo.com", "password": CLAVE, "id_rol": 1}
    r = client.post("/admin/usuarios/", headers=admin["headers"], json=nuevo)
    assert r.status_code == 201, r.text
    lista = client.get("/admin/usuarios/", headers=admin["headers"]).json()
    assert len(lista) == 2
    filtrada = client.get("/admin/usuarios/?buscar=luis&id_rol=1&activo=true", headers=admin["headers"]).json()
    assert [u["email"] for u in filtrada] == ["luis@correo.com"]


def test_admin_no_crea_usuario_con_correo_repetido_ni_rol_inexistente(client, crear_usuario, tabla_rol):
    admin = crear_usuario("admin@correo.com", rol=2)
    base = {"nombre": "Luis", "apellido": "Gomez", "email": "admin@correo.com", "password": CLAVE, "id_rol": 1}
    assert client.post("/admin/usuarios/", headers=admin["headers"], json=base).status_code == 400
    base.update(email="otro@correo.com", id_rol=99)
    assert client.post("/admin/usuarios/", headers=admin["headers"], json=base).status_code == 400


def test_turista_no_accede_al_panel_de_administracion(client, crear_usuario):
    turista = crear_usuario("turista@correo.com", rol=1)
    assert client.get("/admin/usuarios/", headers=turista["headers"]).status_code == 403


def test_admin_actualiza_usuario(client, crear_usuario):
    admin = crear_usuario("admin@correo.com", rol=2)
    otro = crear_usuario("otro@correo.com", rol=1)
    r = client.put(
        f"/admin/usuarios/{otro['id']}",
        headers=admin["headers"],
        json={"nombre": " Pedro ", "apellido": "Ruiz", "email": "NUEVO@correo.com"},
    )
    assert r.status_code == 200
    assert r.json()["nombre"] == "Pedro"
    assert r.json()["email"] == "nuevo@correo.com"


def test_admin_actualizar_usuario_errores(client, crear_usuario):
    admin = crear_usuario("admin@correo.com", rol=2)
    otro = crear_usuario("otro@correo.com", rol=1)
    assert client.put("/admin/usuarios/9999", headers=admin["headers"], json={"nombre": "Ana"}).status_code == 404
    r = client.put(f"/admin/usuarios/{otro['id']}", headers=admin["headers"], json={"email": "admin@correo.com"})
    assert r.status_code == 400


def test_admin_desactiva_usuario_pero_no_a_si_mismo(client, crear_usuario):
    admin = crear_usuario("admin@correo.com", rol=2)
    otro = crear_usuario("otro@correo.com", rol=1)
    ok = client.put(f"/admin/usuarios/{otro['id']}/estado", headers=admin["headers"], json={"activo": False})
    assert ok.status_code == 200 and ok.json()["activo"] is False
    propio = client.put(f"/admin/usuarios/{admin['id']}/estado", headers=admin["headers"], json={"activo": False})
    assert propio.status_code == 400
    assert client.put("/admin/usuarios/9999/estado", headers=admin["headers"], json={"activo": True}).status_code == 404


def test_admin_cambia_rol_y_queda_auditado(client, crear_usuario, tabla_rol):
    admin = crear_usuario("admin@correo.com", rol=2)
    otro = crear_usuario("otro@correo.com", rol=1)
    r = client.put(
        f"/admin/usuarios/{otro['id']}/rol", headers=admin["headers"], json={"id_rol": 3, "motivo": "Es proveedor"}
    )
    assert r.status_code == 200 and r.json()["id_rol"] == 3
    auditoria = client.get(f"/admin/usuarios/auditoria-roles?id_usu={otro['id']}", headers=admin["headers"]).json()
    assert len(auditoria) == 1
    assert auditoria[0]["rol_anterior"] == 1 and auditoria[0]["rol_nuevo"] == 3
    assert len(client.get("/admin/usuarios/auditoria-roles", headers=admin["headers"]).json()) == 1


def test_admin_cambiar_rol_errores(client, crear_usuario, tabla_rol):
    admin = crear_usuario("admin@correo.com", rol=2)
    otro = crear_usuario("otro@correo.com", rol=1)
    h = admin["headers"]
    assert client.put("/admin/usuarios/9999/rol", headers=h, json={"id_rol": 1}).status_code == 404
    assert client.put(f"/admin/usuarios/{admin['id']}/rol", headers=h, json={"id_rol": 1}).status_code == 400
    assert client.put(f"/admin/usuarios/{otro['id']}/rol", headers=h, json={"id_rol": 77}).status_code == 400
    assert client.put(f"/admin/usuarios/{otro['id']}/rol", headers=h, json={"id_rol": 1}).status_code == 400


# ======================================================================
# Recreación
# ======================================================================


def _recreacion(**extra):
    datos = {
        "nombre": "Parque de aventura",
        "descripcion": "Actividades al aire libre",
        "id_tp_turi": 1,
        "id_gama": 1,
        "id_ubi": 1,
        "nom_actividad": "Canopy",
        "duracion": "2 horas",
        "horario": "9:00-17:00",
        "vlr_persona": 50000,
        "capacidad": 20,
    }
    datos.update(extra)
    return datos


def test_recreacion_ciclo_completo_del_proveedor(client, proveedor_total):
    prov = proveedor_total()
    h = prov["headers"]
    r = client.post("/servicios/recreacion/", headers=h, json=_recreacion())
    assert r.status_code == 200, r.text
    id_s = r.json()["id_servicio"]
    lista = client.get("/servicios/recreacion/").json()
    assert lista[0]["detalle"]["nom_actividad"] == "Canopy"
    up = client.put(f"/servicios/recreacion/{id_s}", headers=h, json={"nombre": "Parque X", "capacidad": 30})
    assert up.status_code == 200
    assert client.delete(f"/servicios/recreacion/{id_s}", headers=h).status_code == 200


def test_recreacion_evento_local_solo_admin(client, proveedor_total, crear_usuario):
    prov = proveedor_total()
    admin = crear_usuario("admin@correo.com", rol=2)
    assert (
        client.post(
            "/servicios/recreacion/", headers=prov["headers"], json=_recreacion(es_evento_local=True)
        ).status_code
        == 403
    )
    r = client.post("/servicios/recreacion/", headers=admin["headers"], json=_recreacion(es_evento_local=True))
    assert r.status_code == 200
    id_s = r.json()["id_servicio"]
    # un proveedor no puede editar ni borrar eventos públicos
    assert client.put(f"/servicios/recreacion/{id_s}", headers=prov["headers"], json={"nombre": "x"}).status_code == 403
    # el admin sí
    assert (
        client.put(f"/servicios/recreacion/{id_s}", headers=admin["headers"], json={"nombre": "Feria"}).status_code
        == 200
    )
    assert client.delete(f"/servicios/recreacion/{id_s}", headers=admin["headers"]).status_code == 200


def test_recreacion_errores_de_permisos_y_existencia(client, proveedor_total, crear_usuario):
    prov = proveedor_total("p1@correo.com")
    otro = proveedor_total("p2@correo.com")
    turista = crear_usuario("t@correo.com", rol=1)
    id_s = client.post("/servicios/recreacion/", headers=prov["headers"], json=_recreacion()).json()["id_servicio"]
    assert client.post("/servicios/recreacion/", headers=turista["headers"], json=_recreacion()).status_code == 403
    assert client.put("/servicios/recreacion/9999", headers=prov["headers"], json={"nombre": "x"}).status_code == 404
    assert client.delete("/servicios/recreacion/9999", headers=prov["headers"]).status_code == 404
    assert client.put(f"/servicios/recreacion/{id_s}", headers=otro["headers"], json={"nombre": "x"}).status_code == 403
    # un proveedor no puede marcar su servicio como evento local
    r = client.put(f"/servicios/recreacion/{id_s}", headers=prov["headers"], json={"es_evento_local": True})
    assert r.status_code == 403


# ======================================================================
# Guías
# ======================================================================


def _guia(**extra):
    datos = {
        "nombre": "Tour del café",
        "descripcion": "Recorrido por finca cafetera",
        "id_tp_turi": 1,
        "id_gama": 1,
        "id_ubi": 1,
        "nombre_tour": "Ruta del café",
        "vlr_tour": 80000,
        "duracion_horas": 4,
        "capacidad_grupo": 10,
    }
    datos.update(extra)
    return datos


def test_guia_ciclo_completo(client, proveedor_total):
    h = proveedor_total()["headers"]
    r = client.post("/servicios/guias/", headers=h, json=_guia())
    assert r.status_code == 200, r.text
    id_s = r.json()["id_servicio"]
    assert client.get("/servicios/guias/").json()[0]["detalle"]["nombre_tour"] == "Ruta del café"
    assert (
        client.put(f"/servicios/guias/{id_s}", headers=h, json={"nombre": "Nuevo", "vlr_tour": 90000}).status_code
        == 200
    )
    assert client.delete(f"/servicios/guias/{id_s}", headers=h).status_code == 200


def test_guia_errores(client, proveedor_total, crear_usuario):
    prov = proveedor_total("p1@correo.com")
    otro = proveedor_total("p2@correo.com")
    turista = crear_usuario("t@correo.com", rol=1)
    id_s = client.post("/servicios/guias/", headers=prov["headers"], json=_guia()).json()["id_servicio"]
    assert client.post("/servicios/guias/", headers=turista["headers"], json=_guia()).status_code == 403
    assert client.put("/servicios/guias/9999", headers=prov["headers"], json={"nombre": "x"}).status_code == 404
    assert client.delete("/servicios/guias/9999", headers=prov["headers"]).status_code == 404
    assert client.put(f"/servicios/guias/{id_s}", headers=otro["headers"], json={"nombre": "x"}).status_code == 403
    assert client.delete(f"/servicios/guias/{id_s}", headers=otro["headers"]).status_code == 403


# ======================================================================
# Transporte
# ======================================================================


def _transporte(**extra):
    datos = {
        "nombre": "Bus turístico",
        "descripcion": "Recorrido por la ciudad",
        "id_tp_turi": 1,
        "id_gama": 1,
        "id_ubi": 1,
        "tipo_vehiculo": "Bus",
        "capacidad_pasajeros": 30,
        "vlr_km": 1500,
        "tarifa_base": 10000,
    }
    datos.update(extra)
    return datos


def test_transporte_ciclo_completo(client, proveedor_total):
    h = proveedor_total()["headers"]
    r = client.post("/servicios/transporte/", headers=h, json=_transporte())
    assert r.status_code == 200, r.text
    id_s = r.json()["id_servicio"]
    assert client.get("/servicios/transporte/").json()[0]["detalle"]["tipo_vehiculo"] == "Bus"
    assert (
        client.put(f"/servicios/transporte/{id_s}", headers=h, json={"nombre": "Bus 2", "vlr_km": 2000}).status_code
        == 200
    )
    assert client.delete(f"/servicios/transporte/{id_s}", headers=h).status_code == 200


def test_transporte_errores(client, proveedor_total, crear_usuario):
    prov = proveedor_total("p1@correo.com")
    otro = proveedor_total("p2@correo.com")
    turista = crear_usuario("t@correo.com", rol=1)
    id_s = client.post("/servicios/transporte/", headers=prov["headers"], json=_transporte()).json()["id_servicio"]
    assert client.post("/servicios/transporte/", headers=turista["headers"], json=_transporte()).status_code == 403
    assert client.put("/servicios/transporte/9999", headers=prov["headers"], json={"nombre": "x"}).status_code == 404
    assert client.delete("/servicios/transporte/9999", headers=prov["headers"]).status_code == 404
    assert client.put(f"/servicios/transporte/{id_s}", headers=otro["headers"], json={"nombre": "x"}).status_code == 403
    assert client.delete(f"/servicios/transporte/{id_s}", headers=otro["headers"]).status_code == 403
