import pytest

from app.services.herramientas import Herramientas, describir


@pytest.fixture
def h(mcp):
    return Herramientas(mcp)


def test_consulta_al_modelo_le_llegan_pocas_filas_y_a_la_tabla_todas(h, monkeypatch):
    monkeypatch.setattr("app.services.herramientas.AGENTE_FILAS_AL_MODELO", 5)
    r = h.ejecutar("ejecutar_consulta", {"sql": "SELECT id FROM ventas ORDER BY id LIMIT 30;"})
    assert r.ok and r.resumen == "30 filas" and len(r.tabla["filas"]) == 30
    assert "Se muestran 5 de 30 filas" in r.para_modelo


def test_consulta_redondea_decimales(h):
    r = h.ejecutar("ejecutar_consulta", {"sql": "SELECT 1.0/3 AS tercio"})
    assert r.tabla["filas"] == [[0.33]]


def test_consulta_sin_sql(h):
    r = h.ejecutar("ejecutar_consulta", {})
    assert not r.ok and "sql" in r.error


def test_grafico_necesita_una_consulta_antes(h):
    r = h.ejecutar("mostrar_grafico", {"tipo": "barras", "titulo": "x", "eje_x": "a", "series": ["b"]})
    assert not r.ok and "Primero ejecuta una consulta" in r.error


@pytest.mark.parametrize("args,mensaje", [
    ({"tipo": "torta", "eje_x": "canal", "series": ["n"]}, "'tipo'"),
    ({"tipo": "barras", "eje_x": "mes", "series": ["n"]}, "Columnas: canal, n"),
    ({"tipo": "barras", "eje_x": "canal", "series": ["total"]}, "no está en la última consulta"),
    ({"tipo": "barras", "eje_x": "n", "series": ["canal"]}, "no es numérica"),
    ({"tipo": "barras", "eje_x": "canal", "series": []}, "al menos una"),
])
def test_grafico_valida_columnas(h, args, mensaje):
    h.ejecutar("ejecutar_consulta", {"sql": "SELECT canal, COUNT(*) AS n FROM ventas GROUP BY canal"})
    r = h.ejecutar("mostrar_grafico", {"titulo": "t", **args})
    assert not r.ok and mensaje in r.error


def test_grafico_acepta_serie_como_texto(h):
    h.ejecutar("ejecutar_consulta", {"sql": "SELECT canal, COUNT(*) AS n FROM ventas GROUP BY canal"})
    r = h.ejecutar("mostrar_grafico", {"tipo": "barras", "titulo": "Por canal", "eje_x": "canal", "series": "n"})
    assert r.ok and r.grafico["series"] == ["n"] and len(r.grafico["datos"]) == 2


def test_listar_y_describir(h):
    r = h.ejecutar("listar_tablas", {})
    assert r.ok and "ventas" in r.para_modelo and r.resumen == "6 tablas"
    r = h.ejecutar("describir_tabla", {"tabla": "no_existe"})
    assert not r.ok


def test_sin_rag_no_se_ofrece_ni_se_ejecuta_consultar_documentos(h):
    assert "consultar_documentos" not in [d["function"]["name"] for d in h.definiciones()]
    assert not h.ejecutar("consultar_documentos", {"pregunta": "garantía"}).ok


def test_describir_formato_compacto():
    detalle = {"nombre": "ventas", "columnas": [
        {"nombre": "id", "tipo": "INTEGER", "clave_primaria": True},
        {"nombre": "cliente_id", "tipo": "INTEGER"}],
        "claves_foraneas": [{"columnas": ["cliente_id"], "tabla_referida": "clientes", "columnas_referidas": ["id"]}]}
    assert describir(detalle) == "ventas(id INTEGER PK, cliente_id INTEGER → clientes.id)"


def test_repetir_una_llamada_fallida_lo_avisa(h):
    primera = h.ejecutar("ejecutar_consulta", {"sql": "SELECT nombre FROM ventas"})
    assert not primera.ok and "NO la repitas" not in primera.para_modelo
    segunda = h.ejecutar("ejecutar_consulta", {"sql": "SELECT nombre FROM ventas"})
    assert "NO la repitas" in segunda.para_modelo


def test_columna_inexistente_dice_donde_esta(mcp):
    h = Herramientas(mcp, esquema="ventas(id INTEGER PK, vendedor_id INTEGER → vendedores.id)\nvendedores(id INTEGER PK, sede TEXT)")
    r = h.ejecutar("ejecutar_consulta", {"sql": "SELECT v.sede FROM ventas v"})
    assert not r.ok and "está en la tabla vendedores" in r.para_modelo


def test_grafico_pivotea_formato_largo(h):
    h.ultima_tabla = {"columnas": ["anio", "canal", "importe"], "truncado": False,
                      "filas": [["2025", "tienda", 10.0], ["2025", "web", 4.0], ["2026", "tienda", 12.0], ["2026", "web", 6.0]]}
    r = h.ejecutar("mostrar_grafico", {"tipo": "barras", "eje_x": "anio", "series": ["canal"]})
    assert r.ok
    assert r.grafico["series"] == ["tienda", "web"]
    assert r.grafico["datos"] == [{"anio": "2025", "tienda": 10.0, "web": 4.0}, {"anio": "2026", "tienda": 12.0, "web": 6.0}]


def test_texto_con_otra_mayuscula_da_la_pista_del_valor_exacto(mcp):
    # Por voz llega "Mouse inalámbrico"; en la base está "Mouse Inalámbrico": antes respondía "no se vendió".
    h = Herramientas(mcp, esquema="productos(id INTEGER PK, nombre TEXT, categoria_id INTEGER)")
    nombre = mcp.llamar("ejecutar_consulta", {"sql": "SELECT nombre FROM productos LIMIT 1", "limite": 1}).datos["filas"][0][0]
    mal_escrito = nombre.lower()
    assert mal_escrito != nombre
    r = h.ejecutar("ejecutar_consulta", {"sql": f"SELECT SUM(id) FROM productos WHERE nombre = '{mal_escrito}'"})
    assert r.ok and f"se escribe '{nombre}'" in r.para_modelo


def test_sin_pista_si_el_valor_existe_o_no_se_parece(mcp):
    h = Herramientas(mcp, esquema="productos(id INTEGER PK, nombre TEXT, categoria_id INTEGER)")
    r = h.ejecutar("ejecutar_consulta", {"sql": "SELECT SUM(id) FROM productos WHERE nombre = 'No existe nada así'"})
    assert r.ok and "se escribe" not in r.para_modelo
