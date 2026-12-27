"""Las pruebas usan la base asistente_test (nunca la de trabajo) y deshacen todo al terminar cada una.

Ollama y el servidor MCP se reemplazan por simulados:
- OllamaSimulado responde lo que cada prueba le guiona (texto o llamadas a herramientas).
- McpSimulado ejecuta el SQL de verdad sobre la base de ventas ficticia (SQLite), así las
  herramientas se prueban con datos reales y sin levantar el servidor MCP.
"""
import contextlib
import os
import sqlite3
import sys
from pathlib import Path

from dotenv import dotenv_values

_SRC = Path(__file__).resolve().parents[1]
_RAIZ = _SRC.parents[1]

# Antes de importar la app: apuntar DATABASE_URL a la base de pruebas.
_url = os.environ.get("TEST_DATABASE_URL")
if not _url:
    _base = dotenv_values(_SRC / ".env").get("DATABASE_URL")
    if not _base:
        raise RuntimeError("Define TEST_DATABASE_URL o DATABASE_URL en src/.env (ver .env.example)")
    _url = _base.rsplit("/", 1)[0] + "/asistente_test"
if not _url.rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError("Las pruebas solo corren contra una base cuyo nombre termine en _test")
os.environ["DATABASE_URL"] = _url

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.clients.mcp_sql import ResultadoHerramienta  # noqa: E402
from app.core.database import engine  # noqa: E402
from app.dependencies.database import get_db  # noqa: E402
from app.dependencies.servicios import get_abrir_sesion, get_mcp, get_ollama, get_rag  # noqa: E402
from app.exceptions.herramientas import McpNoDisponibleException  # noqa: E402
from app.exceptions.llm import OllamaNoDisponibleException  # noqa: E402
from app.main import app  # noqa: E402
from app.services import esquema_service  # noqa: E402

sys.path.insert(0, str(_RAIZ / "scripts"))
import crear_datos  # noqa: E402


def llamada(nombre: str, **argumentos) -> dict:
    """Respuesta guionada del modelo que pide una herramienta."""
    return {"contenido": "", "llamadas": [{"nombre": nombre, "argumentos": argumentos}]}


def texto(contenido: str) -> dict:
    """Respuesta guionada del modelo con el texto final."""
    return {"contenido": contenido, "llamadas": []}


class OllamaSimulado:
    modelo = "modelo-simulado"

    def __init__(self):
        self.guion: list[dict] = []
        self.llamadas_recibidas: list[dict] = []  # {"mensajes", "herramientas"} de cada chat()
        self.caido = False

    def chat(self, mensajes, herramientas=None):
        if self.caido:
            raise OllamaNoDisponibleException()
        self.llamadas_recibidas.append({"mensajes": [dict(m) for m in mensajes], "herramientas": herramientas})
        if not self.guion:
            return texto("Respuesta por defecto.")
        return self.guion.pop(0)

    def estado(self):
        return {"status": "no disponible", "modelo": self.modelo} if self.caido else {"status": "ok", "modelo": self.modelo}


