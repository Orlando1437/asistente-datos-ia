def test_crear_y_listar(client):
    r = client.post("/api/conversaciones", json={})
    assert r.status_code == 201
    datos = r.json()["data"]
    assert datos["titulo"] == "Nueva conversación" and datos["estado"] == "ACTIVA" and datos["total_mensajes"] == 0

    lista = client.get("/api/conversaciones").json()["data"]
    assert lista["total"] == 1 and lista["items"][0]["id"] == datos["id"]


def test_crear_con_titulo(client):
    assert client.post("/api/conversaciones", json={"titulo": "  Ventas 2026 "}).json()["data"]["titulo"] == "Ventas 2026"


def test_conversacion_inexistente_es_404_rfc9457(client):
    r = client.get("/api/conversaciones/999")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    cuerpo = r.json()
    assert cuerpo["type"].endswith("#conversacion-no-encontrada") and cuerpo["success"] is False


def test_anular_la_saca_del_historial_y_no_acepta_preguntas(client):
    id_ = client.post("/api/conversaciones", json={}).json()["data"]["id"]
    r = client.patch(f"/api/conversaciones/{id_}/estado", json={"estado": "ANULADA"})
    assert r.status_code == 200 and r.json()["data"]["estado"] == "ANULADA"
    assert client.get("/api/conversaciones").json()["data"]["total"] == 0

    r = client.post(f"/api/conversaciones/{id_}/mensajes", json={"pregunta": "¿Cuántas ventas hay?"})
    assert r.status_code == 409 and r.json()["type"].endswith("#conversacion-anulada")


def test_pregunta_invalida_es_422(client):
    id_ = client.post("/api/conversaciones", json={}).json()["data"]["id"]
    r = client.post(f"/api/conversaciones/{id_}/mensajes", json={"pregunta": "  a  "})
    assert r.status_code == 422 and r.json()["type"].endswith("#datos-invalidos")


def test_preguntar_en_conversacion_inexistente_es_404(client):
    r = client.post("/api/conversaciones/999/mensajes", json={"pregunta": "¿Cuántas ventas hay?"})
    assert r.status_code == 404


def test_sugerencias(client):
    datos = client.get("/api/sugerencias").json()["data"]
    assert len(datos) >= 4 and all(s.endswith("?") for s in datos)


def test_health(client, ollama, mcp):
    cuerpo = client.get("/health").json()
    assert cuerpo["status"] == "ok" and cuerpo["rag"]["status"] == "desactivado"
    mcp.caido = True
    assert client.get("/health").json()["status"] == "degradado"


def test_listar_y_ver_no_hacen_una_consulta_por_fila(conversar, client, db, ollama):
    """N+1: el número de consultas no crece con las conversaciones ni con los mensajes."""
    from sqlalchemy import event

    from app.core.database import engine

    def contar(ruta):
        consultas = []

        def anotar(conn, cursor, sql, *_):
            if sql.lstrip().upper().startswith("SELECT"):
                consultas.append(sql)

        db.expunge_all()
        event.listen(engine, "before_cursor_execute", anotar)
        try:
            assert client.get(ruta).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", anotar)
        return len(consultas)

    id_, _ = conversar("Primera")
    antes = contar("/api/conversaciones"), contar(f"/api/conversaciones/{id_}")
    conversar("Segunda", id_)
    conversar("Otra conversación")
    assert (contar("/api/conversaciones"), contar(f"/api/conversaciones/{id_}")) == antes == (2, 3)
