# asistente-datos-ia

Agente de análisis de datos: LLM local (Ollama, tool calling) que consulta una base por MCP y responde con tabla y gráfico.
Proyecto de portafolio personal: datos ficticios (`scripts/crear_datos.py`), nada de Deltron.

## Servicios (docker compose; puertos elegidos con la skill puertos-docker)
- `asistente-db` postgres:16 :5434 (conversaciones) · `asistente-mcp` :8099 (build de `../mcp-sql-explorer`, modo HTTP, `datos/` montado ro)
  · `asistente-api` :8035 · `asistente-front` :5175 (nginx).
- Los puertos del compose van atados a `127.0.0.1` (las APIs no tienen autenticación): no quitarlo. Los otros
  proyectos llegan por `host.docker.internal` y siguen funcionando.
- Ollama y RAG son externos: los de `rag-api-ollama` (`rag-ollama` :11435 con GPU, `rag-api` :8020). `RAG_URL` vacío lo desactiva.
- `.env` raíz = DB_* (gitignored). `service/src/.env` para correr la API fuera de Docker (localhost:5434/11435/8099/8020).
- Cambiar `scripts/crear_datos.py` → regenerar `datos/tienda.db` y `docker restart asistente-mcp`.

## Backend (`service/src/app`, misma convención que rag-api-ollama)
- core, clients (`ollama`, `mcp_sql` con asyncio.run por llamada, `rag`), dependencies, exceptions, models, schemas, routers, services, utils. Sin `__init__.py`.
- `services/agente.responder`: generador (paso, paso_fin, tabla, grafico, respuesta). Lee AGENTE_MAX_* en cada llamada (no como default del def).
- `services/conversacion_service.preguntar`: generador SSE; abre su propia sesión (`get_abrir_sesion`) porque corre después del endpoint.
- `services/herramientas.py`: pivoteo del gráfico (formato largo → una serie por categoría, máx 5 = colores del front),
  pista "la columna X está en la tabla Y", aviso al repetir una llamada fallida y, si un `= 'texto'` no trae filas,
  pista del valor exacto ('Mouse inalámbrico' → 'Mouse Inalámbrico'; pasaba con preguntas que llegan por voz).
- `services/esquema_service.py`: esquema compacto + valores de columnas de texto con ≤12 valores, cache 300 s.
- `services/prompts.py`: cada regla del glosario salió de un fallo medido. **Cambiar el prompt → correr las evals** (una regla rompió otra una vez).
- Modelos SQLAlchemy: relaciones con imports bajo `TYPE_CHECKING` (pyflakes no respeta `# noqa`).
- Nuevo código de error → sección en `docs/errores.md`.

## Pruebas (desde service/src, venv en service/.venv, Python 3.14)
- `..\.venv\Scripts\python -m pytest` (base `asistente_test`; OllamaSimulado con guion, McpSimulado con SQLite real) · pyflakes app migraciones tests · `alembic check`.
- Front: `cd front && npm test && npm run lint && npm run build`.
- Seguridad: `pip-audit -r requirements.txt`, `bandit -r app -ll`, `npm audit`. Ataques al agente en `tests/test_ataques.py`.
- El streaming no debe retener conexiones de base mientras espera al modelo (commit antes), y todo lo que viene del modelo,
  la base o el usuario pasa por `utils/limpieza.limpiar` (PostgreSQL rechaza `\x00` e Infinity).
- `front/cabeceras-seguridad.conf` (CSP): sin scripts en línea; el origen de la API sale de `VITE_API_URL` al construir.

## Evals (`evals/`, contra la API real :8035)
- `service/.venv/Scripts/python evals/evaluar.py --casos evals/<archivo>.json --etiqueta "..." --repeticiones 3`.
- `casos.json` (ajuste), `casos_reserva.json` (ya usada para corregir), `casos_reserva_2.json` (reserva limpia: no ajustar con ella;
  si se usa, escribir otra). Valor esperado = `sql_referencia` sobre tienda.db. Las conversaciones de las evals se anulan solas.
- Mejor medido: v11 y v12 (pista de valor exacto), qwen3:8b → 100 % en los tres conjuntos (3 corridas).
- `services/verificacion.py`: números de la respuesta sin respaldo en pregunta/historial/herramientas → se le avisa al modelo
  una vez; si insiste, la respuesta lleva "⚠️ Ojo". Ver COMO-FUNCIONA §3.
- El prompt prohíbe afirmar acciones no hechas (borrar, adjuntar, enviar correos): probarlo con preguntas mixtas tras tocarlo.

## Front (`front/`): React + Vite + TS + Tailwind v4 + shadcn/ui, oxlint, vitest
- Skills de diseño instaladas en `front/.claude/` (impeccable, emil) + `front/skills-lock.json`: en `.gitignore` (decidido con el usuario).
