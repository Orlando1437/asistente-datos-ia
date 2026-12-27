# 📊 asistente-datos-ia

[![CI](https://github.com/Orlando1437/asistente-datos-ia/actions/workflows/ci.yml/badge.svg)](https://github.com/Orlando1437/asistente-datos-ia/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-shadcn%2Fui-61DAFB?logo=react&logoColor=black)
![MCP](https://img.shields.io/badge/MCP-streamable%20HTTP-6B4FBB)
![Ollama](https://img.shields.io/badge/Ollama-qwen3%3A8b-000000?logo=ollama&logoColor=white)

**Pregúntale a tus ventas en español.** Un agente con un LLM local decide qué consultar, escribe el SQL, lo ejecuta
a través de un servidor **MCP** de solo lectura, se corrige si la consulta falla y responde con la cifra, la tabla y un
gráfico. En pantalla se ve **cada paso que dio** (qué SQL ejecutó, cuánto tardó, qué falló).

> *A data-analyst agent: a local LLM (Ollama) uses tool calling to query a database through an MCP server, self-corrects SQL errors and answers with tables and charts. FastAPI + SSE + PostgreSQL + React/shadcn. Measured with its own evals.*

![Demo: se pregunta cómo evolucionaron las ventas, el agente ejecuta el SQL y responde con la cifra, la tabla y un gráfico](docs/img/demo.gif)

*Respuesta real con qwen3:8b en una RTX 5060 Ti: 5,7 s (la traza muestra la consulta en 34 ms).*

```text
"¿Cuántas laptops se vendieron en 2025?"

 ① ejecutar_consulta  SELECT SUM(dv.cantidad) FROM detalle_ventas dv JOIN ventas ve ... WHERE c.nombre = 'Laptops' ...   21 ms
 → "En 2025 se vendieron **599 laptops**."
```

Datos 100 % ficticios: una tienda de tecnología inventada, generada con `scripts/crear_datos.py`.

---

## ✨ Qué hace

- **Agente con herramientas** (*tool calling* de Ollama): `ejecutar_consulta`, `mostrar_grafico`, `listar_tablas`,
  `describir_tabla` y, si está disponible, `consultar_documentos` (políticas de la empresa vía [rag-api-ollama](https://github.com/Orlando1437/rag-api-ollama)).
- **SQL seguro por diseño**: el agente no toca la base directamente; pasa por [mcp-sql-explorer](https://github.com/Orlando1437/mcp-sql-explorer),
  que solo acepta un `SELECT` y abre la base en solo lectura. Un `DELETE` se rechaza y el error vuelve al modelo.
- **Se corrige solo**: si el SQL falla, el error (con una pista de en qué tabla está la columna) vuelve al modelo, que lo reescribe.
- **Respuesta en vivo (SSE)**: la pantalla muestra cada paso mientras ocurre, luego la tabla, el gráfico y la respuesta.
- **Conversaciones guardadas** en PostgreSQL con sus pasos (herramienta, argumentos, ms, error): todo es auditable.
- **Medido**: [evals/](evals/README.md) con 41 preguntas cuyo valor correcto sale de SQL de referencia → 100 % en
  los tres conjuntos (qwen3:8b, 3 corridas).
- **No inventa cifras sin que se note**: el código revisa que cada número de la respuesta salga de una consulta; si no,
  el modelo tiene que consultarlo, y si insiste, la respuesta lo marca con ⚠️.

## 🏗️ Arquitectura

```text
 React + shadcn (:5175) ──SSE──▶ FastAPI (:8035) ──tool calling──▶ Ollama qwen3:8b (GPU)
                                   │   │
                                   │   └──MCP streamable HTTP──▶ mcp-sql-explorer (:8099) ──solo lectura──▶ tienda.db (SQLite)
                                   │   └──HTTP (opcional)──────▶ rag-api-ollama (:8020)   documentos y políticas
                                   └──▶ PostgreSQL (:5434)  conversaciones, mensajes y pasos
```

Explicación paso a paso en [COMO-FUNCIONA.md](COMO-FUNCIONA.md).

## 🚀 Levantarlo

Requisitos: Docker y un Ollama con `qwen3:8b`. Por defecto usa el Ollama del proyecto
[rag-api-ollama](https://github.com/Orlando1437/rag-api-ollama) (`:11435`, con GPU); para otro, cambiar `OLLAMA_URL`.
Este repo y `mcp-sql-explorer` deben estar en la misma carpeta (el compose construye `../mcp-sql-explorer`).

```bash
cp .env.example .env                         # cambiar DB_PASSWORD
python scripts/crear_datos.py                # genera datos/tienda.db (≈3000 ventas, 2025-01 a 2026-11)
docker compose up -d --build
docker exec rag-ollama ollama pull qwen3:8b  # si aún no está
```

| Servicio | URL |
|---|---|
| Pantalla | http://localhost:5175 |
| API (docs) | http://localhost:8035/docs |
| Health | http://localhost:8035/health (db, ollama, mcp, rag) |

Sin `rag-api-ollama`: `RAG_URL= docker compose up -d` (vacío) desactiva la herramienta de documentos.

## 📡 Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/health` | Estado de la base, Ollama, MCP y RAG |
| GET | `/api/conversaciones` | Conversaciones activas (paginadas) |
| POST | `/api/conversaciones` | Crea una conversación |
| GET | `/api/conversaciones/{id}` | Detalle con mensajes, pasos, tablas y gráficos |
| PATCH | `/api/conversaciones/{id}/estado` | Anula o reactiva (no hay DELETE) |
| GET | `/api/sugerencias` | Preguntas de ejemplo |
| POST | `/api/conversaciones/{id}/mensajes` | Pregunta → **stream SSE**: `inicio`, `paso`, `paso_fin`, `tabla`, `grafico`, `respuesta`, `fin` o `error` |

Contrato completo en [docs/contrato-api.md](docs/contrato-api.md); errores RFC 9457 en [docs/errores.md](docs/errores.md).

## 📊 Evaluación

| Conjunto | Casos | qwen3:8b (3 corridas) |
|---|---|---|
| Ajuste | 19 | 100 % · 100 % · 100 % |
| Reserva nueva (sin usar para corregir) | 10 | 100 % · 100 % · 100 % |
| Reserva usada para corregir | 12 | 100 % · 100 % · 100 % |

De 74 % a 100 % en 11 versiones; mediana de 2.2 s por pregunta en una RTX 5060 Ti. Qué se cambió en cada una y qué aprendí: [evals/README.md](evals/README.md).

## ⚙️ Configuración (variables de la API)

| Variable | Por defecto | Para qué |
|---|---|---|
| `OLLAMA_URL` / `OLLAMA_MODELO` | `http://host.docker.internal:11435` / `qwen3:8b` | Modelo del agente |
| `MCP_URL` | `http://mcp:8000/mcp` | Servidor MCP de datos |
| `RAG_URL` | `http://host.docker.internal:8020` | Documentos (vacío = desactivado) |
| `AGENTE_MAX_PASOS` | `6` | Herramientas por pregunta; luego debe responder |
| `AGENTE_MAX_SEGUNDOS` | `180` | Tiempo máximo por pregunta |
| `AGENTE_FILAS_AL_MODELO` | `40` | Filas que ve el modelo (la pantalla recibe hasta 200) |
| `AGENTE_TURNOS_HISTORIAL` | `4` | Preguntas anteriores que recuerda |

## 🧱 Estructura

```text
service/src/app/    FastAPI: core, clients (ollama, mcp_sql, rag), services (agente, herramientas, prompts,
                    esquema, conversaciones), routers, models, schemas, exceptions   + migraciones Alembic
front/              React + Vite + TypeScript + Tailwind v4 + shadcn/ui (traza del agente, tabla, gráfico, modo claro/oscuro)
evals/              Evaluación del agente (casos con SQL de referencia, métricas, reporte HTML)
scripts/            Generador de la base ficticia
docs/               Contrato de la API y errores
```

## ✅ Pruebas

```bash
cd service/src
../.venv/Scripts/python -m pytest          # pruebas: Ollama simulado con guiones, MCP simulado sobre SQLite real
../.venv/Scripts/python -m pyflakes app migraciones tests
cd ../../front && npm test && npm run lint && npm run build

# Seguridad (también en el job `seguridad` de la CI)
cd ../service && .venv/Scripts/pip-audit -r src/requirements.txt && .venv/Scripts/bandit -r src/app -ll
cd ../front && npm audit
```

Las pruebas del agente usan un Ollama simulado que sigue un guion (qué herramienta pide en cada turno), así se prueba
el ciclo completo sin GPU: corrección de SQL, DELETE rechazado, límite de pasos, Ollama o MCP caídos.

## 🛠️ Stack

Python 3.12+ · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 · MCP Python SDK · Ollama (qwen3:8b) · React 19 · Vite ·
TypeScript · Tailwind CSS v4 · shadcn/ui · Recharts · Docker Compose · GitHub Actions
