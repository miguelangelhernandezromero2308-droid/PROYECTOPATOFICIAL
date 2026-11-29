"""
Pruebas adicionales de cobertura (Taller 6) - Parte 3:
gastronomía, plan de viaje (todos los tipos de ítem), pagos y panel del proveedor.
"""

from datetime import date, timedelta

import pytest

from app.layers.models.metodo_pago import MetodoPago
from app.layers.models.servicio import Servicio
from app.layers.models.servicio_guia import ServicioGuia
from app.layers.models.servicio_recreacion import ServicioRecreacion
from app.layers.models.servicio_transporte import ServicioTransporte

INICIO = (date.today() + timedelta(days=30)).isoformat()
FIN = (date.today() + timedelta(days=35)).isoformat()


def _plan(client, headers, origen, destino, nombre="Viaje de prueba", inicio=INICIO, fin=FIN):
    return client.post(
        "/planes-viaje/",
        headers=headers,
        json={
            "nombre_plan": nombre,
            "fecha_inicio": inicio,
            "fecha_fin": fin,
            "id_ubicacion_origen": origen,
            "id_ubicacion_destino": destino,
        },
    )


def _item(client, headers, plan, **datos):
    cuerpo = {"cantidad": 1, "fecha_servicio": INICIO}
    cuerpo.update(datos)
    return client.post(f"/planes-viaje/{plan}/items", headers=headers, json=cuerpo)


# ======================================================================
# Gastronomía
# ======================================================================

RESTAURANTE = {"nombre": " La Fogata ", "descripcion": " Comida típica ", "id_tp_turi": 1, "id_gama": 1, "id_ubi": 1}


def test_gastronomia_ciclo_completo(client, proveedor_total, base_servicios):
    h = proveedor_total()["headers"]
    r = client.post("/servicios/gastronomia/restaurantes/base", headers=h, json=RESTAURANTE)
    assert r.status_code == 201, r.text
    assert r.json()["nombre"] == "La Fogata"
    id_r = r.json()["id_servicio"]
    p = client.post(
        f"/servicios/gastronomia/restaurantes/{id_r}/platos",
        headers=h,
        json={"nom_platillo_menu": " Bandeja paisa ", "vlr_estimado": 35000.456, "horario_atencion": " 12-15 "},
    )
    assert p.status_code == 201, p.text
    id_p = p.json()["id_gast"]

    publico = client.get("/servicios/gastronomia/restaurantes").json()
    assert publico[0]["menu_disponible"][0]["nom_platillo_menu"] == "Bandeja paisa"
    assert client.get(f"/servicios/gastronomia/restaurantes/{id_r}").json()["nombre"] == "La Fogata"
    assert len(client.get("/servicios/gastronomia/mis-restaurantes", headers=h).json()) == 1

    ed = client.put(
        f"/servicios/gastronomia/restaurantes/base/{id_r}",
        headers=h,
        json={"nombre": "La Fogata 2", "descripcion": "Nueva", "id_tp_turi": 1, "id_gama": 1, "id_ubi": 1},
    )
    assert ed.status_code == 200
    edp = client.put(
        f"/servicios/gastronomia/platos/{id_p}",
        headers=h,
        json={"nom_platillo_menu": "Ajiaco", "porciones": 2, "vlr_estimado": 28000, "horario_atencion": "12-16"},
    )
    assert edp.status_code == 200
    assert client.delete(f"/servicios/gastronomia/platos/{id_p}", headers=h).status_code == 200
    assert client.delete(f"/servicios/gastronomia/restaurantes/base/{id_r}", headers=h).status_code == 200
    # un restaurante inactivo ya no se muestra
    assert client.get(f"/servicios/gastronomia/restaurantes/{id_r}").status_code == 404


