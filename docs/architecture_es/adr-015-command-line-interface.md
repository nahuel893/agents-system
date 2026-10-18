# ADR-015 — La interfaz de línea de comandos

**Estado:** Propuesto · **Fecha:** 2026-10-18 · **Enmienda:** ADR-004 D7 · **Issue:** #312

## Resumen

El paquete instala un comando, `agents`, con `agents-system` como alias y `python -m agents_system` como tercera vía de entrada.

**Subcomandos.**

- En #312: `check`, `chat`, `serve`, `db upgrade` y `db current`.
- Nuevo aquí: `ask`, un comando de una sola ejecución que puede llamar cualquier arnés con acceso a un shell.
- Aplazados: `eval`, `new` y el autocompletado de shell.

**Forma.** Es `argparse` de la biblioteca estándar con subcomandos importados de forma perezosa, así que el núcleo no gana ninguna dependencia.

**El contrato.**

- **Los códigos de salida** son estables y están probados.
- **stdout** lleva solo resultados; `--json` da esquemas versionados.
- **Los logs** van a stderr, en WARNING por defecto.
- **La configuración** tiene un único orden de precedencia, y la CLI nunca imprime un secreto.

**Qué pasa al paquete.** Las migraciones pasan al paquete, de modo que un wheel instalado pueda migrar su base de datos.

**Qué usa `check`.** `check` explica una superficie de herramientas mediante una función pública, que la advertencia de #310 comparte.

## Contexto

