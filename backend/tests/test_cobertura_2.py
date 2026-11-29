"""
Pruebas adicionales de cobertura (Taller 6) - Parte 2:
catálogos, ubicaciones, mapas (con el servicio externo simulado), trayectos,
políticas, condiciones y cálculos de viaje.
"""

from types import SimpleNamespace

import pytest

from app.core import maps, travel
from app.layers.models.ciudad import Ciudad
from app.layers.models.departamento import Departamento
from app.layers.models.gama import Gama
from app.layers.models.tp_servicio import TpServicio
from app.layers.models.tp_turismo import TpTurismo


# ======================================================================
# Catálogos: ciudades, departamentos, gamas y tipos
# ======================================================================


@pytest.fixture
def catalogos(db):
    db.add(Departamento(id_depart=1, nombre="Cundinamarca", id_pais=1))
    db.add(Ciudad(id_cdad=1, nombre="Bogotá D.C.", id_depart=1))
    db.add(Ciudad(id_cdad=2, nombre="Soacha", id_depart=1))
    db.commit()


def test_catalogos_vacios_responden_404(client):
    assert client.get("/ciudades/").status_code == 404
    assert client.get("/ciudades/1").status_code == 404
    assert client.get("/ciudades/departamento/1").status_code == 404
    assert client.get("/departamentos/").status_code == 404
    assert client.get("/departamentos/1").status_code == 404
    assert client.get("/departamentos/pais/1").status_code == 404
    assert client.get("/gamas/1").status_code == 404
    assert client.get("/tipos-servicio/1").status_code == 404
    assert client.get("/tipos-turismo/1").status_code == 404


def test_catalogos_con_datos(client, db, catalogos):
    assert len(client.get("/ciudades/").json()) == 2
    assert client.get("/ciudades/1").json()["nombre"] == "Bogotá D.C."
    assert len(client.get("/ciudades/departamento/1").json()) == 2
    assert client.get("/departamentos/").json()[0]["nombre"] == "Cundinamarca"
    assert client.get("/departamentos/1").status_code == 200
    assert len(client.get("/departamentos/pais/1").json()) == 1
    db.add(Gama(id_gama=1, nombre="Económica", descripcion="Precios bajos"))
    db.add(TpServicio(id_tp_serv=1, nombre="Hospedaje", descripcion="Hoteles"))
    db.add(TpTurismo(id_tp_turi=1, nombre="Aventura", descripcion="Deportes extremos"))
    db.commit()
    assert client.get("/gamas/").json()[0]["nombre"] == "Económica"
    assert client.get("/gamas/1").status_code == 200
    assert client.get("/tipos-servicio/").json()[0]["nombre"] == "Hospedaje"
    assert client.get("/tipos-servicio/1").status_code == 200
    assert client.get("/tipos-turismo/").json()[0]["nombre"] == "Aventura"
    assert client.get("/tipos-turismo/1").status_code == 200


# ======================================================================
# Cálculos de viaje (core/travel.py)
# ======================================================================


def test_distancia_bogota_medellin_es_razonable():
    km = travel.calcular_distancia_km(4.7110, -74.0721, 6.2442, -75.5812)
    assert 210 < km < 250


def test_calculos_de_viaje_con_datos_incompletos():
    assert travel.calcular_distancia_km(None, 1, 2, 3) is None
    assert travel.calcular_tiempo(None, 60) is None
    assert travel.calcular_tiempo(100, 0) is None
    assert travel.calcular_tiempo(120, 60) == 2
    assert travel.calcular_costo_transporte(None, 450) is None
    assert travel.calcular_costo_transporte(10, None) is None
    assert float(travel.calcular_costo_transporte(10, 450)) == 4500.0


def test_coordenadas_origen_usa_el_mapa(monkeypatch):
    monkeypatch.setattr(travel, "obtener_coordenadas_exactas", lambda **kw: (4.0, -74.0))
    assert travel.obtener_coordenadas_origen("Bogotá") == (4.0, -74.0)


# ======================================================================
# Mapas (core/maps.py) con el geocodificador simulado: sin internet
# ======================================================================