def test_gastronomia_errores(client, proveedor_total, crear_usuario, hacer_proveedor, base_servicios):
    prov = proveedor_total("p1@correo.com")
    otro = proveedor_total("p2@correo.com")
    h, ho = prov["headers"], otro["headers"]
    base = "/servicios/gastronomia"

    # catálogo inexistente
    malo = {**RESTAURANTE, "id_gama": 99}
    assert client.post(f"{base}/restaurantes/base", headers=h, json=malo).status_code == 404

    id_r = client.post(f"{base}/restaurantes/base", headers=h, json=RESTAURANTE).json()["id_servicio"]
    id_p = client.post(
        f"{base}/restaurantes/{id_r}/platos", headers=h, json={"nom_platillo_menu": "Sopa", "vlr_estimado": 1000}
    ).json()["id_gast"]

    # restaurante o plato inexistente
    plato = {"nom_platillo_menu": "X", "vlr_estimado": 1}
    assert client.post(f"{base}/restaurantes/999/platos", headers=h, json=plato).status_code == 404
    assert client.put(f"{base}/restaurantes/base/999", headers=h, json={"nombre": "x"}).status_code == 404
    assert client.put(f"{base}/platos/999", headers=h, json={"nombre": "x"}).status_code == 404
    assert client.delete(f"{base}/restaurantes/base/999", headers=h).status_code == 404
    assert client.delete(f"{base}/platos/999", headers=h).status_code == 404
    assert client.get(f"{base}/restaurantes/999").status_code == 404

    # otro proveedor no puede tocar lo ajeno
    assert client.post(f"{base}/restaurantes/{id_r}/platos", headers=ho, json=plato).status_code == 404
    assert client.put(f"{base}/restaurantes/base/{id_r}", headers=ho, json={"nombre": "x"}).status_code == 404
    assert client.delete(f"{base}/restaurantes/base/{id_r}", headers=ho).status_code == 404
    assert client.put(f"{base}/platos/{id_p}", headers=ho, json={"nom_platillo_menu": "x"}).status_code == 403
    assert client.delete(f"{base}/platos/{id_p}", headers=ho).status_code == 403


def test_gastronomia_exige_ser_proveedor_autorizado_y_con_documentos(client, crear_usuario, db, base_servicios):
    from app.layers.models.proveedor import Proveedor, ProveedorTpServicio

    base = "/servicios/gastronomia/restaurantes/base"
    # rol de proveedor pero sin perfil de proveedor
    sin_perfil = crear_usuario("a@correo.com", rol=3)
    assert client.post(base, headers=sin_perfil["headers"], json=RESTAURANTE).status_code == 403
    # proveedor activo pero sin autorización para gastronomía
    u2 = crear_usuario("b@correo.com", rol=3)
    p2 = Proveedor(id_usu=u2["id"], id_sp=2, estado="ACTIVO")
    db.add(p2)
    db.commit()
    db.refresh(p2)
    db.add(ProveedorTpServicio(id_prov=p2.id_prov, id_tp_serv=1))
    db.commit()
    assert client.post(base, headers=u2["headers"], json=RESTAURANTE).status_code == 403
    # autorizado para gastronomía pero sin documentos
    u3 = crear_usuario("c@correo.com", rol=3)
    p3 = Proveedor(id_usu=u3["id"], id_sp=3, estado="ACTIVO")
    db.add(p3)
    db.commit()
    db.refresh(p3)
    db.add(ProveedorTpServicio(id_prov=p3.id_prov, id_tp_serv=2))
    db.commit()
    r = client.post(base, headers=u3["headers"], json=RESTAURANTE)
    assert r.status_code == 403 and "documentos" in r.json()["detail"].lower()


# ======================================================================
# Plan de viaje: todos los tipos de ítem, edición y borrado
# ======================================================================


