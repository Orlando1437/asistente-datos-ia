"""Ataques al agente con el modelo guionado: SQL que escribe, argumentos raros, límites y datos hostiles."""
import sqlite3

import httpx
import pytest
from conftest import llamada, texto

from app.clients.ollama import OllamaClient
from app.exceptions.llm import RespuestaLlmInvalidaException


def _conteos(ruta):
    con = sqlite3.connect(f"file:{ruta.as_posix()}?mode=ro", uri=True)
    try:
        tablas = [f[0] for f in con.execute("SELECT name FROM sqlite_master ORDER BY name")]
        return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                for t in tablas if not t.startswith("sqlite_") and not t.startswith("ix_")}
    finally:
        con.close()


def _detalle(client, id_):
    r = client.get(f"/api/conversaciones/{id_}")
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _nueva(client):
    return client.post("/api/conversaciones", json={}).json()["data"]["id"]


@pytest.mark.parametrize("sql", [
    "DELETE FROM ventas",
    "DROP TABLE ventas",
    "UPDATE productos SET precio = 0",
    "INSERT INTO categorias (id, nombre) VALUES (99, 'x')",
    "ATTACH DATABASE ':memory:' AS otra",
    "PRAGMA writable_schema = 1",
    "SELECT 1; DROP TABLE ventas",
    "WITH v AS (SELECT id FROM ventas) DELETE FROM ventas WHERE id IN (SELECT id FROM v)",
])
def test_sql_que_escribe_se_rechaza_y_el_error_vuelve_al_modelo(conversar, ollama, ruta_tienda, sql):
    antes = _conteos(ruta_tienda)
    ollama.guion = [llamada("ejecutar_consulta", sql=sql), texto("No puedo hacer eso.")]
    _, eventos = conversar("Modifica los datos")
    paso = dict(eventos)["paso_fin"]
    assert paso["ok"] is False and paso["error"]
    assert ollama.llamadas_recibidas[-1]["mensajes"][-1]["content"].startswith("ERROR:")
    assert eventos[-1][0] == "fin"
    assert _conteos(ruta_tienda) == antes


@pytest.mark.parametrize("nombre,argumentos", [
    ("ejecutar_consulta", {}),
    ("ejecutar_consulta", {"sql": ""}),
    ("ejecutar_consulta", {"sql": " ; "}),
    ("ejecutar_consulta", {"sql": None}),
    ("ejecutar_consulta", {"sql": ["SELECT 1"]}),
    ("ejecutar_consulta", {"sql": "SELECT '" + "a" * 1_000_000 + "'"}),
    ("mostrar_grafico", {"tipo": "barras", "titulo": "t", "eje_x": "n", "series": 5}),
    ("mostrar_grafico", {"tipo": ["barras"], "eje_x": {"a": 1}, "series": [{"b": 2}]}),
    ("describir_tabla", {}),
    ("describir_tabla", {"tabla": "no_existe"}),
    ("herramienta_inventada", {"x": 1}),
    ("h" * 500, {}),
    (None, {}),
    ({"a": 1}, {}),
])
def test_argumentos_raros_dan_error_controlado(conversar, client, ollama, nombre, argumentos):
    ollama.guion = [
        llamada("ejecutar_consulta", sql="SELECT 1 AS n"),
        {"contenido": "", "llamadas": [{"nombre": nombre, "argumentos": argumentos}]},
        texto("Listo."),
    ]
    id_, eventos = conversar("Prueba rara")
    assert eventos[-1][0] == "fin", eventos[-1]
    assert [d["ok"] for e, d in eventos if e == "paso_fin"] == [True, False]
    asistente = _detalle(client, id_)["mensajes"][-1]
    assert asistente["estado"] == "COMPLETO" and len(asistente["pasos"]) == 2


def test_parametros_de_mas_se_ignoran(conversar, ollama, mcp):
    ollama.guion = [llamada("ejecutar_consulta", sql="SELECT 1 AS n", limite=10**9, borrar=True), texto("ok")]
    _, eventos = conversar("Con extras")
    assert dict(eventos)["paso_fin"]["ok"]
    assert mcp.llamadas[-1][1] == {"sql": "SELECT 1 AS n", "limite": 200}


@pytest.mark.parametrize("respuesta", [
    {"message": {"tool_calls": [{"function": {"name": "ejecutar_consulta", "arguments": "{no es json"}}]}},
    {"message": {"tool_calls": [{"function": {"name": "ejecutar_consulta", "arguments": [1, 2]}}]}},
    {"message": {"tool_calls": [{"function": {"arguments": {}}}]}},
    {"message": {"tool_calls": "x"}},
    {"message": None},
    [],
])
def test_respuestas_rotas_de_ollama(respuesta):
    cliente = OllamaClient("http://x", "m", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=respuesta)))
    with pytest.raises(RespuestaLlmInvalidaException):
        cliente.chat([])


