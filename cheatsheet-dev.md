# agents-system: cheatsheet de desarrollo

Todos los comandos se ejecutan desde la raíz del repositorio (o de la worktree). `.env` se carga, nunca se imprime.

## 1. Preparar el entorno

```bash
uv sync                       # instala todo (grupo dev = todos los extras) en .venv
cp .env.example .env          # solo la primera vez; lo edita el humano
docker compose up -d          # Postgres (5432) y Redis (6379)
docker compose ps             # esperar postgres "healthy"
uv run alembic upgrade head   # crea o actualiza las tablas
```

Después de un reinicio de la máquina los contenedores quedan apagados: `docker compose up -d` otra vez. Sin eso los tests live fallan con `ConnectionRefusedError`.

Base de datos de demo (la usan los guardrails live y los reportes):

```bash
docker exec agents-system-postgres-1 psql -U postgres -c 'CREATE DATABASE agents_system_demo;'
DEMO_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/agents_system_demo \
  uv run python demo/load_demo_company.py
```

## 2. Checks offline (antes de cada PR)

```bash
uv run ruff check .             # lint
uv run ruff format --check .    # formato (sin --check lo corrige)
uv run mypy src/                # tipos, modo estricto
uv run pytest -q                # suite completa offline (~4.000 tests)
```

`pytest` solo excluye `integration`, `live` y `load` (ver `addopts` en `pyproject.toml`).

Atajos útiles:

```bash
uv run pytest tests/test_main.py -q                 # un archivo
uv run pytest tests/test_main.py -k "lifespan" -q   # por nombre
uv run pytest -x -q                                 # corta en el primer fallo
uv run pytest --lf -q                               # solo los que fallaron la última vez
uv run pytest tests/test_structure_guards.py -q     # tamaño de módulos, capas, destinos de patch
uv run pytest tests/test_mechanism_suite.py -q      # suite de mecanismo (sin modelo)
uv run ruff check --fix . && uv run ruff format .   # corregir lint y formato
```

## 3. Tests de integración (servicios reales, sin modelo)

Necesitan Postgres/Redis levantados. Son los mismos que corre CI, uno por job:

```bash
uv run pytest -m integration tests/test_db_integration.py -v
uv run pytest -m integration tests/test_checkpointer_integration.py -v
uv run pytest -m integration tests/test_outbox_migration_integration.py -v
uv run pytest -m integration tests/test_audit_migration_integration.py -v
uv run pytest -m integration tests/test_reports_integration.py -v          # rol BI de solo lectura
uv run pytest -m integration tests/test_sql_query_integration.py -v        # herramienta SQL
uv run pytest -m integration tests/test_sales_reports_integration.py -v    # necesita la base de demo
uv run pytest -m integration tests/test_sandbox_integration.py -v          # necesita bwrap
uv run pytest -m integration tests/test_embeddings_integration.py -v
```

## 4. Tests live (modelo real)

Modelo de referencia, forzado en la línea de comandos:

```bash
set -a; . .env; set +a
EVAL_PROVIDER=openai_compatible OPENAI_COMPATIBLE_MODEL=openai/gpt-6-luna \
MODEL_PRICES='{"openai/gpt-6-luna": {"input_per_million": 0.1, "output_per_million": 0.5}}' \
EVAL_RUNS=3 uv run pytest -m live <módulo> -k "<escenarios>" -rA
```

Mirar siempre el nombre del modelo en la salida antes de confiar en el resultado.

Alternativa cuando la clave del proveedor de referencia no funciona (hay que decirlo en el PR):

```bash
set -a; . .env; set +a
EVAL_PROVIDER=anthropic ANTHROPIC_MODEL=claude-haiku-5-5 \
EVAL_RUNS=3 uv run pytest -m live <módulo> -rA
```

Qué módulo correr según lo que se tocó:

| Se tocó | Módulo |
|---|---|
| Runtime, grafo, interceptor, permisos, límites, auditoría, sandbox | `tests/test_live_eval_capabilities.py`, `tests/test_live_eval_guardrails.py` (más la suite de mecanismo offline) |
| `base`, `agent` o el contrato del prompt base | `tests/test_live_eval_capabilities.py`, `tests/test_live_eval_composition.py` |
| Una herramienta o conector | `tests/test_live_eval_capabilities.py -k <capacidad>` y la composición de los agentes que la declaran |
| Un agente de referencia | `tests/test_live_eval_composition.py -k sales_agent` (o `data_agent`, `developer_agent`) |
| Canal, app servida, memoria de conversación | `tests/test_live_eval_phase1.py`, `tests/test_live_smoke.py` |
| API `Agent`, `extends`, skills, importer | `tests/test_live_eval_phase4.py` |
| Concurrencia, worker del webhook, outbox, pools | `tests/test_live_load_phase3.py` |
| Herramienta SQL o reportes | `tests/test_live_eval_sql_query.py` |
| El runner de evals o la suite de capacidades | `tests/test_live_eval_capabilities.py`, `tests/test_live_eval_folder_target.py` |