class McpSimulado:
    """Imita a mcp-sql-explorer: solo SELECT, mismas formas de respuesta."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.caido = False
        self.llamadas: list[tuple[str, dict]] = []

    def llamar(self, herramienta, argumentos):
        if self.caido:
            raise McpNoDisponibleException()
        self.llamadas.append((herramienta, argumentos))
        con = sqlite3.connect(f"file:{self.ruta.as_posix()}?mode=ro", uri=True)
        try:
            if herramienta == "listar_tablas":
                nombres = [f[0] for f in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
                return ResultadoHerramienta(True, {"motor": "sqlite", "total": len(nombres),
                                                   "tablas": [{"nombre": n, "tipo": "tabla"} for n in nombres]})
            if herramienta == "describir_tabla":
                tabla = argumentos["tabla"]
                columnas = [{"nombre": c[1], "tipo": c[2], "acepta_nulos": not c[3], "clave_primaria": bool(c[5])}
                            for c in con.execute(f"PRAGMA table_info({tabla})")]
                if not columnas:
                    return ResultadoHerramienta(False, error=f"La tabla '{tabla}' no existe.")
                fks = [{"columnas": [f[3]], "tabla_referida": f[2], "columnas_referidas": [f[4]]}
                       for f in con.execute(f"PRAGMA foreign_key_list({tabla})")]
                return ResultadoHerramienta(True, {"nombre": tabla, "columnas": columnas, "claves_foraneas": fks})
            if herramienta == "ejecutar_consulta":
                sql = argumentos["sql"]
                if not sql.lstrip().lower().startswith(("select", "with")):
                    return ResultadoHerramienta(False, error="Solo se permiten consultas de lectura (SELECT).")
                limite = argumentos.get("limite") or 100
                try:
                    cur = con.execute(sql)
                except sqlite3.Error as e:
                    return ResultadoHerramienta(False, error=f"La base de datos rechazó la consulta: {e}")
                filas = cur.fetchmany(limite + 1)
                return ResultadoHerramienta(True, {
                    "columnas": [d[0] for d in cur.description], "filas": [list(f) for f in filas[:limite]],
                    "total_filas": min(len(filas), limite), "truncado": len(filas) > limite, "limite": limite})
            return ResultadoHerramienta(False, error=f"Herramienta desconocida: {herramienta}")
        finally:
            con.close()

    def estado(self):
        return {"status": "no disponible"} if self.caido else {"status": "ok", "herramientas": []}


class RagSimulado:
    def __init__(self):
        self.preguntas: list[str] = []

    def preguntar(self, pregunta):
        self.preguntas.append(pregunta)
        return {"ok": True, "respuesta": "Las laptops tienen 12 meses de garantía [1].",
                "fuentes": ["politica-de-garantias.md"], "error": None}

    def estado(self):
        return {"status": "ok"}


@pytest.fixture(scope="session")
def ruta_tienda(tmp_path_factory) -> Path:
    return crear_datos.crear(tmp_path_factory.mktemp("datos") / "tienda.db")


@pytest.fixture(scope="session", autouse=True)
def _base_de_pruebas():
    """Recrea las tablas con las migraciones (así también se prueban)."""
    cfg = Config(str(_SRC / "alembic.ini"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture
def db():
    conexion = engine.connect()
    transaccion = conexion.begin()
    sesion = Session(bind=conexion, join_transaction_mode="create_savepoint",
                     autoflush=False, expire_on_commit=False)
    yield sesion
    sesion.close()
    transaccion.rollback()
    conexion.close()


@pytest.fixture
def ollama():
    return OllamaSimulado()


@pytest.fixture
def mcp(ruta_tienda):
    esquema_service.limpiar_cache()
    return McpSimulado(ruta_tienda)


@pytest.fixture
def rag():
    return RagSimulado()


@pytest.fixture
def client(db, ollama, mcp):
    def _get_db():
        yield db

    @contextlib.contextmanager
    def _abrir_sesion():
        yield db  # la misma sesión de la prueba (se deshace al terminar)

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_abrir_sesion] = lambda: _abrir_sesion
    app.dependency_overrides[get_ollama] = lambda: ollama
    app.dependency_overrides[get_mcp] = lambda: mcp
    app.dependency_overrides[get_rag] = lambda: None
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def leer_eventos(respuesta) -> list[tuple[str, dict]]:
    """Convierte el cuerpo SSE en [(evento, datos), ...]."""
    import json

    eventos = []
    for bloque in respuesta.text.strip().split("\n\n"):
        evento = datos = None
        for linea in bloque.splitlines():
            if linea.startswith("event: "):
                evento = linea[7:]
            elif linea.startswith("data: "):
                datos = json.loads(linea[6:])
        eventos.append((evento, datos))
    return eventos


@pytest.fixture
def conversar(client):
    """Crea una conversación (o usa la dada), hace la pregunta y devuelve los eventos SSE."""

    def _conversar(pregunta: str, id_conversacion: int | None = None):
        if id_conversacion is None:
            id_conversacion = client.post("/api/conversaciones", json={}).json()["data"]["id"]
        r = client.post(f"/api/conversaciones/{id_conversacion}/mensajes", json={"pregunta": pregunta})
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("text/event-stream")
        return id_conversacion, leer_eventos(r)

    return _conversar