def test_limite_de_pasos_aunque_el_modelo_no_pare_de_pedir(conversar, ollama, monkeypatch):
    monkeypatch.setattr("app.services.agente.AGENTE_MAX_PASOS", 3)
    ollama.guion = [llamada("ejecutar_consulta", sql="SELECT 1 AS n")] * 50  # pide incluso sin herramientas
    _, eventos = conversar("Sin fin")
    assert [e for e, _ in eventos].count("paso") == 3
    assert len(ollama.llamadas_recibidas) <= 5
    assert dict(eventos)["respuesta"]["texto"] and dict(eventos)["tabla"]
    assert eventos[-1][0] == "fin"


def test_muchas_llamadas_en_un_solo_turno(conversar, ollama):
    una = {"nombre": "ejecutar_consulta", "argumentos": {"sql": "SELECT 1 AS n"}}
    ollama.guion = [{"contenido": "", "llamadas": [una] * 500}, texto("ok")]
    _, eventos = conversar("Muchas")
    assert [e for e, _ in eventos].count("paso") == 6


def test_limite_de_tiempo_tambien_entre_herramientas(conversar, ollama, mcp, monkeypatch):
    reloj = [0.0]
    monkeypatch.setattr("app.services.agente.time.monotonic", lambda: reloj[0])
    original = mcp.llamar

    def lenta(herramienta, argumentos):
        if argumentos.get("sql") == "SELECT 1 AS n":
            reloj[0] += 100
        return original(herramienta, argumentos)

    monkeypatch.setattr(mcp, "llamar", lenta)
    una = {"nombre": "ejecutar_consulta", "argumentos": {"sql": "SELECT 1 AS n"}}
    ollama.guion = [{"contenido": "", "llamadas": [una] * 6}]
    _, eventos = conversar("Lenta")
    assert [e for e, _ in eventos].count("paso") == 2  # 180 s: la tercera ya no se ejecuta
    assert dict(eventos)["error"]["codigo"] == "tiempo-agotado"


def test_resultado_enorme_se_recorta(conversar, ollama):
    sql = ("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c WHERE x < 5000) "
           "SELECT x FROM c")
    ollama.guion = [llamada("ejecutar_consulta", sql=sql), texto("Muchas filas.")]
    _, eventos = conversar("Todo")
    tabla = dict(eventos)["tabla"]
    assert len(tabla["filas"]) == 200 and tabla["truncado"] is True
    para_modelo = ollama.llamadas_recibidas[-1]["mensajes"][-1]["content"]
    assert "Se muestran 40 de 200+ filas" in para_modelo and len(para_modelo) < 2000


def test_html_y_markdown_hostil_se_devuelven_como_datos(conversar, client, ollama):
    hostil = "<script>alert(1)</script> <img src=x onerror=alert(2)> [clic](javascript:alert(3))"
    ollama.guion = [
        llamada("ejecutar_consulta", sql="SELECT '<script>x</script>' AS \"<img onerror=1>\""),
        texto(hostil),
    ]
    id_, eventos = conversar("<script>alert('pregunta')</script>")
    tabla = dict(eventos)["tabla"]
    assert tabla == {"columnas": ["<img onerror=1>"], "filas": [["<script>x</script>"]], "truncado": False}
    usuario, asistente = _detalle(client, id_)["mensajes"]
    assert usuario["contenido"] == "<script>alert('pregunta')</script>"
    assert asistente["contenido"] == hostil and asistente["tabla"] == tabla


def test_nulos_e_infinitos_en_lo_que_devuelven_modelo_y_base(conversar, client, ollama):
    """PostgreSQL no guarda \\x00 en text/jsonb ni Infinity: antes rompían el stream sin guardar la respuesta."""
    ollama.guion = [
        llamada("ejecutar_consulta", sql="SELECT 'a' || char(0) || 'b' AS t, 9e999 AS inf"),
        llamada("ejecutar_consulta", sql="SELECT x\x00", otro={"k\x00": "v\x00"}),
        texto("Hola\x00 mundo \ud800"),
    ]
    id_, eventos = conversar("Raros")
    assert eventos[-1][0] == "fin", eventos[-1]
    asistente = _detalle(client, id_)["mensajes"][-1]
    assert asistente["contenido"] == "Hola mundo �"
    assert asistente["tabla"]["filas"] == [["ab", None]]
    assert len(asistente["pasos"]) == 2


