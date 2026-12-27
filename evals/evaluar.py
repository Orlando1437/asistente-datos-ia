"""Evalúa al agente contra la API en ejecución (de punta a punta: API → Ollama → MCP → SQLite).

Uso (desde la raíz del repo, con el venv del servicio):
    service/.venv/Scripts/python evals/evaluar.py [--etiqueta "prompt v2"] [--repeticiones 3]

Cada pregunta va en una conversación nueva. Los valores esperados se calculan con el SQL de
referencia sobre datos/tienda.db. Guarda evals/resultados/*.json y regenera reporte.html.
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import metricas  # noqa: E402
import reporte  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
RESULTADOS = Path(__file__).parent / "resultados"


def esperados(casos: list[dict], ruta_db: Path) -> dict[str, dict]:
    con = sqlite3.connect(f"file:{ruta_db.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {c["id"]: dict(con.execute(c["sql_referencia"]).fetchone())
                for c in casos if c.get("sql_referencia")}
    finally:
        con.close()


def preguntar(api: httpx.Client, pregunta: str) -> dict:
    id_ = api.post("/api/conversaciones", json={}).raise_for_status().json()["data"]["id"]
    resultado = {"respuesta": None, "pasos": [], "grafico": False, "error": None, "segundos": None, "modelo": None}
    with api.stream("POST", f"/api/conversaciones/{id_}/mensajes", json={"pregunta": pregunta}) as r:
        r.raise_for_status()
        evento = None
        for linea in r.iter_lines():
            if linea.startswith("event: "):
                evento = linea[7:]
            elif linea.startswith("data: "):
                datos = json.loads(linea[6:])
                if evento == "paso_fin":
                    resultado["pasos"].append(datos)
                elif evento == "grafico":
                    resultado["grafico"] = True
                elif evento == "respuesta":
                    resultado["respuesta"] = datos["texto"]
                elif evento == "fin":
                    resultado["segundos"] = datos["mensaje"]["segundos"]
                    resultado["modelo"] = datos["mensaje"]["modelo"]
                elif evento == "error":
                    resultado["error"] = f"{datos['codigo']}: {datos['detalle']}"
    # Se anula para no llenar el historial de la pantalla (queda en la base para revisarla).
    api.patch(f"/api/conversaciones/{id_}/estado", json={"estado": "ANULADA"})
    return resultado


def correr(args) -> dict:
    casos = json.loads(Path(args.casos).read_text(encoding="utf-8"))["casos"]
    valores = esperados(casos, Path(args.db))
    api = httpx.Client(base_url=args.api, timeout=300)
    filas, modelo = [], None
    for i, caso in enumerate(casos, 1):
        resultado = preguntar(api, caso["pregunta"])
        modelo = modelo or resultado["modelo"]
        fila = {"id": caso["id"], "pregunta": caso["pregunta"], "respuesta": resultado["respuesta"],
                "segundos": resultado["segundos"], "esperado": valores.get(caso["id"]),
                "sql": [p["argumentos"].get("sql") for p in resultado["pasos"] if p["herramienta"] == "ejecutar_consulta"]}
        fila.update(metricas.calificar(caso, resultado, valores.get(caso["id"])))
        marca = "OK " if fila["correcto"] else "MAL"
        print(f"  [{i:2}/{len(casos)}] {caso['id']} {marca} {fila['pasos']} pasos {resultado['segundos'] or 0:5.1f}s  "
              f"{caso['pregunta']}" + (f"  → {'; '.join(fila['fallos'])}" if fila["fallos"] else ""))
        filas.append(fila)
    return {"fecha": datetime.now().isoformat(timespec="seconds"), "modelo": modelo or "desconocido",
            "etiqueta": args.etiqueta or "", "resumen": metricas.resumir(filas), "filas": filas}


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluación del agente contra la API en ejecución")
    p.add_argument("--api", default="http://localhost:8035")
    p.add_argument("--db", default=str(RAIZ / "datos" / "tienda.db"))
    p.add_argument("--casos", default=str(Path(__file__).parent / "casos.json"))
    p.add_argument("--etiqueta")
    p.add_argument("--repeticiones", type=int, default=1)
    args = p.parse_args()

    RESULTADOS.mkdir(exist_ok=True)
    for n in range(args.repeticiones):
        corrida = correr(args)
        r = corrida["resumen"]
        print(f"\n{corrida['modelo']} {corrida['etiqueta']} #{n + 1}: exactitud {r['exactitud']:.1%} · gráficos "
              f"{r['graficos']} · {r['pasos_promedio']} pasos · SQL con error en {r['con_error_sql']} "
              f"(recuperadas {r['recuperacion_de_errores']}) · p50 {r['segundos_p50']} s · p95 {r['segundos_p95']} s\n")
        nombre = f"{datetime.now():%Y%m%d-%H%M%S}_{corrida['modelo'].replace(':', '-')}.json"
        (RESULTADOS / nombre).write_text(json.dumps(corrida, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print("Reporte:", reporte.generar(RESULTADOS).relative_to(RAIZ))


if __name__ == "__main__":
    main()