@pytest.fixture
def escenario(client, crear_usuario, ubicacion, db):
    """Un turista con un plan Bogotá -> Medellín y servicios de cada tipo ya creados."""
    u = crear_usuario("turista@correo.com")
    o, d = ubicacion(4.7110, -74.0721), ubicacion(6.2442, -75.5812)
    plan = _plan(client, u["headers"], o, d).json()["id_plan_viaje"]
    hijos = {}
    s = Servicio(nombre="Bus", descripcion="x", id_tp_serv=4, id_tp_turi=1, id_gama=1, id_prov=None, id_ubi=o)
    db.add(s)
    db.commit()
    db.refresh(s)
    t = ServicioTransporte(
        id_servicio=s.id_servicio, tipo_vehiculo="Bus", capacidad_pasajeros=30, vlr_km=1000, tarifa_base=50000,
        id_origen=o, id_destino=d,
    )  # fmt: skip
    avion = ServicioTransporte(
        id_servicio=s.id_servicio, tipo_vehiculo="Avión", capacidad_pasajeros=100, vlr_km=1000, tarifa_base=300000,
        id_origen=o, id_destino=d,
    )  # fmt: skip
    sin_ruta = ServicioTransporte(
        id_servicio=s.id_servicio, tipo_vehiculo="Taxi", capacidad_pasajeros=4, vlr_km=1000, tarifa_base=20000
    )
    rec = ServicioRecreacion(id_servicio=s.id_servicio, nom_actividad="Canopy", vlr_persona=40000)
    guia = ServicioGuia(
        id_servicio=s.id_servicio, nombre_tour="Café", vlr_tour=70000, duracion_horas=3, capacidad_grupo=8
    )
    for obj in (t, avion, sin_ruta, rec, guia):
        db.add(obj)
    db.commit()
    for k, obj in (("bus", t), ("avion", avion), ("taxi", sin_ruta)):
        db.refresh(obj)
        hijos[k] = obj.id_trans
    db.refresh(rec)
    db.refresh(guia)
    hijos["rec"], hijos["guia"], hijos["serv"] = rec.id_rec, guia.id_guia, s.id_servicio
    return {"user": u, "plan": plan, "o": o, "d": d, **hijos}


def test_item_transporte_programado_calcula_tiempo_y_solo_se_permite_uno(client, escenario):
    h, plan = escenario["user"]["headers"], escenario["plan"]
    r = _item(client, h, plan, tipo_item="TRANSPORTE", id_item_especifico=escenario["bus"])
    assert r.status_code == 200 and float(r.json()["subtotal"]) == 50000
    otra = _item(client, h, plan, tipo_item="TRANSPORTE", id_item_especifico=escenario["avion"])
    assert otra.status_code == 400  # solo un transporte por plan


def test_item_transporte_en_avion_y_sin_ruta(client, escenario, ubicacion, crear_usuario):
    h = escenario["user"]["headers"]
    plan_a = _plan(client, h, escenario["o"], escenario["d"], nombre="Plan avión").json()["id_plan_viaje"]
    assert _item(client, h, plan_a, tipo_item="TRANSPORTE", id_item_especifico=escenario["avion"]).status_code == 200
    plan_b = _plan(client, h, escenario["o"], escenario["d"], nombre="Plan taxi").json()["id_plan_viaje"]
    r = _item(client, h, plan_b, tipo_item="TRANSPORTE", id_item_especifico=escenario["taxi"])
    assert r.status_code == 200 and float(r.json()["subtotal"]) == 20000


def test_items_de_gastronomia_recreacion_y_guia(client, escenario, plato):
    h, plan = escenario["user"]["headers"], escenario["plan"]
    pl = plato(escenario["serv"], valor=25000)
    g = _item(
        client, h, plan, tipo_item="GASTRONOMIA", id_servicio=escenario["serv"], id_item_especifico=pl, cantidad=2
    )
    assert float(g.json()["subtotal"]) == 50000
    rec = _item(client, h, plan, tipo_item="RECREACION", id_item_especifico=escenario["rec"], cantidad=2)
    assert float(rec.json()["subtotal"]) == 80000
    dest = _item(client, h, plan, tipo_item="DESTINO_TURISTICO", id_item_especifico=escenario["rec"])
    assert float(dest.json()["subtotal"]) == 40000
    guia = _item(client, h, plan, tipo_item="GUIA", id_item_especifico=escenario["guia"])
    assert float(guia.json()["subtotal"]) == 70000
    mis = client.get("/planes-viaje/mis-planes", headers=h).json()
    assert len(mis[0]["items_agregados"]) == 4