```bash
python scripts/agents_extending.py operator-agent   # qué agentes extienden a otro
```

Suite live completa (los tres grupos: mecanismo, comportamiento, composición):

```bash
OPENAI_COMPATIBLE_MODEL=openai/gpt-6-luna scripts/run-live-suite.sh           # EVAL_RUNS=3, ~12-15 min
OPENAI_COMPATIBLE_MODEL=openai/gpt-6-luna scripts/run-live-suite.sh --quick   # EVAL_RUNS=1, pasada barata
EVAL_PROVIDER_OVERRIDE=anthropic ANTHROPIC_MODEL=claude-haiku-5-5 scripts/run-live-suite.sh   # en Haiku
```

Deja logs y resumen con costo en `evals/results/live-suite-<fecha>/` (ignorado por git). El script carga `.env` de la raíz donde corre: una worktree sin `.env` necesita las variables exportadas antes.

Matriz de capacidades por modelo (información, no es un gate):

```bash
set -a; . .env; set +a
EVAL_PROVIDER=openai_compatible MODEL_PRICES='{...los tres modelos...}' \
uv run python scripts/run-capability-matrix.py \
  --model openai/gpt-6-luna --model google/gemini-3.8-flash --model deepseek/deepseek-v4-flash \
  --runs 3
# opcional: --capability grounding --capability memory
```

Imprime la tabla en Markdown y escribe JSON y Markdown en `evals/results/`. Sale con 1 si alguna celda no pasa su umbral.

## 5. Ejecutar la app

`agents_system.main` no tiene un `app` a nivel de módulo: exporta la fábrica `create_app(registry_factory=...)`. Arranque mínimo, que prueba el cableado de Postgres, Redis y FastAPI sin roles ni herramientas:

```bash
mkdir -p /tmp/smoke && cat > /tmp/smoke/smoke_app.py <<'EOF'
from agents_system.harness.registry import ToolRegistry
from agents_system.main import create_app

app = create_app(registry_factory=lambda *a, **k: ToolRegistry())
EOF
ALLOW_INSECURE=true uv run uvicorn smoke_app:app --app-dir /tmp/smoke --reload --port 8000
```

```bash
curl localhost:8000/health        # estado de postgres, redis y worker del webhook
curl localhost:8000/v1/models     # adapter compatible con OpenAI (vacío si no hay runtimes registrados)
```

También existe `agents_system.server:app`, que construye la app al primer acceso. Rutas: `GET /health`, `POST /webhook` (WhatsApp, firmado con HMAC), `GET /v1/models`, `POST /v1/chat/completions`.

Ver la configuración efectiva (imprime valores: no pegar la salida en ningún lado):

```bash
uv run python -c "from agents_system.config import get_settings; print(get_settings())"
```

## 6. Probar el paquete como librería

```bash
scripts/smoke-installed-wheel.sh
```

Construye el wheel, lo instala solo (sin extras) en un entorno descartable y corre el ejemplo del README y el Quickstart con el entorno vacío.

## 7. Base de datos

```bash
uv run alembic upgrade head                          # aplicar migraciones
uv run alembic current                               # revisión actual
uv run alembic revision --autogenerate -m "mensaje"  # nueva migración
docker exec -it agents-system-postgres-1 psql -U postgres agents_system   # consola SQL
```

## 8. Git, PR y CI

```bash
git config user.email 63928063+nahuel893@users.noreply.github.com   # en cada checkout y worktree
git worktree add ../agents-system-worktrees/<nombre> -b <tipo>/<issue>-<slug> origin/main
git log --format='%ae %ce' origin/main..HEAD                        # revisar identidad antes del push
rg -f .pi/ops/forbidden-terms.txt <archivos>                        # salida 1 = limpio
gh issue list --label priority:high
gh pr create --title "..." --body-file <archivo>                    # el cuerpo lleva "Closes #NN"
gh pr checks <número> --watch
```

Otros checks que corre CI:

```bash
git ls-files -z -- '*.sh' | xargs -0 shellcheck
.venv/bin/python scripts/check_role_governance_marker.py
```

## 9. Release (solo con el visto bueno del dueño)

```bash
scripts/release.sh pr            # abre o actualiza el PR de release
# en la rama de release, el gate:
scripts/run-live-suite.sh        # 1. suite live completa, modelo de referencia
scripts/smoke-installed-wheel.sh # 2. wheel instalado
#                                  3. docs/platform/features.md y su gemelo ES al día
scripts/release.sh tag           # después del merge: tag vX.Y.Z y GitHub Release
uv add "agents-system[<extras>] @ git+https://github.com/nahuel893/agents-system@vX.Y.Z"   # verificación en un proyecto limpio
```

Nunca se publica en PyPI.

## 10. Índice de código

```bash
codegraph explore "<pregunta>"   # antes de grep o de leer archivos
codegraph sync -q .              # refrescar el índice después de editar
```
