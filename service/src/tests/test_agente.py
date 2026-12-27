"""El ciclo del agente de punta a punta: endpoint → SSE → base de datos (modelo guionado, SQL real)."""
from conftest import llamada, texto

SQL_CATEGORIAS = (
    "SELECT c.nombre AS categoria, ROUND(SUM(d.cantidad * d.precio_unitario), 2) AS importe "
    "FROM detalle_ventas d JOIN productos p ON p.id = d.producto_id JOIN categorias c ON c.id = p.categoria_id "
    "JOIN ventas v ON v.id = d.venta_id WHERE v.estado = 'pagada' GROUP BY c.nombre ORDER BY importe DESC"
)


def nombres(eventos):
    return [e for e, _ in eventos]


def test_consulta_grafico_y_respuesta(conversar, client, ollama):
    ollama.guion = [
        llamada("ejecutar_consulta", sql=SQL_CATEGORIAS),
        llamada("mostrar_grafico", tipo="barras", titulo="Ventas por categoría", eje_x="categoria", series=["importe"]),
        texto("La categoría que más vendió es **Laptops**."),
    ]
    id_, eventos = conversar("¿Qué categoría vendió más?")
    assert nombres(eventos) == ["inicio", "paso", "paso_fin", "paso", "paso_fin", "tabla", "grafico", "respuesta", "fin"]

    paso = next(d for e, d in eventos if e == "paso_fin")
    assert paso["ok"] and paso["herramienta"] == "ejecutar_consulta" and paso["resumen"] == "6 filas"
    tabla = dict(eventos)["tabla"]
    assert tabla["columnas"] == ["categoria", "importe"] and tabla["filas"][0][0] == "Laptops"
    grafico = dict(eventos)["grafico"]
    assert grafico["tipo"] == "barras" and grafico["datos"][0] == {"categoria": "Laptops", "importe": tabla["filas"][0][1]}

    # Todo quedó guardado: pregunta, respuesta, pasos, tabla y gráfico; el título es la pregunta.
    detalle = client.get(f"/api/conversaciones/{id_}").json()["data"]
    assert detalle["titulo"] == "¿Qué categoría vendió más?"
    usuario, asistente = detalle["mensajes"]
    assert usuario["rol"] == "usuario" and asistente["rol"] == "asistente" and asistente["estado"] == "COMPLETO"
    assert [p["herramienta"] for p in asistente["pasos"]] == ["ejecutar_consulta", "mostrar_grafico"]
    assert asistente["tabla"] == tabla and asistente["grafico"] == grafico
    assert asistente["modelo"] == "modelo-simulado" and asistente["segundos"] is not None


def test_el_esquema_va_en_el_prompt_y_el_resultado_vuelve_al_modelo(conversar, ollama):
    ollama.guion = [llamada("ejecutar_consulta", sql="SELECT COUNT(*) AS n FROM ventas"), texto("Hay ventas.")]
    conversar("¿Cuántas ventas hay?")
    primera, segunda = ollama.llamadas_recibidas
    sistema = primera["mensajes"][0]["content"]
    assert "ventas(id INTEGER PK, fecha TEXT, cliente_id INTEGER → clientes.id" in sistema
    assert "base de documentos" not in sistema.lower() or "no tienes acceso a documentos" in sistema
    assert {h["function"]["name"] for h in primera["herramientas"]} == {
        "ejecutar_consulta", "mostrar_grafico", "listar_tablas", "describir_tabla"}  # sin RAG configurado
    herramienta = segunda["mensajes"][-1]
    assert herramienta["role"] == "tool" and '"n"' in herramienta["content"]


def test_sql_con_error_el_agente_lo_ve_y_corrige(conversar, ollama):
    ollama.guion = [
        llamada("ejecutar_consulta", sql="SELECT total FROM ventas"),
        llamada("ejecutar_consulta", sql="SELECT COUNT(*) AS n FROM ventas"),
        texto("Listo."),
    ]
    _, eventos = conversar("¿Cuántas ventas hay?")
    pasos = [d for e, d in eventos if e == "paso_fin"]
    assert pasos[0]["ok"] is False and "no such column: total" in pasos[0]["error"]
    assert pasos[1]["ok"] is True
    assert "ERROR:" in ollama.llamadas_recibidas[1]["mensajes"][-1]["content"]