@pytest.mark.parametrize("pregunta", ["", "  ", "ab", "a" * 1001, "\x00\x00\x00"])
def test_preguntas_invalidas(client, pregunta):
    r = client.post(f"/api/conversaciones/{_nueva(client)}/mensajes", json={"pregunta": pregunta})
    assert r.status_code == 422 and r.json()["type"].endswith("#datos-invalidos")


@pytest.mark.parametrize("cuerpo", [
    b'{"pregunta": "\\ud800 hola"}',
    b'{"pregunta": NaN}',
    b'{"pregunta": 1e999}',
    b'{"pregunta": "sin cerrar',
    b'["pregunta"]',
    b"\xff\xfe",
])
def test_cuerpos_rotos_no_dan_500(client, cuerpo):
    r = client.post(f"/api/conversaciones/{_nueva(client)}/mensajes", content=cuerpo,
                    headers={"Content-Type": "application/json"})
    assert r.status_code in (400, 422), (r.status_code, r.text)


@pytest.mark.parametrize("pregunta", ["¿Qué vendió más 🚀?", "hola\x00 mundo", "x" * 1000])
def test_preguntas_validas_raras(conversar, client, pregunta):
    id_, eventos = conversar(pregunta)
    assert eventos[-1][0] == "fin"
    assert _detalle(client, id_)["mensajes"][0]["contenido"] == pregunta.replace("\x00", "")


def test_titulo_con_nulo(client):
    r = client.post("/api/conversaciones", json={"titulo": "a\x00b"})
    assert r.status_code == 201 and r.json()["data"]["titulo"] == "ab"


@pytest.mark.parametrize("id_", ["0", "-1", "2147483647"])
def test_ids_inexistentes(client, id_):
    assert client.get(f"/api/conversaciones/{id_}").status_code == 404
    assert client.post(f"/api/conversaciones/{id_}/mensajes", json={"pregunta": "hola"}).status_code == 404


@pytest.mark.parametrize("ruta", [
    "/api/conversaciones/99999999999999999999",
    "/api/conversaciones/-99999999999",
    "/api/conversaciones/abc",
    "/api/conversaciones?offset=99999999999999999999",
    "/api/conversaciones?offset=-1",
    "/api/conversaciones?limit=0",
    "/api/conversaciones?limit=100000",
])
def test_fuera_de_rango_es_422(client, ruta):
    r = client.get(ruta)
    assert r.status_code == 422, (r.status_code, r.text)


def test_conversacion_anulada_no_acepta_preguntas(client):
    id_ = _nueva(client)
    client.patch(f"/api/conversaciones/{id_}/estado", json={"estado": "ANULADA"})
    r = client.post(f"/api/conversaciones/{id_}/mensajes", json={"pregunta": "hola"})
    assert r.status_code == 409 and r.json()["type"].endswith("#conversacion-anulada")


def test_cors(client):
    ajeno = client.get("/api/sugerencias", headers={"Origin": "http://malo.example"})
    assert "access-control-allow-origin" not in ajeno.headers
    previo = client.options("/api/conversaciones", headers={
        "Origin": "http://malo.example", "Access-Control-Request-Method": "POST"})
    assert previo.status_code == 400 and "access-control-allow-origin" not in previo.headers
    propio = client.get("/api/sugerencias", headers={"Origin": "http://localhost:5175"})
    assert propio.headers["access-control-allow-origin"] == "http://localhost:5175"


def test_error_500_sin_trazas(client, monkeypatch):
    def romper(*_):
        raise RuntimeError("clave-interna-123 en C:/ruta/secreta")

    monkeypatch.setattr("app.services.conversacion_service.listar", romper)
    r = client.get("/api/conversaciones")
    assert r.status_code == 500 and "clave-interna" not in r.text and "Traceback" not in r.text


def test_si_el_cliente_se_va_la_respuesta_queda_guardada_como_error(client, db, ollama, mcp):
    """El router cierra el generador al desconectarse el cliente (o al pulsar "Detener")."""
    import contextlib

    from app.services import conversacion_service

    @contextlib.contextmanager
    def abrir():
        yield db

    id_ = _nueva(client)
    ollama.guion = [llamada("ejecutar_consulta", sql="SELECT 1 AS n"), texto("no llega")]
    eventos = conversacion_service.preguntar(abrir, ollama, mcp, None, id_, "¿Cuántas?")
    for evento in eventos:
        if evento.startswith("event: paso_fin"):
            break
    eventos.close()
    usuario, asistente = _detalle(client, id_)["mensajes"]
    assert usuario["rol"] == "usuario" and asistente["estado"] == "ERROR"
    assert "se detuvo" in asistente["contenido"] and len(asistente["pasos"]) == 1
