"""
Prueba de carga de PAT (Taller 6) - RNF-01, RNF-02, RNF-03.

Con la API encendida (uvicorn app.main:app --port 8000):
    locust -f locustfile.py --host http://localhost:8000
Abrir http://localhost:8089, poner 50 usuarios, spawn rate 5 y pulsar "Start swarming".

Al detener la prueba (botón Stop) se imprime en la terminal si se cumplieron los umbrales:
    - percentil 95 < 1500 ms
    - fallos < 1 %
"""
from locust import HttpUser, task, between, events

P95_MAX_MS = 1500
FALLOS_MAX_PCT = 1.0


class Turista(HttpUser):
    """Turista que navega el catálogo público (rutas GET sin login)."""

    wait_time = between(1, 3)

    @task(3)
    def ver_servicios(self):
        self.client.get("/servicios/", name="GET /servicios/")

    @task(2)
    def ver_hospedajes(self):
        self.client.get("/servicios/hospedajes", name="GET /servicios/hospedajes")

    @task(2)
    def ver_restaurantes(self):
        self.client.get("/servicios/gastronomia/restaurantes", name="GET /servicios/gastronomia/restaurantes")

    @task(1)
    def ver_ciudades(self):
        self.client.get("/ciudades/", name="GET /ciudades/")


@events.test_stop.add_listener
def evaluar_umbrales(environment, **kwargs):
    total = environment.stats.total
    if total.num_requests == 0:
        return
    p95 = total.get_response_time_percentile(0.95)
    fallos = total.fail_ratio * 100
    ok_p95 = p95 < P95_MAX_MS
    ok_fallos = fallos < FALLOS_MAX_PCT
    print("\n===== RESULTADO RNF DE DESEMPEÑO =====")
    print(f"Peticiones: {total.num_requests} | RPS: {total.total_rps:.1f}")
    print(f"P95: {p95:.0f} ms (umbral < {P95_MAX_MS} ms) -> {'CUMPLE' if ok_p95 else 'NO CUMPLE'}")
    print(f"Fallos: {fallos:.2f} % (umbral < {FALLOS_MAX_PCT} %) -> {'CUMPLE' if ok_fallos else 'NO CUMPLE'}")
    if not (ok_p95 and ok_fallos):
        environment.process_exit_code = 1