def test_consultas_que_modifican_datos_se_rechazan(conversar, ollama):
    ollama.guion = [llamada("ejecutar_consulta", sql="DELETE FROM ventas"), texto("No puedo borrar datos.")]
    _, eventos = conversar("Borra las ventas")
    paso = dict(eventos)["paso_fin"]
    assert paso["ok"] is False and "lectura" in paso["error"]


def test_limite_de_pasos_obliga_a_responder(conversar, ollama, monkeypatch):
    monkeypatch.setattr("app.services.agente.AGENTE_MAX_PASOS", 2)
    consulta = llamada("ejecutar_consulta", sql="SELECT 1 AS uno")
    ollama.guion = [consulta, consulta, consulta, texto("Respuesta con lo obtenido.")]
    _, eventos = conversar("Pregunta difícil")
    assert nombres(eventos).count("paso") == 2
    # La última llamada al modelo va sin herramientas: tiene que responder con texto.
    assert ollama.llamadas_recibidas[-1]["herramientas"] is None
    assert dict(eventos)["respuesta"]["texto"] == "Respuesta con lo obtenido."


def test_herramienta_desconocida(conversar, ollama):
    ollama.guion = [llamada("borrar_todo"), texto("Uy.")]
    _, eventos = conversar("Haz algo")
    paso = dict(eventos)["paso_fin"]
    assert paso["ok"] is False and "no existe" in paso["error"]


def test_historial_de_la_conversacion_va_al_modelo(conversar, ollama):
    ollama.guion = [texto("En 2026 vendió más Laptops.")]
    id_, _ = conversar("¿Qué categoría vendió más en 2026?")
    ollama.guion = [texto("En 2025 también.")]
    conversar("¿Y en 2025?", id_)
    mensajes = ollama.llamadas_recibidas[-1]["mensajes"]
    assert [m["role"] for m in mensajes] == ["system", "user", "assistant", "user"]
    assert mensajes[1]["content"] == "¿Qué categoría vendió más en 2026?"
    assert mensajes[2]["content"] == "En 2026 vendió más Laptops."


def test_ollama_apagado_da_evento_error_y_queda_guardado(conversar, client, ollama):
    ollama.caido = True
    id_, eventos = conversar("¿Cuántas ventas hay?")
    assert nombres(eventos) == ["inicio", "error"]
    assert dict(eventos)["error"]["codigo"] == "ollama-no-disponible"
    asistente = client.get(f"/api/conversaciones/{id_}").json()["data"]["mensajes"][-1]
    assert asistente["estado"] == "ERROR" and "Ollama" in asistente["contenido"]


def test_mcp_apagado_da_evento_error(conversar, mcp):
    mcp.caido = True
    _, eventos = conversar("¿Cuántas ventas hay?")
    assert dict(eventos)["error"]["codigo"] == "mcp-no-disponible"


def test_las_respuestas_con_error_no_entran_al_historial(conversar, ollama):
    ollama.caido = True
    id_, _ = conversar("Primera")
    ollama.caido = False
    ollama.guion = [texto("ok")]
    conversar("Segunda", id_)
    roles = [m["role"] for m in ollama.llamadas_recibidas[-1]["mensajes"]]
    assert roles == ["system", "user"]


def test_documentos_con_rag(client, ollama, rag):
    from app.dependencies.servicios import get_rag
    from app.main import app

    app.dependency_overrides[get_rag] = lambda: rag
    ollama.guion = [llamada("consultar_documentos", pregunta="¿Garantía de laptops?"), texto("12 meses.")]
    id_ = client.post("/api/conversaciones", json={}).json()["data"]["id"]
    r = client.post(f"/api/conversaciones/{id_}/mensajes", json={"pregunta": "¿Qué garantía tienen las laptops?"})
    from conftest import leer_eventos

    paso = dict(leer_eventos(r))["paso_fin"]
    assert paso["ok"] and paso["resumen"] == "1 documento"
    assert rag.preguntas == ["¿Garantía de laptops?"]
    assert "consultar_documentos" in {h["function"]["name"] for h in ollama.llamadas_recibidas[0]["herramientas"]}