class _GeoFalso:
    """Imita a geopy.Nominatim sin hacer peticiones reales."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = 0

    def geocode(self, consulta, **kwargs):
        self.llamadas += 1
        r = self.respuestas.pop(0) if self.respuestas else None
        if isinstance(r, Exception):
            raise r
        return r


def _loc(lat, lon, address="Calle 1, Chapinero, Bogotá", **addr):
    raw = {"address": {"city": "Bogotá", "neighbourhood": "Chapinero", "state": "Cundinamarca", **addr}}
    return SimpleNamespace(latitude=lat, longitude=lon, address=address, raw=raw)


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    monkeypatch.setattr(maps.time, "sleep", lambda s: None)


def test_maps_coordenadas_exactas_encuentra_a_la_primera(monkeypatch):
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([_loc(4.123456789, -74.987654321)]))
    assert maps.obtener_coordenadas_exactas("Hotel", "Calle 1", "Bogotá") == (4.12345679, -74.98765432)


def test_maps_coordenadas_exactas_prueba_varias_consultas_y_se_rinde(monkeypatch):
    falso = _GeoFalso([])
    monkeypatch.setattr(maps, "geolocator", falso)
    assert maps.obtener_coordenadas_exactas("Hotel", "Calle 1", "Bogotá") == (None, None)
    assert falso.llamadas == 5
    falso2 = _GeoFalso([])
    monkeypatch.setattr(maps, "geolocator", falso2)
    assert maps.obtener_coordenadas_exactas("Hotel", None, "Bogotá") == (None, None)
    assert falso2.llamadas == 2


def test_maps_coordenadas_exactas_si_el_servicio_falla(monkeypatch):
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([RuntimeError("sin red")]))
    assert maps.obtener_coordenadas_exactas("Hotel", "Calle 1", "Bogotá") == (None, None)


def test_maps_variantes_quita_el_signo_de_numero():
    assert maps._variantes("Carrera 7 # 28-66") == ["Carrera 7 # 28-66", "Carrera 7 28-66"]
    assert maps._variantes("Plaza de Bolívar") == ["Plaza de Bolívar"]
    assert maps._norm("  Bogotá ") == "bogota"


def test_maps_buscar_lugar_devuelve_principal_y_alternativas(monkeypatch):
    resultados = [_loc(4.1, -74.1, "Calle 1, Soacha", city="Soacha"), _loc(4.2, -74.2, "Calle 1, Bogotá")]
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([resultados]))
    lugar = maps.buscar_lugar("Calle 1, Bogotá")
    # el texto trae "Bogotá" al final, así que ese resultado va primero
    assert lugar["latitud"] == 4.2
    assert len(lugar["alternativas"]) == 1
    assert lugar["barrio"] == "Chapinero"
    assert lugar["ciudad"] == "Bogotá"


def test_maps_buscar_lugar_sin_resultados_o_con_error(monkeypatch):
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([None]))
    assert maps.buscar_lugar("zzzzzz") is None
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([RuntimeError("x")]))
    assert maps.buscar_lugar("zzzzzz") is None


def test_maps_buscar_lugar_reintenta_con_la_variante_sin_numeral(monkeypatch):
    falso = _GeoFalso([None, [_loc(4.5, -74.5)]])
    monkeypatch.setattr(maps, "geolocator", falso)
    assert maps.buscar_lugar("Carrera 7 # 28-66")["latitud"] == 4.5
    assert falso.llamadas == 2


def test_maps_lugar_sin_ciudad_ni_barrio():
    loc = SimpleNamespace(latitude=1.0, longitude=2.0, address="Algún sitio", raw={})
    lugar = maps._a_lugar(loc)
    assert lugar["ciudad"] is None and lugar["barrio"] is None and lugar["ciudades"] == []


# ======================================================================
# Ubicaciones
# ======================================================================


def test_ubicaciones_crud_como_admin(client, crear_usuario, catalogos):
    admin = crear_usuario("admin@correo.com", rol=2)
    h = admin["headers"]
    nueva = {"direccion": "Calle 10 # 5-20", "barrio": "Centro", "latitud": 4.6, "longitud": -74.08, "id_cdad": 1}
    r = client.post("/ubicaciones/", headers=h, json=nueva)
    assert r.status_code == 201, r.text
    id_ubi = r.json()["id_ubi"]
    assert len(client.get("/ubicaciones/").json()) == 1
    up = client.put(f"/ubicaciones/{id_ubi}", headers=h, json={"barrio": "Teusaquillo"})
    assert up.status_code == 200 and up.json()["barrio"] == "Teusaquillo"
    assert client.delete(f"/ubicaciones/{id_ubi}", headers=h).status_code == 200


def test_ubicaciones_errores(client, crear_usuario, catalogos):
    admin = crear_usuario("admin@correo.com", rol=2)
    h = admin["headers"]
    sin_ciudad = {"direccion": "Calle 1", "latitud": 4.6, "longitud": -74.08, "id_cdad": 999}
    assert client.post("/ubicaciones/", headers=h, json=sin_ciudad).status_code == 404
    assert client.put("/ubicaciones/999", headers=h, json={"barrio": "x"}).status_code == 404
    assert client.delete("/ubicaciones/999", headers=h).status_code == 404
    turista = crear_usuario("t@correo.com", rol=1)
    assert client.post("/ubicaciones/", headers=turista["headers"], json=sin_ciudad).status_code == 403


def test_ubicacion_sin_coordenadas_las_calcula_con_el_mapa(client, crear_usuario, catalogos, monkeypatch):
    admin = crear_usuario("admin@correo.com", rol=2)
    datos = {"direccion": "Calle 10 # 5-20", "id_cdad": 1}
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([_loc(4.6, -74.08)]))
    r = client.post("/ubicaciones/", headers=admin["headers"], json=datos)
    assert r.status_code == 201
    assert float(r.json()["latitud"]) == pytest.approx(4.6)
    # si el mapa no encuentra nada, se pide ingresarlas manualmente
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([]))
    r = client.post("/ubicaciones/", headers=admin["headers"], json=datos)
    assert r.status_code == 400


def test_buscar_lugar_en_el_mapa(client, crear_usuario, catalogos, monkeypatch):
    t = crear_usuario("t@correo.com", rol=1)["headers"]
    assert client.get("/ubicaciones/buscar?texto=ab", headers=t).status_code == 400
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([None]))
    assert client.get("/ubicaciones/buscar?texto=lugar inexistente", headers=t).status_code == 404
    monkeypatch.setattr(maps, "geolocator", _GeoFalso([[_loc(4.6, -74.08), _loc(4.7, -74.09)]]))
    r = client.get("/ubicaciones/buscar?texto=Plaza de Bolívar", headers=t)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["id_cdad"] == 1  # "Bogotá D.C." coincide con "Bogotá"
    assert len(cuerpo["alternativas"]) == 1


def test_ubicacion_desde_el_mapa(client, crear_usuario):
    t = crear_usuario("t@correo.com", rol=1)["headers"]
    datos = {"direccion": " Mirador ", "latitud": 4.5, "longitud": -74.5}
    r = client.post("/ubicaciones/desde-mapa", headers=t, json=datos)
    assert r.status_code == 201
    repetida = client.post("/ubicaciones/desde-mapa", headers=t, json=datos)
    assert repetida.json()["id_ubi"] == r.json()["id_ubi"]  # reutiliza la ubicación existente
    malas = {"direccion": "x", "latitud": 120, "longitud": -74.5}
    assert client.post("/ubicaciones/desde-mapa", headers=t, json=malas).status_code == 400


# ======================================================================
# Trayectos
# ======================================================================


def test_trayectos_ciclo_completo(client, crear_usuario, ubicacion):
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    a, b, c = ubicacion(4.7110, -74.0721), ubicacion(6.2442, -75.5812), ubicacion(3.4516, -76.5320)
    r = client.post("/trayectos/", headers=admin, json={"id_origen": a, "id_destino": b})
    assert r.status_code == 201, r.text
    t = r.json()
    assert 210 < float(t["distancia_km"]) < 250 and t["tiempo_estimado_min"] > 0
    assert len(client.get("/trayectos/").json()) == 1
    up = client.put(f"/trayectos/{t['id_tray']}", headers=admin, json={"id_destino": c})
    assert up.status_code == 200 and float(up.json()["distancia_km"]) > 250
    # actualizar sin cambiar ubicaciones no recalcula nada
    assert client.put(f"/trayectos/{t['id_tray']}", headers=admin, json={}).status_code == 200
    assert client.delete(f"/trayectos/{t['id_tray']}", headers=admin).status_code == 200


def test_trayectos_errores(client, crear_usuario, ubicacion):
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    a, b = ubicacion(4.7110, -74.0721), ubicacion(6.2442, -75.5812)
    assert client.post("/trayectos/", headers=admin, json={"id_origen": a, "id_destino": a}).status_code == 400
    assert client.post("/trayectos/", headers=admin, json={"id_origen": a, "id_destino": 999}).status_code == 404
    t = client.post("/trayectos/", headers=admin, json={"id_origen": a, "id_destino": b}).json()["id_tray"]
    assert client.put("/trayectos/999", headers=admin, json={"id_origen": a}).status_code == 404
    assert client.put(f"/trayectos/{t}", headers=admin, json={"id_origen": b}).status_code == 400
    assert client.put(f"/trayectos/{t}", headers=admin, json={"id_origen": 999}).status_code == 404
    assert client.delete("/trayectos/999", headers=admin).status_code == 404


# ======================================================================
# Políticas y condiciones
# ======================================================================


def test_politicas_ciclo_completo(client, crear_usuario):
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    r = client.post("/politicas/", headers=admin, json={"nombre": "Cancelación", "descripcion": "24 horas antes"})
    assert r.status_code == 201
    id_p = r.json()["id_poli"]
    assert len(client.get("/politicas/").json()) == 1
    assert client.put(f"/politicas/{id_p}", headers=admin, json={"nombre": "Cambios"}).json()["nombre"] == "Cambios"
    assert client.delete(f"/politicas/{id_p}", headers=admin).status_code == 200
    assert client.get("/politicas/").json()[0]["estado"] == "INACTIVA"
    assert client.put("/politicas/999", headers=admin, json={"nombre": "x"}).status_code == 404
    assert client.delete("/politicas/999", headers=admin).status_code == 404


def test_condiciones_ciclo_completo_y_errores(client, crear_usuario):
    admin = crear_usuario("admin@correo.com", rol=2)["headers"]
    pol = client.post("/politicas/", headers=admin, json={"nombre": "P", "descripcion": "d"}).json()["id_poli"]
    cuerpo = {"nombre": "Reembolso", "descripcion": "Total", "tipo": "PAGO", "id_poli": pol}
    assert client.post("/condiciones/", headers=admin, json={**cuerpo, "id_poli": 999}).status_code == 404
    r = client.post("/condiciones/", headers=admin, json=cuerpo)
    assert r.status_code == 201
    id_c = r.json()["id_condi"]
    assert len(client.get("/condiciones/").json()) == 1
    assert client.put(f"/condiciones/{id_c}", headers=admin, json={"tipo": "USO"}).json()["tipo"] == "USO"
    assert client.put(f"/condiciones/{id_c}", headers=admin, json={"id_poli": 999}).status_code == 404
    assert client.put("/condiciones/999", headers=admin, json={"tipo": "USO"}).status_code == 404
    assert client.delete(f"/condiciones/{id_c}", headers=admin).status_code == 200
    assert client.delete("/condiciones/999", headers=admin).status_code == 404


def test_politicas_solo_las_gestiona_el_administrador(client, crear_usuario):
    t = crear_usuario("t@correo.com", rol=1)["headers"]
    assert client.post("/politicas/", headers=t, json={"nombre": "P", "descripcion": "d"}).status_code == 403
    assert client.get("/politicas/").status_code == 200  # consultar es público
