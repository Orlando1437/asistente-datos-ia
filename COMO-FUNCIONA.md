# Cómo funciona `asistente-datos-ia`

Explicación del proyecto de punta a punta, para entenderlo y poder explicarlo.

## 1. La idea: un agente, no un "texto a SQL"

Un "texto a SQL" simple le pide al modelo una consulta y la ejecuta. Si falla, falla. Un **agente** trabaja en un ciclo:
el modelo **decide** qué herramienta usar, el programa la **ejecuta** y le devuelve el resultado, y el modelo vuelve a
decidir: otra consulta, corregir la anterior, dibujar un gráfico o responder. Eso le permite corregirse, combinar
varias fuentes (base de datos + documentos) y saber cuándo no hay datos.

## 2. Tool calling con Ollama (`clients/ollama.py`, `services/herramientas.py`)

A `/api/chat` se le envían los mensajes y la lista de herramientas, cada una con su JSON Schema:

```json
{"type": "function", "function": {"name": "ejecutar_consulta",
  "description": "Ejecuta un SELECT ...", "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}}
```

Si el modelo quiere usar una, responde con `message.tool_calls: [{function: {name, arguments}}]` en lugar de texto.
Se usa `think: false` (qwen3 razona en voz alta si no) y temperatura 0.1. El cliente valida que `arguments` sea un objeto:
si no, es `respuesta-llm-invalida`.

## 3. El ciclo del agente (`services/agente.py → responder`)

```text
mensajes = [sistema (esquema + glosario + reglas), historial (4 turnos, solo texto), pregunta]
repetir:
    respuesta = ollama.chat(mensajes, herramientas)        ← sin herramientas si ya usó AGENTE_MAX_PASOS
    si no pidió herramientas:
        si la respuesta trae cifras que no salen de ningún lado (y aún no se le avisó) → avisarle y repetir
        si no → emitir tabla, gráfico y respuesta; fin
    por cada herramienta pedida:
        emitir "paso" → ejecutar → emitir "paso_fin" (ok, resumen, error, ms)
        agregar el resultado como mensaje role "tool"
```

Es un **generador**: cada `yield` se convierte en un evento SSE para la pantalla. Tiene dos límites: pasos
(`AGENTE_MAX_PASOS=6`; al llegar se le quitan las herramientas y se le pide responder con lo que tiene) y tiempo
(`AGENTE_MAX_SEGUNDOS=180` → `tiempo-agotado`).

**Control de cifras inventadas** (`services/verificacion.py`). El prompt pide que toda cifra salga de una consulta,
pero el modelo a veces responde "el monitor más vendido tuvo 125 unidades" sin consultar nada. Antes de entregar la
respuesta, el código compara sus números (de 2 cifras o más) con los de la pregunta, el historial y los resultados de
las herramientas; acepta redondeos y los dos formatos (`3,531,633.55` y `1.249,00`). Si alguno no sale de ningún lado,
se le devuelve al modelo una vez: "estas cifras no salen de tus herramientas, consúltalas o quítalas". Si insiste,
la respuesta se entrega con un aviso visible (⚠️) en vez de presentar el número como cierto. En las evals no dio
ninguna falsa alarma (0 de 68 respuestas).

## 4. Dos vistas de cada resultado

Una consulta puede devolver 200 filas. Al **modelo** le llegan 40 (con un aviso de que hay más) para no llenar su
contexto; a la **pantalla** le llega la tabla completa. Los decimales se redondean a 2 antes de dárselos al modelo.

## 5. MCP: el agente no toca la base (`clients/mcp_sql.py`)

