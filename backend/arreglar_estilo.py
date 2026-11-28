"""
Corrige automáticamente los avisos de flake8 (PEP 8) del proyecto PAT.
Ejecutar DENTRO de la carpeta backend, con el entorno virtual activo:

    python arreglar_estilo.py

Qué hace:
  1) Da formato PEP 8 con ruff format (líneas de máx. 120 caracteres).
  2) Quita imports sin usar (F401) y f-strings sin variables (F541), sin tocar models/__init__.py.
  3) Aplica 7 correcciones manuales (imports repetidos, variable 'l', función duplicada...).
  4) Ejecuta flake8 al final para comprobar.
No cambia la lógica del programa. Haz un commit de git antes de correrlo, por si quieres comparar.
"""
import subprocess
import sys
from pathlib import Path

CARPETAS = ["app", "tests"]


def run(cmd):
    print(">", " ".join(cmd))
    return subprocess.run(cmd).returncode


def reemplazar(ruta, viejo, nuevo):
    p = Path(ruta)
    if not p.exists():
        print(f"   [aviso] no existe {ruta}")
        return
    s = p.read_text(encoding="utf-8")
    if viejo not in s:
        print(f"   [aviso] ya estaba corregido o cambió: {ruta}")
        return
    p.write_text(s.replace(viejo, nuevo, 1), encoding="utf-8")
    print(f"   [ok] {ruta}")


def correcciones_manuales():
    # 1) maps.py: imports repetidos a mitad del archivo + variable ambigua 'l'
    p = Path("app/core/maps.py")
    if p.exists():
        s = p.read_text(encoding="utf-8")
        marca = "return None, None"
        rep = "import re\nimport unicodedata\n"
        i = s.find(rep, s.find(marca)) if marca in s else -1
        if i != -1:
            s = s[:i] + s[i + len(rep):]
        s = s.replace("key=lambda l: 0 if pista in _norm(l.address) else 1",
                      "key=lambda lug: 0 if pista in _norm(lug.address) else 1")
        s = s.replace("[_a_lugar(l) for l in resultados]", "[_a_lugar(lug) for lug in resultados]")
        p.write_text(s, encoding="utf-8")
        print("   [ok] app/core/maps.py")

    # 2) línea demasiado larga
    reemplazar(
        "app/layers/business/plan_viaje_service.py",
        '"El plan de viaje no tiene origen y destino definidos. Por favor, vuelve a crear el plan o edítalo desde Mis Viajes.",',
        '"El plan de viaje no tiene origen y destino definidos. "\n'
        '                    "Por favor, vuelve a crear el plan o edítalo desde Mis Viajes.",',
    )

    # 3) import de Session repetido
    reemplazar(
        "app/layers/business/solicitud_proveedor_service.py",
        "from sqlmodel import Session\nfrom sqlmodel import Session, select",
        "from sqlmodel import Session, select",
    )

    # 4) variable ambigua 'l' en ubicacion_service
    p = Path("app/layers/business/ubicacion_service.py")
    if p.exists():
        s = p.read_text(encoding="utf-8")
        a, b = s.find("        def armar(l):"), s.find("        resp = armar(lugar)")
        if a != -1 and b != -1:
            bloque = (s[a:b].replace("armar(l)", "armar(lug)")
                      .replace('l["', 'lug["').replace("l.get(", "lug.get("))
            p.write_text(s[:a] + bloque + s[b:], encoding="utf-8")
            print("   [ok] app/layers/business/ubicacion_service.py")

    # 5) función duplicada: la segunda definición ya sobrescribía a la primera (código muerto)
    reemplazar(
        "app/layers/data/servicio_repository.py",
        "    @staticmethod\n    def obtener_todos_los_servicios(db: Session) -> List[Servicio]:\n"
        "        return db.exec(select(Servicio).where(Servicio.activo == True)).all()\n\n",
        "",
    )

    # 6) import de Resena repetido en models/__init__.py
    reemplazar(
        "app/layers/models/__init__.py",
        "from .resena import Resena, ResenaCreate, ResenaUpdate, ResenaResponse, EstadoResena\n",
        "",
    )

    # 7) import al medio del archivo en routers/servicio.py
    reemplazar("app/layers/routers/servicio.py", "from typing import List  # Agrega esto", "from typing import Any, List")
    reemplazar("app/layers/routers/servicio.py", 'from typing import Any\n\n\n@router.get("/"', '\n@router.get("/"')

    # 8) engine con echo=True imprime TODAS las consultas SQL y distorsiona la prueba de carga
    reemplazar("app/db/session.py", "create_engine(settings.DATABASE_URL, echo=True)",
               "create_engine(settings.DATABASE_URL, echo=False)")


def main():
    if not Path("app").exists():
        sys.exit("Ejecuta este script dentro de la carpeta backend (donde está la carpeta app).")
    run(["ruff", "format", "--line-length", "120", *CARPETAS])
    run(["ruff", "check", "--isolated", "--select", "F401,F541", "--fix",
         "--exclude", "app/layers/models/__init__.py", *CARPETAS])
    print("Correcciones manuales:")
    correcciones_manuales()
    run(["ruff", "format", "--line-length", "120", *CARPETAS])
    print("\nVerificación final con flake8:")
    codigo = run(["flake8", *CARPETAS])
    print("\nRESULTADO:", "LIMPIO (sin avisos)" if codigo == 0 else "quedan avisos, revísalos arriba")
    sys.exit(codigo)


if __name__ == "__main__":
    main()
