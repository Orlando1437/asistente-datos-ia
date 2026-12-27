"""Control de cifras inventadas: funciones puras y ciclo del agente con el modelo guionado."""
from conftest import llamada, texto

from app.services.verificacion import sin_respaldo


def test_cifras_respaldadas_por_la_consulta_con_formato_y_redondeo():
    fuentes = ['{"columnas": ["total", "pct"], "filas": [[3531633.55, 13.220707]]}', "¿Ventas de 2025?"]
    assert sin_respaldo("En **2025** se vendió **S/ 3,531,633.55**, un **13.22 %** más.", fuentes) == []


def test_formato_latino_con_punto_de_miles():
    assert sin_respaldo("El promedio es **S/ 1.249,00**.", ['{"filas": [[1249.0]]}']) == []
    assert sin_respaldo("Fueron **S/ 3.531.633,55**.", ['{"filas": [[3531633.55]]}']) == []


def test_cifra_inventada_y_citas_de_una_cifra():
    assert sin_respaldo("El monitor más vendido tuvo **125 unidades** [1].", ["12 meses de garantía"]) == ["125"]


def test_inventar_una_cifra_obliga_a_consultar(conversar, ollama):
    ollama.guion = [
        texto("El monitor más vendido tuvo **125 unidades**."),
        llamada("ejecutar_consulta", sql="SELECT COUNT(*) AS n FROM ventas"),
        texto("Hay ventas registradas."),
    ]
    _, eventos = conversar("¿Cuál fue el monitor más vendido?")
    assert [d["herramienta"] for e, d in eventos if e == "paso"] == ["ejecutar_consulta"]
    assert dict(eventos)["respuesta"]["texto"] == "Hay ventas registradas."
    aviso = ollama.llamadas_recibidas[1]["mensajes"][-1]
    assert aviso["role"] == "user" and "125" in aviso["content"]


def test_solo_se_revisa_una_vez(conversar, ollama):
    ollama.guion = [texto("Son **125**."), texto("Siguen siendo **125**.")]
    _, eventos = conversar("¿Cuántos monitores?")
    final = dict(eventos)["respuesta"]["texto"]
    assert final.startswith("Siguen siendo **125**.") and "⚠️" in final and "125" in final.split("⚠️")[1]
    assert len(ollama.llamadas_recibidas) == 2
