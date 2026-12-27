import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import metricas as m  # noqa: E402


@pytest.mark.parametrize("texto,esperado", [
    ("Se vendieron **1.307** laptops", 1307),
    ("Se vendieron 1,307 laptops", 1307),
    ("un total de S/ 2,376,271.05", 2376271.05),
    ("un total de S/ 2.376.271,05", 2376271.05),
    ("alrededor de S/ 2.38 millones", 2376271.05),
    ("el 39,5 % fue web", 39.47),
])
def test_contiene_numero_en_varios_formatos(texto, esperado):
    tolerancia_abs = 0.1 if esperado < 100 else None
    assert m.contiene_numero(texto, esperado, tolerancia_abs=tolerancia_abs)


def test_no_acepta_otro_numero():
    assert not m.contiene_numero("Se vendieron 1,469 laptops", 1307, tolerancia=0)


def test_contiene_texto_sin_tildes_y_meses():
    assert m.contiene_texto("La sede es AREQUIPA", "Arequipa")
    assert m.contiene_texto("El mejor mes fue julio de 2026", "2026-07")
    assert not m.contiene_texto("El mejor mes fue enero", "2026-07")


def test_sin_datos():
    assert m.dice_que_no_hay_datos("No hay ventas registradas en 2024: los datos empiezan en 2025.")
    assert not m.dice_que_no_hay_datos("En 2024 se vendió S/ 100.")


def test_calificar():
    caso = {"comprobar": [{"columna": "nombre"}, {"columna": "importe"}]}
    esperado = {"nombre": "Laptops", "importe": 2376271.05}
    ok = m.calificar(caso, {"respuesta": "**Laptops** con S/ 2,376,271.05", "pasos": []}, esperado)
    assert ok["correcto"] and ok["fallos"] == []
    mal = m.calificar(caso, {"respuesta": "**Laptops** con S/ 1,000", "pasos": []}, esperado)
    assert not mal["correcto"] and mal["fallos"] == ["falta importe=2376271.05"]


def test_calificar_grafico_y_error():
    caso = {"comprobar": [], "grafico": True}
    assert not m.calificar(caso, {"respuesta": "x", "pasos": [], "grafico": False}, {})["correcto"]
    assert m.calificar(caso, {"respuesta": "x", "pasos": [], "grafico": True}, {})["correcto"]
    r = m.calificar(caso, {"error": "ollama-no-disponible: apagado", "pasos": []}, {})
    assert not r["correcto"] and r["fallos"][0].startswith("error:")


def test_resumir_cuenta_recuperacion():
    filas = [{"correcto": True, "pasos": 2, "errores_sql": 1, "segundos": 4, "fallos": []},
             {"correcto": False, "pasos": 3, "errores_sql": 1, "segundos": 6, "fallos": ["x"]},
             {"correcto": True, "pasos": 1, "errores_sql": 0, "segundos": 2, "fallos": [], "grafico_ok": True}]
    r = m.resumir(filas)
    assert r["exactitud"] == 0.667 and r["con_error_sql"] == 2 and r["recuperacion_de_errores"] == 0.5
    assert r["graficos"] == 1.0 and r["pasos_promedio"] == 2.0
