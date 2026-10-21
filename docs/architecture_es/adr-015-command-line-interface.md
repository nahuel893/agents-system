# ADR-015 — La interfaz de línea de comandos

**Estado:** Propuesto · **Fecha:** 2026-10-18 · **Enmienda:** ADR-004 D7; ADR-005 §4 (la ruta de las migraciones) · **Issue:** #312

## Resumen

El paquete instala un comando, `agents`, con `agents-system` como alias y `python -m agents_system` como tercera vía de entrada.

**Subcomandos.**

- En #312, construidos por #317: `check`, `chat`, `serve`, `db upgrade` y `db current`.
- Nuevo aquí: `ask`, un comando de una sola ejecución que puede llamar cualquier arnés con acceso a un shell. Llega en un seguimiento de #317.
- Aplazados: `eval`, `new` y el autocompletado de shell.

**Forma.** Es `argparse` de la biblioteca estándar. Cada subcomando importa sus dependencias opcionales solo cuando se ejecuta, así que el núcleo no gana ninguna dependencia.

**El contrato.**

- **Los códigos de salida** son estables y están probados.
- **stdout** lleva solo resultados. `--json` da esquemas versionados, y llega en el seguimiento.
- **Los logs** van a stderr, en ERROR por defecto.
- **La configuración** tiene un único orden de precedencia, y la CLI nunca imprime un secreto.

**Qué pasa al paquete.** Las migraciones pasan al paquete, de modo que un wheel instalado pueda migrar su base de datos.

**Qué usa `check`.** `check` explica una superficie de herramientas mediante una función pública, que la advertencia de #310 comparte.

**Cómo se entrega.** #317 construye la mayor parte. Un pull request de seguimiento agrega el resto: `ask`, `--json`, `--strict`, `--env-file`, las llamadas a herramientas en stderr y las pruebas que faltan (D12).

## Contexto