[MCP](https://modelcontextprotocol.io) (*Model Context Protocol*) es un estándar para exponer herramientas a modelos.
El servidor es mi otro proyecto, [mcp-sql-explorer](https://github.com/Orlando1437/mcp-sql-explorer), en modo
**streamable HTTP** dentro de su propio contenedor. Él valida que sea un solo `SELECT`, abre la base en solo lectura y
aplica un tope de filas. Así la seguridad no depende de que el modelo "se porte bien": aunque escriba `DELETE`, el
servidor lo rechaza y el error vuelve al modelo como resultado de la herramienta.

El SDK de MCP es asíncrono y FastAPI corre los endpoints `def` en hilos, así que cada llamada usa
`asyncio.run(asyncio.wait_for(...))`. Un error de SQL se devuelve como `ok=False` (el modelo lo lee y corrige); solo un
fallo de conexión es `mcp-no-disponible`.

## 6. El prompt (`services/prompts.py`, `services/esquema_service.py`)

- **Esquema compacto**, armado al vuelo con las herramientas del MCP y guardado 5 minutos:
  `ventas(id INTEGER PK, cliente_id INTEGER → clientes.id, ...)`.
- **Valores posibles** de las columnas de texto con pocos valores: `valores → nombre: 'Accesorios', 'Laptops', ...`.
  Sin esto el modelo escribía `'laptops'` y la consulta devolvía 0 sin error.
- **Glosario del negocio**: ventas = pagadas; unidades = `SUM(cantidad)`; ticket = promedio por venta; fórmulas de
  importe, margen y descuento escritas como SQL literal.
- **Reglas**: todo número sale de una consulta; todo cálculo se hace en SQL; revisar el `WHERE`; no repetir una consulta
  fallida; gráfico cuando hay 3 o más categorías o una serie de tiempo.

Cada línea del glosario existe por un fallo medido (ver sección 10).

## 7. Herramientas que ayudan al modelo (`services/herramientas.py`)

- **Pista de columna**: ante `no such column: v.sede`, agrega "la columna 'sede' está en la tabla vendedores: haz JOIN".
- **Llamada repetida**: si pide exactamente la misma llamada que ya falló, se le avisa que no la repita.
- **Pivoteo del gráfico**: el modelo casi siempre trae `año, canal, importe` (formato largo). `mostrar_grafico`
  lo convierte a `año, tienda, web` (una serie por canal, hasta 5).
- **Validación del gráfico**: tipo `barras` o `lineas`, columnas que existen en la última consulta, series numéricas, 60 puntos como máximo.

## 8. Streaming con SSE (`services/conversacion_service.py → preguntar`, `routers/conversaciones.py`)

`POST /api/conversaciones/{id}/mensajes` devuelve un `StreamingResponse` con `text/event-stream`:

```text
event: inicio     data: {"mensaje_usuario": {...}}
event: paso       data: {"orden": 1, "herramienta": "ejecutar_consulta", "argumentos": {"sql": "..."}}
event: paso_fin   data: {..., "ok": true, "resumen": "11 filas", "milisegundos": 39}
event: tabla / grafico / respuesta
event: fin        data: {"mensaje": {...}}          (o event: error {codigo, titulo, detalle})
```

Detalle importante: el generador sigue corriendo **después** de que el endpoint retornó, cuando la sesión de base
de datos de la petición ya se cerró. Por eso recibe una **fábrica de sesiones** (`get_abrir_sesion`) y abre la suya.
Mientras el modelo piensa la sesión **no retiene ninguna conexión** (se hace `commit` antes); si la retuviera, con unas
15 preguntas simultáneas el pool se agotaba. Si el cliente se desconecta, el router cierra el generador y la respuesta
queda guardada como `ERROR`.

Se usa `POST` (no `EventSource`, que solo hace GET), así que el frontend lee el stream con `fetch` y su propio parser.
Las cabeceras `Cache-Control: no-cache` y `X-Accel-Buffering: no` evitan que nginx acumule los eventos.

## 9. Persistencia (`models/`, Alembic)

`conversaciones` → `mensajes` (rol, contenido, estado COMPLETO/ERROR, modelo, segundos, tabla y gráfico en JSONB) →
`pasos` (orden, herramienta, argumentos JSONB, ok, resumen, error, ms). Nada se borra: las conversaciones se anulan.
Al historial del modelo solo entran los turnos COMPLETO (un turno con error confundiría al modelo).

## 10. Evaluación (`evals/`)

41 preguntas en tres conjuntos; el valor correcto de cada una sale de un SQL de referencia que escribí yo.
Se midió cada cambio con 3 corridas: de 74 % a 100 % en las preguntas de ajuste y 100 % en una reserva nueva.
Hallazgos principales:

1. El primer fallo eran **datos ambiguos** (clientes con el mismo nombre), no el modelo.
2. **Valores de columnas en el esquema** resolvió los filtros que devolvían 0 sin error.
3. Los modelos chicos **calculan mal de cabeza**: todo cálculo, en SQL.
4. **Una regla nueva puede romper otra**: la del descuento contaminó el margen hasta escribir las fórmulas como SQL.
5. A veces es mejor **cambiar la herramienta** (pivoteo, pista de columna) que el prompt.
6. La **reserva** delató el sobreajuste (100 % en ajuste, 83–92 % en reserva), y al usarla para corregir hizo falta otra.

Detalle, tabla de versiones y fallos conocidos: [evals/README.md](evals/README.md).

## 11. Pruebas (`service/src/tests/`)

- `OllamaSimulado` sigue un **guion**: en cada turno devuelve las llamadas a herramientas o el texto que se le indicó,
  y guarda lo que recibió (para comprobar el prompt, el esquema y el historial).
- `McpSimulado` ejecuta SQL **real** sobre una `tienda.db` generada, en solo lectura, con las mismas formas de respuesta del MCP.
- Casos: flujo completo, corrección de un SQL con error, `DELETE` rechazado, límite de pasos, herramienta inexistente,
  historial, Ollama o MCP caídos, turnos con error fuera del historial, pivoteo y pista de columna.
- Base de pruebas propia (`asistente_test`) con savepoint por prueba.

## 12. Ideas para mejorarlo

- **H10** (porcentaje de ventas con descuento) y **H09**: ejemplos de conteo condicional y de JOIN a `vendedores` en el
  prompt, o una herramienta que valide el SQL antes de ejecutarlo (filtros que reducen el denominador).
- Probar modelos más grandes (qwen3:14b) o especializados en SQL, con las mismas evals.
- Agregar una herramienta de "consulta guardada" para las métricas más pedidas (ventas del mes, top productos).
