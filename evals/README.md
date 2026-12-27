# Evaluación del agente

¿Cómo sé que el agente responde bien? Midiéndolo. `evaluar.py` le hace preguntas a la API en ejecución
(API → Ollama → MCP → SQLite, de punta a punta) y compara cada respuesta con el valor correcto.

## Método

- **El valor esperado no se escribe a mano.** Cada caso trae un `sql_referencia` que se ejecuta sobre `datos/tienda.db`;
  si los datos cambian, lo esperado cambia solo. Lo escribí yo, no el modelo.
- **Comprobación sin juez:** la respuesta debe contener el número (acepta `1,307`, `1.307`, `2.38 millones`, con
  tolerancia) o el texto esperado (sin tildes; un mes `2026-07` vale escrito como "julio"). Casos `sin_datos`: el agente debe decir
  que la base no tiene esa información.
- **Gráficos:** en los casos que lo piden, que el agente haya llamado a `mostrar_grafico` con éxito.
- Además: pasos promedio, preguntas con algún SQL fallido y cuántas de ellas terminaron bien (recuperación), latencia p50/p95.
- Cada pregunta va en una conversación nueva (que luego se anula para no llenar el historial). 3 corridas por medición.

## Tres conjuntos de preguntas

| Archivo | Casos | Para qué |
|---|---|---|
| `casos.json` | 19 | Ajuste: con estos fallos se corrigió el prompt y las herramientas. |
| `casos_reserva.json` | 12 | Reserva 1: escrita después del ajuste para medir si generaliza. **Se usó después para corregir** (H05, H08, H09), así que ya no es independiente. |
| `casos_reserva_2.json` | 10 | Reserva 2: escrita cuando la reserva 1 quedó contaminada, sin haberla corrido antes. |

## Resultados (qwen3:8b en GPU, 3 corridas cada uno)

| Versión | Qué cambió | Ajuste | Reserva 1 | Reserva 2 |
|---|---|---|---|---|
| v1 | Prompt inicial | 74–79% | – | – |
| v1 + datos | Nombres de clientes únicos en los datos (había clientes repetidos) | 84% | – | – |
| v2 | Valores posibles de cada columna de texto en el esquema; glosario (unidades = SUM, ticket por venta) | 84% | – | – |
| v3 | "Haz todos los cálculos en SQL" + ejemplo de comparación de periodos; revisar filtros del WHERE | 89% | – | – |
| v4 | Aviso al repetir una llamada fallida idéntica | 89% | – | – |
| v5 | "Ventas" = pagadas salvo que pidan otro estado; "clientes" = todos | **100%** ×3 | 83–92% | – |
| v6 | `descuento` es una tasa, no soles | 100% ×3 | 83% (arregló H05, **rompió H08**) | – |
| v7 | Fórmulas como SQL literal; pista "la columna X está en la tabla Y" | 95–100% | 83–92% | 90% ×3 |
| v8 | La herramienta de gráfico pivotea el formato largo (`año, canal, importe`) | 100% ×3 | 83–92% | 100% ×3 |
| v9 | Regla "solo puedes consultar; nunca digas que hiciste algo que no está en tus herramientas" (el modelo decía haber borrado, adjuntado o enviado correos) | 95% ×3 (rompió C13: no filtraba los meses) | – | 100% |
| v10 | Pista: si se comparan solo algunos meses, filtrar el mismo rango en ambos años | 100% ×2 | 92–100% | 100% ×2 |
| **v11** | Control en código de cifras inventadas (`verificacion.py`) + preguntas mixtas (política + cifras) usan las dos herramientas | **100%** ×3 | **100%** ×3 | **100%** ×3 |

Total de la última medición (v11): 123 de 123 respuestas correctas en 3 corridas. Mediana de 2.2 s por pregunta, p95 de unos 5 s.
Con 41 preguntas, una falla son 2.4 puntos: esto no prueba un 100 % en general, solo que no quedan fallos conocidos en estos casos.
Antes (v8): 119 de 123 (96.7 %), mediana 3.3 s.

`resultados/` guarda cada corrida en JSON (respuesta, SQL ejecutado, fallos) y `resultados/reporte.html` las compara.
Las 3 primeras corridas usan la versión vieja de los datos (antes de hacer únicos los nombres de clientes).

## Lo que aprendí

1. **El primer fallo era de los datos, no del modelo.** Había clientes con el mismo nombre: "el cliente que más compró"
   tenía dos respuestas válidas según se agrupara por nombre o por id. Arreglar los datos subió 5 puntos.
2. **El caso que motivó todo** ("¿cuántas laptops se vendieron?") fallaba porque el modelo escribía `'laptops'` y el valor es
   `'Laptops'`: la consulta devolvía 0 **sin error**. Poner en el esquema los valores posibles de cada columna de texto
   con pocos valores lo resolvió, y es una mejora general, no un parche para esa pregunta.
3. **Los modelos chicos calculan mal de cabeza.** El crecimiento 2025→2026 salía mal porque traía filas por mes y sumaba
   él. Exigir que todo cálculo se haga en SQL, con un ejemplo, lo arregló.
4. **Una regla nueva puede romper otra.** Explicar el descuento (`precio - precio_unitario`) hizo que el modelo usara esa
   fórmula también para el margen. Escribir las fórmulas como SQL literal, una al lado de la otra, evitó la mezcla.
5. **A veces conviene cambiar la herramienta, no el prompt.** El modelo siempre trae los datos "en largo" (`año, canal, importe`);
   en vez de pedirle otra forma, la herramienta de gráfico ahora pivotea sola. También: cuando SQLite dice
   `no such column: v.sede`, la herramienta agrega en qué tabla está `sede`.
6. **Hace falta una reserva y hay que cuidarla.** Con el conjunto de ajuste en 100%, la reserva 1 dio 83–92%: el prompt se
   había ajustado a esas preguntas. Al usar la reserva para corregir, deja de medir generalización; por eso existe la reserva 2.
7. **99.9% no se puede medir aquí.** Con 41 preguntas, una sola falla son 2.4 puntos. Lo honesto es decir: con la v11, 100% en los
   tres conjuntos (3 corridas), sabiendo que la reserva 1 ya se usó para corregir y por eso mide menos que la reserva 2.

## Fallos conocidos (reserva 1, versión v8; en la v10 H09 falló 1 de 2 veces; en la v11, ninguno en 3 corridas)

- **H09** (gráfico de ventas por sede): busca `sede` en `ventas`, recibe la pista, pero agrupa por `vendedor_id` en lugar de unir `vendedores`.
- **H10** (porcentaje de ventas con descuento): pone `descuento > 0` en el `WHERE`, con lo que el denominador también
  queda filtrado y responde 100%. Necesitaría un `CASE WHEN` dentro del conteo.
- **H04** (día de la semana): falla a veces (1 de 3).

## Uso

```bash
# desde la raíz del repo, con la API arriba (docker compose up -d)
service/.venv/Scripts/python evals/evaluar.py --etiqueta "mi cambio" --repeticiones 3
service/.venv/Scripts/python evals/evaluar.py --casos evals/casos_reserva_2.json
python -m pytest evals/tests          # pruebas de las métricas (también en CI)
```