**En `main`, el paquete no instala ningún comando** (#312):

- **Servir** necesita `uvicorn agents_system.main:app`.
- **Migrar** necesita un clon: `alembic/` está en la raíz del repositorio, y el wheel incluye `src/agents_system` más `platform/` (`pyproject.toml:90`, `:97-98`). La revisión `007`, el checkpointer, es necesaria antes del arranque.
- **Inspeccionar un agente** necesita Python. Nada muestra a qué se resuelve un agente, que es como #310 pasó inadvertido.
- **Conversar con un agente** necesita un bucle de chat.

**#317 construye la mayor parte de este ADR.** Es el pull request de #312:

- **Puntos de entrada.** `agents` y `agents-system` en `[project.scripts]`, ambos `agents_system.cli:main`, más `python -m agents_system`.
- **Subcomandos.** `check`, `chat`, `serve`, `db upgrade` y `db current`, un módulo cada uno bajo `src/agents_system/cli/`.
- **Migraciones.** Pasan a `src/agents_system/migrations/versions/`, y el `alembic.ini` de la raíz apunta allí.
- **Agregados al harness.** `injector.explain_denial` y `loader.extends_chain`.
- **Pruebas.** Pruebas unitarias mediante `main`, pruebas de smoke de `agents check` y de `db upgrade`, y un job de CI, `cli-db-migration`, que ejecuta las migraciones. Un escenario en vivo para `chat`, `tests/test_live_cli_chat.py`, existe pero todavía no se ejecutó contra un modelo real.

**Lo que le falta a #317 respecto de este ADR.**

- `--json` y sus esquemas versionados (D3);
- `agents ask` (D9);
- `--env-file` (D5);
- `check --strict` (D2, D7);
- las llamadas a herramientas en stderr en `chat` (D8): #317 las imprime en stdout;
- "not in registry" como motivo del harness (D7): #317 lo calcula en `cli/check.py`;
- pruebas de referencia (*golden*) de `--help`, y pruebas de subproceso de los tres puntos de entrada (D11).

**Un comienzo anterior queda reemplazado.** El commit local `ab823a7` empezó la primera fase de este ADR. #317 lo reemplaza, y no se va a publicar.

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
- 12 módulos de prueba (`rg -l alembic tests`, medido en `98aa9e8`);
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
- **Un módulo por subcomando.** `cli/__init__.py` importa los módulos de subcomando (`chat`, `check`, `db` y `serve`) al arrancar. Cada uno expone `add_parser(subparsers)` y `run(args, out) -> int`. Un subcomando nuevo es un módulo más en esa lista.
- **Las dependencias opcionales se cargan tarde.** Cada módulo importa sus dependencias opcionales solo dentro de `run`, de modo que `agents --help` no carga ningún paquete opcional.
- **Extras ausentes.** Un subcomando que necesita un extra lanza el `MissingExtraError` existente.

### D2 — Códigos de salida estables

| Código | Significado |
|---|---|
| 0 | Éxito |
| 1 | Un error de runtime, un extra ausente, o un agente que no se resuelve |
| 2 | Un error de uso |
| 3 | `check --strict` encontró una herramienta declarada denegada |
| 4 | El turno de `ask` terminó sin una respuesta, por errores de herramienta o por un timeout |
| 130 | Interrumpido (Ctrl-C) |

- **Cómo los asigna `main`.**
  - **1:** captura `CLIError` y `MissingExtraError` e imprime el motivo en stderr, en una línea y sin traceback.
  - **2:** un error de argparse, un comando desconocido o ningún comando.
  - **4:** `ask` lo devuelve cuando su turno termina por errores de herramienta o por un timeout (D9).
  - **130:** captura `KeyboardInterrupt`.
- **Por qué `check` sale con 0 ante denegaciones por defecto.** Una herramienta que queda sin grant suele ser deliberada: el despliegue o quien llama a la biblioteca la otorga. Por eso el informe muestra la denegación sin fallar. `--strict` convierte cualquier herramienta declarada denegada en la salida 3, lo que da a la CI un bloqueo.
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
- **Entrega.** La decisión no cambia. La entrega el seguimiento (ítem CLI-6 del plan), no #317.

### D4 — Logging

- **La CLI configura structlog por sí misma:** a stderr, en ERROR por defecto. El flag de nivel superior `-v/--verbose` muestra todo, en DEBUG (`cli/_common.py:setup_logging`).
- **Por qué ERROR y no WARNING.** En WARNING, stderr repetiría las denegaciones que `check` ya informa en stdout.
- **`agents serve`** conserva el `setup_logging()` propio de la app servida.
- **Los valores por defecto de la biblioteca no se tocan.** Si la biblioteca misma debería dejar de imprimir en stdout es la pregunta de #310, no de este ADR.

### D5 — Precedencia de la configuración

- **El orden.** Flags, luego variables de entorno, luego el archivo indicado por `--env-file`, luego `.env` en el directorio de trabajo, luego los valores por defecto del código.
- **`--env-file` reemplaza al `.env` implícito.** No se apila encima de él.
- **Dentro del paquete, este es el orden existente de pydantic-settings.** La CLI pasa los flags como argumentos de inicialización y `--env-file` como el archivo dotenv.
- **Sin secretos en la salida.** La CLI nunca imprime un secreto: ni en los valores por defecto de la ayuda, ni en errores, ni en la salida de `check`, ni en `--json`. Los valores de ajustes marcados como secretos se muestran como `set` o `unset`.
- **Entrega.** La decisión no cambia, y la entrega el seguimiento. El `chat` de #317 lee `.env` del directorio de trabajo directamente, con `dotenv_values(".env")`, para encontrar `ADAPTER_PROVIDER`. El seguimiento hace pasar esa lectura por este orden, de modo que `--env-file` también la reemplaza.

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
- **Entrega.** #317 entrega el traslado y ambos comandos. `docker-compose.prod.yml` conserva `alembic upgrade head`, que funciona mediante el `alembic.ini` de la raíz.

### D7 — `check`

- **Qué informa.** `agents check <agent>` resuelve una ruta de carpeta, o un nombre predefinido o de referencia, e imprime:
  - la cadena `extends`, a partir de `loader.extends_chain`;
  - los permisos declarados;
  - cada herramienta declarada, como equipada o como denegada con su motivo;
  - los límites de ejecución;
  - la política de memoria.
- **Flags.**
  - `--grant PERM`, repetible, simula el grant de quien llama.
  - `--registry module:attr` carga el `ToolRegistry` del usuario, o una fábrica que devuelve uno.
  - `--strict` sale con 3 ante cualquier herramienta declarada denegada (D2). Llega en el seguimiento.
  - `--json` (D3) llega en el seguimiento.
- **El objetivo: una función del harness da todos los motivos.**
  - Devuelve una decisión por cada herramienta declarada.
  - Sus motivos incluyen "not in registry", devuelto en vez de lanzado.
  - `resolve_tool_surface` la usa, y también la advertencia de #310.
  - No hay una segunda implementación de las reglas.
- **Qué construye #317.**
  - `injector.explain_denial(spec, definition, granted)` explica una herramienta registrada. Toma la decisión del propio `_deny_reason` del injector, y luego dice si a cada permiso faltante el agente no lo declara o quien llama no lo otorga.
  - "Not in registry" se calcula en `cli/check.py`, fuera del harness.
- **Qué queda.** El ítem CLI-3 del plan, junto con #310, mueve "not in registry" al harness, de modo que una sola función explique cada herramienta declarada, registrada o no.
- **Código de salida.**
  - 0 cuando el informe se muestra, herramientas denegadas incluidas;
  - 3 con `--strict`, ante cualquier herramienta declarada denegada;
  - 1 cuando el agente no se resuelve, o cuando `--registry` o un `--grant` no se pueden cargar;
  - 2 ante un error de uso, como la falta del argumento del agente (D2).

### D8 — `chat`

- **El modelo.** `agents chat <agent>` elige su modelo en este orden:
  1. `--provider`, con `--model` para un id de modelo distinto del predeterminado del proveedor;
  2. el modelo declarado del agente, cuyo id reemplaza `--model`;
  3. `ADAPTER_PROVIDER`, del entorno o de `.env` (D5).

  Sin ninguno de ellos, sale con 1 y lo dice.
- **El bucle.** Conserva el historial completo del turno, llamadas a herramientas incluidas.
- **Las llamadas a herramientas y sus resultados van a stderr,** de modo que stdout lleva las respuestas. #317 las imprime en stdout, junto a las respuestas; el seguimiento las mueve.
- **La respuesta.** Imprime el texto de la respuesta en stdout, nunca sus bloques de contenido crudos. #317 lo lee de `AIMessage.text` de LangChain, así que `_extract_assistant_text` del adaptador queda donde está.
- **Flags.** `--provider`, `--model`, `--grant` y `--registry`.
- **Salir.** `exit`, `quit` o Ctrl-D terminan.

### D9 — `ask`

- **Qué hace.** `agents ask <agent> "<message>" [--json]` ejecuta un turno sin estado y termina.
- **Para quién es.** Cualquier arnés que pueda ejecutar un comando de shell (Pi, OpenCode, Claude Code) puede llamar a un agente así, sin servidor y sin MCP.
- **Salida simple.** El texto de la respuesta.
- **Salida `--json`** (`agents-system.ask/v1`):
  - la respuesta;
  - cada llamada a herramienta, con su nombre y estado;
  - el consumo del turno;
  - cómo terminó el turno, en `ended`: `answered`, `limit_reached`, `tool_errors` o `timed_out`.
- **Flags.** Recibe los mismos flags `--model`, `--provider`, `--grant` y `--registry` que `chat`.
- **Código de salida.** Todo final imprime una respuesta, porque el runtime cierra los límites alcanzados, los errores de herramienta y los timeouts con una respuesta controlada. El código de salida los distingue:
  - 0 cuando `ended` es `answered` o `limit_reached`;
  - 4 cuando `ended` es `tool_errors` o `timed_out`;
  - 1 ante un error de runtime.
- **Por qué 4 para errores de herramienta y timeouts.** Un arnés que solo ejecuta un comando de shell lee el código de salida, no `--json`. Una herramienta que falla o un timeout es algo que puede reintentar o informar, así que la salida 0 lo ocultaría. Una respuesta de límite es el agente deteniéndose dentro de los límites que fija su definición, así que sigue siendo 0. Agregar el código 4 es un cambio menor según el contrato de D2.
- **Entrega.** La decisión no cambia, y la entrega el seguimiento (ítem CLI-6 del plan).

### D10 — Aplazado

- **`agents eval <scenarios>`** y **`agents new <name>`** se aplazan, como ya dice #312.
- **El autocompletado de shell** también se aplaza, porque `argparse` de la biblioteca estándar no lo tiene y un paquete de autocompletado sería una dependencia nueva.

### D11 — Pruebas

- **Qué prueba #317.**
  - **Pruebas unitarias mediante `main([...])`** (`tests/test_cli.py`): parseo, los códigos de salida 0, 1 y 2, cada subcomando, y un extra ausente ejecutado en un subproceso.
  - **Pruebas del harness** de `explain_denial` (`tests/test_harness_injector.py`).
  - **El smoke del wheel** (`scripts/smoke-installed-wheel.sh`), desde fuera del repositorio: `agents --help`, `agents-system --help`, y `agents check` sobre una copia del `sales-agent` de referencia. También verifica que el wheel incluya cada migración. Con `SMOKE_DATABASE_URL` definido, ejecuta `agents db upgrade` y `agents db current` contra una base descartable.
  - **El job de CI `cli-db-migration`** ejecuta `tests/test_cli_db_integration.py`: `python -m agents_system db upgrade` sobre una base Postgres vacía, desde fuera del checkout.
  - **Un escenario en vivo para `chat`** (`tests/test_live_cli_chat.py`): un turno que necesita una herramienta, sobre el modelo de referencia.
- **Qué pasa al seguimiento.**
  - **Textos de ayuda de referencia (*golden*),** de modo que un cambio accidental de flag hace fallar una prueba.
  - **Pruebas de subproceso** de `agents`, `agents-system` y `python -m agents_system`, con los mismos códigos de salida y la misma separación entre stdout y stderr.
  - **Pruebas de los códigos de salida que #317 no cubre:** 3, 4 y 130, con una prueba de `ask` por cada final.
  - **`--json`** contra su esquema.
  - **Un escenario en vivo para `ask`:** un turno que necesita una herramienta, sobre el modelo de referencia.
- **Plataformas.** Nada en la CLI es específico de un shell, así que debería funcionar en macOS y Windows, pero solo se prueba Linux, y los docs lo dicen.

### D12 — Entrega mediante #317 y un seguimiento

- **#317 entrega** D1, D2 sin `--strict` ni el código 4, D4, D6 y D10, y parte de D7, D8 y D11.
- **Un pull request de seguimiento entrega** (ítem CLI-6 del plan):
  - D3, `--json` y sus esquemas;
  - el `--strict` de D2;
  - D5, `--env-file` y el orden de precedencia;
  - las llamadas a herramientas en stderr de D8;
  - D9, `agents ask`, con el código 4 de D2;
  - las pruebas de ayuda de referencia y de subproceso de D11.
- **CLI-3, junto con #310,** entrega el motivo del harness de D7: "not in registry" pasa de `cli/check.py` al harness.
- **`ab823a7` queda reemplazado** por #317 y no se va a publicar.

## Consecuencias

- **Un wheel instalado se basta por sí solo.** Puede servir, migrar, inspeccionar y conversar sin un clon.
- **Una sola explicación de las superficies de herramientas** sirve a `check`, a #310 y a los logs, una vez que CLI-3 mueva "not in registry" al harness.
- **La ubicación de las migraciones cambia para quienes contribuyen.** `alembic upgrade head` sigue funcionando, pero las rutas en los docs, el Dockerfile y las pruebas cambian en un solo pull request, #317.
- **Los arneses obtienen una interfaz estable y automatizable:** códigos de salida ahora, y JSON versionado con el seguimiento.
- **`check` informa por defecto y bloquea cuando se le pide.** Una ejecución simple sale con 0 ante denegaciones; la CI agrega `--strict`.
- **El "no un punto de entrada empaquetado" de ADR-004 D7 deja de valer.** La demo sigue siendo un script simple.

## Alternativas consideradas

- **Click o Typer.** Rechazada: una dependencia del núcleo para unos pocos subcomandos. `argparse` los cubre.
- **Dejar las migraciones en la raíz del repositorio y distribuirlas como datos del paquete.** Rechazada: dos ubicaciones que mantener sincronizadas. Una única ubicación empaquetada, con un `alembic.ini` en la raíz que apunte a ella, es más simple.
- **`check` reimplementando las reglas del injector.** Rechazada: las dos divergirían, y #310 pide una sola fuente de motivos.
- **Logs en stdout con un flag `--quiet`.** Rechazada: un arnés que parsea stdout se rompería cada vez que se agregara una línea de log.
- **`check` saliendo con 3 ante cualquier denegación por defecto.** Rechazada: una herramienta que queda sin grant suele ser deliberada, así que un agente sano fallaría. `--strict` da a la CI ese bloqueo cuando lo quiere.
- **WARNING como nivel de log por defecto.** Rechazada: stderr repetiría las denegaciones que `check` ya informa en stdout. ERROR es el valor por defecto, y `-v` muestra todo.

## Entrega

#312 se entrega mediante #317, luego CLI-3 y un pull request de seguimiento:

| Lo entrega | Alcance | Ítems del plan |
|---|---|---|
| #317, para #312 | Los puntos de entrada y el despacho (D1); los códigos de salida 0, 1, 2 y 130 (D2); el logging (D4); las migraciones en el paquete, con `db upgrade` y `db current` (D6); `check` con `explain_denial` (D7); `chat` y su escenario en vivo (D8); docs EN + ES, el smoke del wheel y el job de CI de migraciones | CLI-1, CLI-2, CLI-4, CLI-5, CLI-7 |
| CLI-3, junto con #310 | "Not in registry" como motivo del harness, compartido con la advertencia de #310 (D7) | CLI-3 |
| El seguimiento, un issue nuevo | `ask`, su código de salida 4 y su escenario en vivo (D9); `--json` (D3); `--strict` (D2, D7); `--env-file` (D5); las llamadas a herramientas en stderr (D8); las pruebas de ayuda de referencia y de subproceso (D11) | CLI-6 |

Los ítems de trabajo están en el [plan de capacidades de agentes](../delivery_es/agent-capabilities-plan.md).