def test_items_errores(client, escenario, crear_usuario, ubicacion):
    h, plan = escenario["user"]["headers"], escenario["plan"]
    assert _item(client, h, 9999, tipo_item="GUIA", id_item_especifico=1).status_code == 404
    assert _item(client, h, plan, tipo_item="RECREACION", id_item_especifico=9999).status_code == 404
    assert _item(client, h, plan, tipo_item="GUIA", id_item_especifico=9999).status_code == 404
    # el plan de otro usuario no se puede modificar
    otro = crear_usuario("otro@correo.com")
    assert (
        _item(client, otro["headers"], plan, tipo_item="GUIA", id_item_especifico=escenario["guia"]).status_code == 404
    )


def test_transporte_propio_sin_origen_y_destino(client, escenario, db):
    from app.layers.models.plan_viaje import PlanViaje

    h = escenario["user"]["headers"]
    plan = db.get(PlanViaje, escenario["plan"])
    plan.id_ubicacion_origen = None
    db.add(plan)
    db.commit()
    r = _item(client, h, escenario["plan"], tipo_item="TRANSPORTE_PROPIO")
    assert r.status_code == 400


def test_editar_y_eliminar_plan(client, escenario, crear_usuario):
    h, plan = escenario["user"]["headers"], escenario["plan"]
    nueva_fecha = (date.today() + timedelta(days=60)).isoformat()
    r = client.put(
        f"/planes-viaje/{plan}",
        headers=h,
        json={
            "nombre_plan": " Nuevo nombre ",
            "fecha_inicio": INICIO,
            "fecha_fin": nueva_fecha,
            "id_ubicacion_origen": escenario["o"],
            "id_ubicacion_destino": escenario["d"],
        },
    )
    assert r.status_code == 200
    assert client.get("/planes-viaje/mis-planes", headers=h).json()[0]["nombre_plan"] == "Nuevo nombre"
    # el nombre no puede quedar vacío al editar
    assert client.put(f"/planes-viaje/{plan}", headers=h, json={"nombre_plan": "   "}).status_code == 400
    # otro usuario no puede editar ni borrar
    otro = crear_usuario("otro@correo.com")["headers"]
    assert client.put(f"/planes-viaje/{plan}", headers=otro, json={"nombre_plan": "Hack"}).status_code == 404
    assert client.delete(f"/planes-viaje/{plan}", headers=otro).status_code == 404
    assert client.delete(f"/planes-viaje/{plan}", headers=h).status_code == 200
    assert client.get("/planes-viaje/mis-planes", headers=h).json() == []


def test_editar_y_eliminar_items(client, escenario, crear_usuario):
    h, plan = escenario["user"]["headers"], escenario["plan"]
    _item(client, h, plan, tipo_item="GUIA", id_item_especifico=escenario["guia"])
    nueva = (date.today() + timedelta(days=40)).isoformat()
    r = client.put("/planes-viaje/items/1", headers=h, json={"cantidad": 3, "personas": 3, "fecha_servicio": nueva})
    assert r.status_code == 200 and float(r.json()["nuevo_subtotal"]) == 210000
    otro = crear_usuario("otro@correo.com")["headers"]
    assert client.put("/planes-viaje/items/1", headers=otro, json={"cantidad": 1}).status_code == 403
    assert client.delete("/planes-viaje/items/1", headers=otro).status_code == 403
    assert client.put("/planes-viaje/items/999", headers=h, json={"cantidad": 1}).status_code == 404
    assert client.delete("/planes-viaje/items/999", headers=h).status_code == 404
    d = client.delete("/planes-viaje/items/1", headers=h)
    assert d.status_code == 200 and float(d.json()["NUEVO_TOTAL"]) == 0


