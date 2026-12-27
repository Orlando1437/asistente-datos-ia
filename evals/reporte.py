"""Genera evals/resultados/reporte.html con todas las corridas (HTML sin dependencias)."""
import json
from html import escape
from pathlib import Path

ESTILO = """
:root { color-scheme: light dark; --borde: #d0d7de; --ok: #1a7f37; --mal: #cf222e; --suave: #656d76; }
@media (prefers-color-scheme: dark) { :root { --borde: #3d444d; --ok: #3fb950; --mal: #f85149; --suave: #9198a1; } }
body { font-family: system-ui, sans-serif; max-width: 1150px; margin: 2rem auto; padding: 0 1rem; line-height: 1.5; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0 2rem; font-size: .9rem; }
th, td { border: 1px solid var(--borde); padding: .4rem .6rem; text-align: left; vertical-align: top; }
td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ok { color: var(--ok); font-weight: 600; } .mal { color: var(--mal); font-weight: 600; }
.suave { color: var(--suave); font-size: .85rem; } code { font-size: .8rem; white-space: pre-wrap; }
details { margin: .5rem 0 1.5rem; } summary { cursor: pointer; font-weight: 600; }
"""
COLUMNAS = [("casos", "Casos", False), ("exactitud", "Exactitud", True), ("graficos", "Gráficos pedidos", True),
            ("pasos_promedio", "Pasos promedio", False), ("con_error_sql", "Preguntas con SQL fallido", False),
            ("recuperacion_de_errores", "Se recuperó del error", True),
            ("segundos_p50", "p50 (s)", False), ("segundos_p95", "p95 (s)", False)]


def _celda(clave, valor):
    if valor is None:
        return "–"
    return f"{valor * 100:.1f}%" if clave in ("exactitud", "graficos", "recuperacion_de_errores") else str(valor)


def generar(carpeta: Path) -> Path:
    corridas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(carpeta.glob("*.json"))]
    partes = [f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>Evaluación del agente</title>"
              f"<style>{ESTILO}</style></head><body><h1>Evaluación del agente</h1>"
              f"<p class='suave'>{len(corridas)} corridas sobre las preguntas de <code>evals/casos.json</code>.</p>"]
    if corridas:
        cab = "".join(f"<th>{n}</th>" for _, n, _ in COLUMNAS)
        filas = "".join(
            f"<tr><td>{escape(c['modelo'])} <span class='suave'>{escape(c['etiqueta'])} "
            f"{escape(c['fecha'][:16].replace('T', ' '))}</span></td>"
            + "".join(f"<td class='num'>{_celda(k, c['resumen'].get(k))}</td>" for k, _, _ in COLUMNAS) + "</tr>"
            for c in corridas)
        partes.append(f"<h2>Comparación</h2><table><tr><th>Corrida</th>{cab}</tr>{filas}</table>")
        for c in reversed(corridas):
            detalle = "".join(
                f"<tr><td>{f['id']}</td><td>{'<span class=ok>OK</span>' if f['correcto'] else '<span class=mal>MAL</span>'}</td>"
                f"<td>{escape(f['pregunta'])}<br><span class='suave'>{escape('; '.join(f['fallos']))}</span></td>"
                f"<td>{escape(f.get('respuesta') or '')}"
                + "".join(f"<br><code>{escape(s or '')}</code>" for s in f.get("sql", []))
                + f"</td><td class='num'>{f['pasos']}</td><td class='num'>{f.get('segundos') or '–'}</td></tr>"
                for f in c["filas"])
            partes.append(f"<details><summary>{escape(c['modelo'])} {escape(c['etiqueta'])} · "
                          f"{escape(c['fecha'][:16].replace('T', ' '))} · exactitud {_celda('exactitud', c['resumen']['exactitud'])}"
                          f"</summary><table><tr><th>Caso</th><th></th><th>Pregunta</th><th>Respuesta y SQL</th>"
                          f"<th>Pasos</th><th>s</th></tr>{detalle}</table></details>")
    partes.append("</body></html>")
    destino = carpeta / "reporte.html"
    destino.write_text("".join(partes), encoding="utf-8", newline="\n")
    return destino