**Hoy el paquete no instala ningún comando** (#312):

- **Servir** necesita `uvicorn agents_system.main:app`.
- **Migrar** necesita un clon: `alembic/` está en la raíz del repositorio, y el wheel incluye `src/agents_system` más `platform/` (`pyproject.toml:90`, `:97-98`). La revisión `007`, el checkpointer, es necesaria antes del arranque.
- **Inspeccionar un agente** necesita Python. Nada muestra a qué se resuelve un agente, que es como #310 pasó inadvertido.
- **Conversar con un agente** necesita un bucle de chat.

**T1 existe, sin publicar.** El commit `ab823a7`, en la rama `feat/312-cli`:

- **Puntos de entrada.** `agents` y `agents-system` en `[project.scripts]`, ambos `agents_system.cli:main`, más `python -m agents_system`.
- **Despacho.** Un registro perezoso `COMMANDS`, donde cada módulo de subcomando define `run(argv, *, prog) -> int` (`src/agents_system/cli/__init__.py:30-35` en esa rama).
- **`agents serve`.** Se ejecuta mediante un import string de fábrica de uvicorn.
- **Errores.** `MissingExtraError` devuelve 1, y un `agents` solo imprime la ayuda y devuelve 2.

**Lo que le falta a T1.**

- un contrato de códigos de salida;
- `--json`;
- configuración de logging.

**El logging hoy.**

- `setup_logging()` (`src/agents_system/observability/logging.py:16`) se llama solo desde `main.py` (`:1852`).
- Sin ella, la configuración por defecto de structlog imprime en stdout.
- Una ejecución como biblioteca o CLI escribe por lo tanto líneas de log en la salida que lee un usuario o un arnés. La exploración contó unas 16 líneas así delante de la respuesta del Quickstart.

**La configuración hoy.** `ProviderSettings` y `Settings` leen ambos `.env` del directorio de trabajo de forma implícita (`src/agents_system/config.py:73`, `:123`). pydantic-settings ubica los argumentos de inicialización por encima de las variables de entorno, y las variables de entorno por encima del archivo dotenv.

**Las migraciones se referencian desde muchos lugares:**

- `alembic.ini` (`script_location`, línea 8);
- el `Dockerfile` (líneas 39-40);
- `docker-compose.prod.yml` (línea 66, `alembic upgrade head`);
- el arnés en vivo (`_run_migrations(database_url, *, repo_root)`, `src/agents_system/evals/live_harness.py:564`);
- 12 módulos de prueba (`rg -l alembic tests`);
- docs en EN y ES (`docs/operations/deployment.md`, `docs/platform/audit.md`, `docs/platform/conversation-memory.md`, `docs/platform/features.md`, ADR-005 y sus gemelos).

**`check` no puede reutilizar el injector tal como está.**

- **Qué devuelve.** `resolve_tool_surface` devuelve denegaciones `(name, reason)` (`src/agents_system/harness/injector.py:155`).
- **Qué lanza.** Una herramienta desconocida lanza `InjectionError` en cambio (`injector.py:191`).
- **Quién necesita los motivos.** `check` necesita todos los motivos, "not in registry" incluido, y también la advertencia de #310.

**Piezas reutilizables.**

- `_extract_assistant_text` (`src/agents_system/integration/openai_adapter.py:191`) convierte bloques de contenido en texto.
- El streaming SSE para el adaptador es #314, abierto.

**ADR-004 D7** eligió "`examples/demo/app.py`, no un punto de entrada empaquetado". Una CLI empaquetada enmienda esa elección; la demo en sí se mantiene.

## Decisión

### D1 — Comando y despacho

- **Tres vías de entrada.** `agents` y `agents-system` como puntos de entrada, más `python -m agents_system`.
- **Ninguna dependencia nueva.** Solo `argparse` de la biblioteca estándar.
- **El registro `COMMANDS`.** Cada subcomando es un módulo con `run(argv, *, prog) -> int`, importado solo cuando se elige, de modo que `agents --help` no carga ningún paquete opcional.
- **Extras ausentes.** Un subcomando que necesita un extra lanza el `MissingExtraError` existente.

### D2 — Códigos de salida estables

| Código | Significado |
|---|---|
| 0 | Éxito |
| 1 | Un error de runtime, o un extra ausente |
| 2 | Un error de uso: un error de argparse, un comando desconocido o ningún comando |
| 3 | `check` encontró problemas: el agente no se resuelve, o una herramienta declarada se deniega |

- **Dónde se documentan.** En `docs/platform/cli.md`.
- **Cómo se prueban.** Mediante `main([...])` y mediante un subproceso.
- **El contrato.** Un código nuevo es un cambio menor; cambiar el significado de un código existente es un cambio incompatible.

### D3 — Salida

- **stdout lleva solo resultados:** el informe de `check`, la respuesta, la revisión. Todo lo demás va a stderr.
- **`--json`** da un documento JSON por invocación, con un nombre de esquema versionado:
  - `"schema": "agents-system.check/v1"` para `check`;
  - `"schema": "agents-system.ask/v1"` para `ask`.

  Un esquema agrega campos de forma compatible; un cambio incompatible sube la versión.
- **El texto para humanos es el valor por defecto.**

### D4 — Logging

- **La CLI configura structlog por sí misma:** a stderr, en WARNING por defecto. `-v` da INFO y `-vv` DEBUG.
- **`agents serve`** conserva el `setup_logging()` propio de la app servida.
- **Los valores por defecto de la biblioteca no se tocan.** Si la biblioteca misma debería dejar de imprimir en stdout es la pregunta de #310, no de este ADR.

### D5 — Precedencia de la configuración

- **El orden.** Flags, luego variables de entorno, luego el archivo indicado por `--env-file`, luego `.env` en el directorio de trabajo, luego los valores por defecto del código.
- **`--env-file` reemplaza al `.env` implícito.** No se apila encima de él.
- **Dentro del paquete, este es el orden existente de pydantic-settings.** La CLI pasa los flags como argumentos de inicialización y `--env-file` como el archivo dotenv.
- **Sin secretos en la salida.** La CLI nunca imprime un secreto: ni en los valores por defecto de la ayuda, ni en errores, ni en la salida de `check`, ni en `--json`. Los valores de ajustes marcados como secretos se muestran como `set` o `unset`.

### D6 — Las migraciones se distribuyen en el paquete

- **El traslado.** Las revisiones pasan a `agents_system/migrations/` (`src/agents_system/migrations/`), de modo que el wheel las incluye con su regla `packages` existente.
- **`agents db upgrade` y `agents db current`.**
  - Envuelven la API de Alembic con una configuración programática que apunta a los scripts empaquetados.
  - `--database-url` reemplaza la URL configurada.
  - Ambos necesitan el extra `postgres`.
- **Quienes contribuyen no se ven afectados.** El `alembic.ini` de la raíz del repositorio mantiene funcionando `alembic upgrade head`: su `script_location` apunta al nuevo directorio.
- **Qué debe seguir al traslado, en el mismo cambio:**
  - `alembic.ini` (`script_location`);
  - `Dockerfile:39-40`;
  - `docker-compose.prod.yml:66` (puede pasar a `agents db upgrade`);
  - `evals/live_harness.py:564`;
  - cada prueba que nombra `alembic/`;
  - los docs EN y ES listados en el Contexto.

### D7 — `check`

- **Qué informa.** `agents check <agent>` resuelve una ruta de carpeta, o un nombre predefinido o de referencia, e imprime:
  - la cadena `extends`;
  - los permisos declarados;
  - cada herramienta declarada, como equipada o como denegada con su motivo;
  - los límites de ejecución;
  - la política de memoria.
- **Flags.**
  - `--grant PERM`, repetible, simula el grant de quien llama.
  - `--registry module:attr` carga el `ToolRegistry` del usuario, o una fábrica que devuelve uno.
- **Una función pública de explicación.** Los motivos salen de `explain_tool_surface(definition, registry, granted)` en el harness:
  - devuelve una decisión por cada herramienta declarada;
  - sus motivos incluyen "not in registry", devuelto en vez de lanzado;
  - `resolve_tool_surface` la usa, y también la advertencia de #310;
  - no hay una segunda implementación de las reglas.
- **Código de salida.** Sale con 3 ante cualquier denegación o un agente sin resolver (D2), de modo que puede bloquear la CI.

### D8 — `chat`

- **El modelo.** `agents chat <agent>` usa el modelo declarado del agente, a menos que `--model` o `--provider` lo reemplacen. Los valores por defecto siguen a `ProviderSettings`.
- **El bucle.** Conserva el historial completo del turno, llamadas a herramientas incluidas, y muestra cada llamada a herramienta y su resultado en stderr.
- **La respuesta.** Imprime el texto de la respuesta en stdout, reutilizando la lógica de bloque de contenido a texto del adaptador, que pasa a un módulo compartido.
- **Flags.** `--grant` y `--registry`.
- **Salir.** `exit` o Ctrl-D terminan.

### D9 — `ask`

- **Qué hace.** `agents ask <agent> "<message>" [--json]` ejecuta un turno sin estado y termina.
- **Para quién es.** Cualquier arnés que pueda ejecutar un comando de shell (Pi, OpenCode, Claude Code) puede llamar a un agente así, sin servidor y sin MCP.
- **Salida simple.** El texto de la respuesta.
- **Salida `--json`** (`agents-system.ask/v1`):
  - la respuesta;
  - cada llamada a herramienta, con su nombre y estado;
  - el consumo del turno;
  - cómo terminó el turno: `answered`, `limit_reached`, `tool_errors` o `timed_out`.
- **Flags.** Recibe los mismos flags `--model`, `--provider`, `--grant` y `--registry` que `chat`.
- **Código de salida.** Sale con 0 siempre que el turno haya producido una respuesta, incluida una respuesta controlada de límite, y con 1 ante un error de runtime.

### D10 — Aplazado

- **`agents eval <scenarios>`** y **`agents new <name>`** se aplazan, como ya dice #312.
- **El autocompletado de shell** también se aplaza, porque `argparse` de la biblioteca estándar no lo tiene y un paquete de autocompletado sería una dependencia nueva.

### D11 — Pruebas

- **Pruebas unitarias** mediante `main([...])`, por subcomando: parseo, cada código de salida y `--json` contra su esquema.
- **Pruebas de subproceso** de `agents`, `agents-system` y `python -m agents_system`.
- **Textos de ayuda de referencia (*golden*),** de modo que un cambio accidental de flag hace fallar una prueba.
- **El smoke del wheel** (`scripts/smoke-installed-wheel.sh`) ejecuta `agents --help` y `agents check` sobre un agente de referencia desde fuera del repositorio, y `agents db upgrade` contra una base vacía en el job de integración.
- **Escenarios en vivo** para `chat` y `ask`: un turno que necesita una herramienta, sobre el modelo de referencia.
- **Plataformas.** Nada en la CLI es específico de un shell, así que debería funcionar en macOS y Windows, pero solo se prueba Linux, y los docs lo dicen.

### D12 — Volver a revisar T1 antes de publicarlo

- **Qué revisar.** T1 (`ab823a7`) se vuelve a revisar contra D2 a D4 antes de su pull request.
- **Qué cumple ya.** Sus códigos de salida 1 y 2.
- **Qué necesita.** El logging a stderr de D4 y la disciplina de stdout de D3, que se aterrizan en el mismo pull request.

## Consecuencias

- **Un wheel instalado se basta por sí solo.** Puede servir, migrar, inspeccionar y conversar sin un clon.
- **Una sola explicación de las superficies de herramientas** sirve a `check`, a #310 y a los logs.
- **La ubicación de las migraciones cambia para quienes contribuyen.** `alembic upgrade head` sigue funcionando, pero las rutas en los docs, el Dockerfile y las pruebas cambian en un solo pull request.
- **Los arneses obtienen una interfaz estable y automatizable:** códigos de salida y JSON versionado.
- **El "no un punto de entrada empaquetado" de ADR-004 D7 deja de valer.** La demo sigue siendo un script simple.

## Alternativas consideradas

- **Click o Typer.** Rechazada: una dependencia del núcleo para unos pocos subcomandos. `argparse` los cubre.
- **Dejar las migraciones en la raíz del repositorio y distribuirlas como datos del paquete.** Rechazada: dos ubicaciones que mantener sincronizadas. Una única ubicación empaquetada, con un `alembic.ini` en la raíz que apunte a ella, es más simple.
- **`check` reimplementando las reglas del injector.** Rechazada: las dos divergirían, y #310 pide una sola fuente de motivos.
- **Logs en stdout con un flag `--quiet`.** Rechazada: un arnés que parsea stdout se rompería cada vez que se agregara una línea de log.

## Entrega

Las fases son las tareas de #312, más `ask` y la revisión de T1:

| Fase | Alcance |
|---|---|
| T1 + D12 | El esqueleto, `serve`, y luego los códigos de salida, el logging y la disciplina de stdout |
| T2 | Migraciones en el paquete; `db upgrade` y `db current` |
| T3 | `explain_tool_surface`, compartida con #310; `agents check` |
| T4 | `agents chat`, y su escenario en vivo |
| Nuevo | `agents ask`, con `--json`, y su escenario en vivo |
| T5 | Docs EN + ES, y el smoke del wheel |

Los ítems de trabajo están en el [plan de capacidades de agentes](../delivery_es/agent-capabilities-plan.md).