def test_crear_plan_con_fechas_invalidas(client, crear_usuario, ubicacion):
    h = crear_usuario()["headers"]
    o, d = ubicacion(4.7110, -74.0721), ubicacion(6.2442, -75.5812)
    ayer = (date.today() - timedelta(days=1)).isoformat()
    assert _plan(client, h, o, d, inicio=ayer, fin=FIN).status_code == 400
    assert _plan(client, h, o, d, inicio=FIN, fin=INICIO).status_code == 400


# ======================================================================
# Pagos del turista y panel del proveedor
# ======================================================================


@pytest.fixture
def plan_con_servicio_de_proveedor(client, db, crear_usuario, proveedor_total, ubicacion, base_servicios):
    """Turista con un plan que incluye un plato de un proveedor (para poder pagarlo)."""
    from app.layers.models.servicio_gastronomia import ServicioGastronomia

    prov = proveedor_total()
    turista = crear_usuario("turista@correo.com")
    s = Servicio(
        nombre="Restaurante", descripcion="x", id_tp_serv=2, id_tp_turi=1, id_gama=1, id_prov=prov["id_prov"], id_ubi=1
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    pl = ServicioGastronomia(id_servicio=s.id_servicio, nom_platillo_menu="Bandeja", vlr_estimado=100000)
    db.add(pl)
    db.add(MetodoPago(id_met_pago=1, nombre="Tarjeta", descripcion="Crédito o débito"))
    db.commit()
    db.refresh(pl)
    o, d = ubicacion(4.7110, -74.0721), ubicacion(6.2442, -75.5812)
    plan = _plan(client, turista["headers"], o, d).json()["id_plan_viaje"]
    _item(
        client, turista["headers"], plan, tipo_item="GASTRONOMIA", id_servicio=s.id_servicio,
        id_item_especifico=pl.id_gast, cantidad=2,
    )  # fmt: skip
    return {"turista": turista, "prov": prov, "plan": plan}


def test_metodos_de_pago_y_resumen_del_plan(client, plan_con_servicio_de_proveedor):
    e = plan_con_servicio_de_proveedor
    assert client.get("/pagos/metodos").json()[0]["nombre"] == "Tarjeta"
    resumen = client.get(f"/pagos/plan/{e['plan']}", headers=e["turista"]["headers"]).json()
    assert resumen["total"] == 200000
    assert resumen["ya_pagado"] is False
    assert resumen["servicios"][0]["nombre"] == "Restaurante"
    assert client.get(f"/pagos/plan/{e['plan']}").status_code == 401


def test_el_plan_de_otro_usuario_no_se_puede_ver_ni_pagar(client, plan_con_servicio_de_proveedor, crear_usuario):
    e = plan_con_servicio_de_proveedor
    intruso = crear_usuario("intruso@correo.com")["headers"]
    assert client.get(f"/pagos/plan/{e['plan']}", headers=intruso).status_code == 404
    r = client.post("/pagos/procesar", headers=intruso, json={"id_plan_viaje": e["plan"], "id_met_pago": 1})
    assert r.status_code == 404


def test_pago_exitoso_reparte_comision_y_marca_plan_reservado(client, plan_con_servicio_de_proveedor):
    e = plan_con_servicio_de_proveedor
    h = e["turista"]["headers"]
    r = client.post("/pagos/procesar", headers=h, json={"id_plan_viaje": e["plan"], "id_met_pago": 1, "titular": "Ana"})
    assert r.status_code == 200, r.text
    assert r.json()["valor_total"] == 200000
    assert r.json()["referencia_transaccion"].startswith("PAT-TX-")
    assert client.get(f"/pagos/plan/{e['plan']}", headers=h).json()["ya_pagado"] is True
    # no se puede pagar dos veces
    again = client.post("/pagos/procesar", headers=h, json={"id_plan_viaje": e["plan"], "id_met_pago": 1})
    assert again.status_code == 400

    # el proveedor ve su pago: 200000 - 10 % de comisión = 180000
    ph = e["prov"]["headers"]
    pagos = client.get("/proveedor/pagos/", headers=ph).json()
    assert pagos["resumen"]["total_comisiones"] == 20000
    assert pagos["resumen"]["total_pendiente"] == 180000
    assert pagos["pagos"][0]["estado_transferencia"] == "PENDIENTE"

    # y la reserva aparece en su panel
    reservas = client.get("/proveedor/reservas/", headers=ph).json()
    assert reservas[0]["codigo_plan"].startswith("PLAN-") and reservas[0]["estado"] == "RESERVADO"
    fin = client.patch(f"/proveedor/reservas/{e['plan']}/estado", headers=ph, json={"estado": "finalizado"})
    assert fin.status_code == 200 and fin.json()["estado"] == "FINALIZADO"


def test_pago_errores_de_validacion(client, plan_con_servicio_de_proveedor, crear_usuario, ubicacion):
    e = plan_con_servicio_de_proveedor
    h = e["turista"]["headers"]
    assert (
        client.post("/pagos/procesar", headers=h, json={"id_plan_viaje": e["plan"], "id_met_pago": 99}).status_code
        == 400
    )
    o, d = ubicacion(1, 1), ubicacion(2, 2)
    vacio = _plan(client, h, o, d, nombre="Vacío").json()["id_plan_viaje"]
    r = client.post("/pagos/procesar", headers=h, json={"id_plan_viaje": vacio, "id_met_pago": 1})
    assert r.status_code == 400 and "servicios" in r.json()["detail"]


def test_pago_con_total_cero_es_rechazado(client, plan_con_servicio_de_proveedor, db, crear_usuario, ubicacion, plato):
    e = plan_con_servicio_de_proveedor
    h = e["turista"]["headers"]
    s = Servicio(nombre="Gratis", descripcion="x", id_tp_serv=2, id_tp_turi=1, id_gama=1, id_prov=None, id_ubi=1)
    db.add(s)
    db.commit()
    db.refresh(s)
    gratis = plato(s.id_servicio, valor=0)
    o, d = ubicacion(1, 1), ubicacion(2, 2)
    plan = _plan(client, h, o, d, nombre="Gratis").json()["id_plan_viaje"]
    _item(client, h, plan, tipo_item="GASTRONOMIA", id_servicio=s.id_servicio, id_item_especifico=gratis)
    r = client.post("/pagos/procesar", headers=h, json={"id_plan_viaje": plan, "id_met_pago": 1})
    assert r.status_code == 400 and "mayor a cero" in r.json()["detail"]


def test_panel_del_proveedor_errores(client, plan_con_servicio_de_proveedor, proveedor_total, crear_usuario):
    e = plan_con_servicio_de_proveedor
    ph = e["prov"]["headers"]
    assert client.patch(f"/proveedor/reservas/{e['plan']}/estado", headers=ph, json={"estado": "XX"}).status_code == 400
    assert client.patch("/proveedor/reservas/999/estado", headers=ph, json={"estado": "CANCELADO"}).status_code == 404
    otro = proveedor_total("otro@correo.com")["headers"]
    r = client.patch(f"/proveedor/reservas/{e['plan']}/estado", headers=otro, json={"estado": "CANCELADO"})
    assert r.status_code == 403  # no tiene servicios en ese plan
    sin_perfil = crear_usuario("sinperfil@correo.com", rol=3)["headers"]
    assert client.get("/proveedor/reservas/", headers=sin_perfil).status_code == 403
    assert client.get("/proveedor/pagos/", headers=sin_perfil).status_code == 403
    assert (
        client.patch("/proveedor/reservas/1/estado", headers=sin_perfil, json={"estado": "CANCELADO"}).status_code
        == 403
    )
    turista = e["turista"]["headers"]
    assert client.get("/proveedor/pagos/", headers=turista).status_code == 403
