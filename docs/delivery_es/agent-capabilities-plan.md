# Plan de capacidades de agentes — CLI, sub-agentes, enjambres y herramientas básicas

Estado: propuesto, 2026-10-18. Empieza cuando el responsable acepte los ADR en los que se apoya. Revisado el 2026-10-20: la Ola 1 sigue a #317, el pull request que construye la CLI para #312.

Este plan cubre cómo se construyen cuatro funcionalidades: una CLI, sub-agentes, enjambres y herramientas básicas. Fija su orden, sus porciones y qué significa "terminado" para cada una.

**Las decisiones viven en cinco ADR.** Cada uno está Propuesto hasta que el responsable lo acepte:

| ADR | Decide |
|---|---|
| [ADR-015](../architecture_es/adr-015-command-line-interface.md) | La interfaz de línea de comandos |
| [ADR-013](../architecture_es/adr-013-workspace-tools.md) | Las herramientas de archivos incorporadas |
| [ADR-006](../architecture_es/adr-006-agent-delegation.md) | Sub-agentes |
| [ADR-012](../architecture_es/adr-012-confined-code-execution.md) | Ejecución de código confinada y workspaces por sujeto |
| [ADR-014](../architecture_es/adr-014-agent-swarms.md) | Enjambres |

**Qué documento manda.**

- **El plan.** Este documento.
- **El contrato.** El issue de GitHub de cada ítem de trabajo.
- **Las reglas.** La Definition of done de `AGENTS.md` y [engineering-workflow.md](../delivery/engineering-workflow.md). Donde este plan las contradiga, ellas mandan y este plan está mal.

## Principios

- **El issue es la especificación.** Cada ítem de trabajo de abajo se convierte en un issue que enuncia el problema, los criterios de aceptación, las pruebas y las dependencias. El trabajo empieza solo sobre un issue que cumpla la Definition of Ready.
- **Porciones pequeñas.** Un ítem se dimensiona para unas 100 llamadas a herramientas y unas 400 líneas modificadas escritas a mano. Es una heurística de planificación, no un tope. Un ítem claramente mayor se divide antes de empezar, y uno que se pasa dice por qué en su pull request.
- **Modelos según el tipo de trabajo.** Los agentes de implementación corren en Sonnet. El trabajo de diseño corre en Opus: enmendar un ADR, o resolver una brecha que el issue no previó.
- **Un issue, una rama, un pull request,** con `Closes #NN`. Los nombres de rama llevan el número del issue.
- **Los ítems de seguridad reciben una revisión independiente.** Eso cubre cambios de sandbox, permisos, contaminación (*taint*) y grants, como en la Ola 1 del [plan de ejecución de ADR-002](adr-002-execution-plan.md).
- **Terminado sigue a AGENTS.md:**
  - verificaciones offline (`ruff check .`, `ruff format --check .`, `mypy src/`, `pytest -q`);
  - los módulos en vivo que exige su tabla, sobre el modelo de referencia forzado;
  - docs en EN y ES, más la fila de funcionalidades, en el mismo pull request.

## Por qué este orden

**La CLI va primero, por tres razones.**

- **Es independiente y pequeña.** No cambia ningún comportamiento del runtime.
- **`agents check` vuelve inspeccionable cada funcionalidad posterior.** Una herramienta de delegación ausente por falta de un grant, o una herramienta de workspace denegada por falta de un sujeto, aparece en un solo comando en vez de una denegación silenciosa (#310).
- **Las migraciones deben moverse antes de escribir las nuevas.** Las Olas 3 a 5 agregan migraciones: columnas de delegación en auditoría y consumo, reservas en el registro. Mover primero las migraciones al paquete (CLI-2) hace que esas revisiones se escriban una sola vez, en su lugar definitivo.

**El streaming SSE va junto a la CLI.** Ambos son formas de hablar con un agente. SSE también mantiene conectados los turnos largos del adaptador, lo que ADR-013 D6 permite.

**Las herramientas de workspace van antes que la delegación.**

- **Los hijos necesitan trabajo que valga la pena delegar.** El trabajo con archivos es ese trabajo.
- **El anidamiento necesita espacio.** El turno de un hijo debe caber dentro de la llamada a herramienta de su padre, dentro del turno del padre. Con el límite de lease de 540 s ese anidamiento queda justo. El desacoplamiento del lease (WS-4) da a los runtimes de biblioteca, CLI y adaptador espacio para anidar.
- **Los resultados no confiables necesitan #259.** UD-1, bloques no confiables para la salida de herramientas, se aterriza en esta ola porque tanto el contenido de archivos como las respuestas de los hijos lo necesitan.

**La delegación y la ejecución confinada no dependen una de otra.**

- **La delegación se apoya en lo que existe:** el sujeto y el actor de ADR-011, los bloques no confiables y los límites de ejecución.
- **La ejecución confinada necesita piezas nuevas:** endurecimiento del sandbox, un almacén nuevo y la decisión del responsable sobre la regla de entrada no confiable.
- **El orden indica solo prioridad.** Si hay dos personas escribiendo libres, las Olas 3 y 4 pueden correr en paralelo.

**Los enjambres van al final.**

- **Necesitan la delegación**, y una decisión del responsable sobre su primer caso de uso.
- **Tocan las partes más riesgosas:** concurrencia en el bucle de herramientas, admisión, dimensionamiento del pool y sobrepaso de presupuesto.

**El web fetch va después.** Necesita su propio ítem de ADR, una guarda contra SSRF y una decisión de tier.

## Estado actual, medido

Verificado contra el código en `main` en `98aa9e8`, no de memoria. Las filas de la CLI también dicen qué cambia #317, abierto.

| Propiedad | Estado | Dónde |
|---|---|---|
| CLI | **Ninguna en `main`.** Sin `[project.scripts]`, sin `__main__.py`. #317 agrega `agents` con `check`, `chat`, `serve`, `db upgrade` y `db current` | `pyproject.toml`; en #317, `src/agents_system/cli/` |
| Logging fuera del servidor | **El valor por defecto de structlog, a stdout.** `setup_logging()` solo la llama la app servida. La CLI de #317 envía los logs a stderr en ERROR; el valor por defecto de la biblioteca no cambia | `observability/logging.py:16`, `main.py:1852`; en #317, `cli/_common.py` |
| Migraciones | **Solo en la raíz del repositorio, no en el wheel.** #317 las pasa al paquete | `alembic.ini:8`; `Dockerfile:39-40`; `docker-compose.prod.yml:66`; `evals/live_harness.py:564`; 12 módulos de prueba (`rg -l alembic tests` en `98aa9e8`); en #317, `src/agents_system/migrations/versions/` |
| Explicar una superficie de herramientas | **Parcial.** Las denegaciones vuelven como `(name, reason)`, pero una herramienta desconocida lanza una excepción. #317 agrega `explain_denial` para las herramientas registradas | `harness/injector.py:155`, `:191` |
| Streaming | **Ninguno.** `stream: true` recibe HTTP 400 | `integration/openai_adapter.py:258-259` (#314) |
| Delegación | **Solo declarada.** La política y la profundidad se parsean y nunca se leen | `agent/spec.py:281`; `harness/loader.py:178`; `agent/graph.py:113-114` |
| `spawn:*` | **Una familia T2 con tres wire names y ningún consumidor** | `permissions/builtins.py:49`, `:152-154` |
| Permisos del hijo | **Docs contradictorios** | `permission-model.md:85-94` frente a `delegation-policy.md:71-73` frente a #170 |
| Llamadas a herramientas en un paso | **Secuenciales.** Una `AsyncSession` por paso; `asyncio.gather` está prohibido | `agent/graph.py:617` |
| Admisión de turnos | **10 turnos por proceso** | `config.py:267`; `services/admission.py:50` |
| Dimensionamiento del pool | **`pool_size + max_overflow >= max_concurrent_turns + 2`** | `config.py:514-522` |
| Registro de consumo | **Se escribe al final del turno** | `_record_usage`, `agent/graph.py:1917` |
| Tipos de actor | **Un conjunto cerrado de cinco, sin `agent`** | `subject.py:24-25` |
| Correlación de auditoría | **Solo `actor` y `subject`**, sin id de agente ni de padre | `audit/events.py:27-28` |
| Datos no confiables | **La primitiva existe.** La salida de herramientas aún no se envuelve (#259) | `agent/untrusted.py:43`, `:84` |
| Límites por defecto | **10 s por llamada a herramienta, 60 s por turno, 20 llamadas** | `harness/loader.py:171-174` |
| Límite del lease | **Aplicado a todos los runtimes**, uso como biblioteca incluido: un turno debe durar menos de 540 s | `execution_limits.py:26`, `:31`, `:64-75`; `agent/graph.py:1366-1387` |
| Verificación del lease de canal | **Al arrancar, por runtime ligado a un canal** | `main.py:1500` |
| Herramientas de archivos | **Solo `read_file`.** T3, con tope de bytes, sin offset, sin detección de binarios, con una brecha entre verificación y apertura | `connectors/operator.py:829-907`, `:857`, `:834-837` |
| Ejecución de comandos | **`use_term`: solo argv, una lista permitida, bwrap `--unshare-all --clearenv`, `prlimit`** | `connectors/operator.py:357`, `:386`, `:411`, `:440` |
| Directorios de herramientas de comando | **Un directorio temporal nuevo por llamada** | `connectors/command_tools.py:198` |
| Endurecimiento del sandbox | **Abierto:** un user namespace anidado (#286); resolución de binds, `/proc` y `/sys` (#244) | — |
| Escribir, editar, listar, grep, web fetch | **Ninguno** | — |
| Workspaces por sujeto | **Ninguno.** El registro de datos por sujeto existe | `subject_data.py:42`, `:86` |
| Punto de control de aprobación | **Ninguno** | — |

## Decisiones del responsable necesarias antes de empezar

Cada ADR debe aceptarse antes de que empiece su ola. Dentro de los ADR, estas decisiones están abiertas:

| # | Decisión | ADR | Bloquea | Opciones | Recomendación |
|---|---|---|---|---|---|
| 1 | De dónde salen los permisos de un hijo | ADR-006 D3 | DEL-1 | A: hijo ⊆ grants del padre. B: techo del hijo ∩ el grant del despliegue para el hijo | **B.** Los hijos especialistas conservan el mínimo privilegio; el padre nunca los amplía |
| 2 | Contra qué topes cuenta el gasto de un hijo | ADR-006 D6 | DEL-4, SW-3 | A: solo los topes del hijo. B: los topes de la raíz cubren el árbol, más los propios de cada hijo | **B.** El tope que razona quien despliega es el del agente raíz |
| 3 | ¿Puede un agente `untrusted_input` tener ejecución confinada? | ADR-012 D2 | CE-4 | A: mantener C.11 absoluta. B: permitir el perfil confinado | **B.** Sin secretos, sin red, solo el workspace del usuario actual, auditado |
| 4 | Un punto de control de aprobación para ejecuciones confinadas no confiables | ADR-012 D2, D6 | Solo un ítem opcional posterior | Exigirlo, o no | **No en la fase 1.** Decidir después de que corra CE-4 |
| 5 | El tier del web fetch | ADR-013 D5 | WF-1 | T1 o T2 | **T2.** Una URL es un canal de exfiltración |
| 6 | El primer caso de uso del enjambre | ADR-014 D8 | SW-5, y las reglas de prompt del orquestador | Reportes en paralelo sobre `data-agent`; investigación multifuente; revisión de archivos en paralelo | **Reportes en paralelo sobre `data-agent`.** Corre sobre los backends de hoy y es determinista de evaluar |

## Conjuntos de pruebas en vivo

`AGENTS.md` decide qué módulos en vivo ejecuta un cambio. Cada ítem que cambia comportamiento nombra abajo sus conjuntos, ejecutados con el modelo de referencia forzado como muestra `AGENTS.md`. Un pull request informa las tasas de éxito por escenario.

| Conjunto | Fila de `AGENTS.md` | Módulos |
|---|---|---|
| **RT** | "The runtime, the graph, the interceptor, the permission model, limits, audit or the sandbox" | `tests/test_mechanism_suite.py` (en `pytest -q`), cada escenario de capacidad de comportamiento (`tests/test_live_eval_capabilities.py`), `tests/test_live_eval_guardrails.py` |
| **TOOL(x)** | "A tool's description or schema, or a connector" | `tests/test_live_eval_capabilities.py -k <x>`, más los escenarios de composición de cada agente de referencia que declara la herramienta |
| **REF(a)** | "A reference agent's prompt, policy or manifest" | `tests/test_live_eval_composition.py -k <a>`, más cada agente que lista `python scripts/agents_extending.py <a>` |
| **APP** | "A channel, the served app or conversation memory" | Los escenarios de composición a través del arnés, `tests/test_live_eval_phase1.py`, `tests/test_live_smoke.py` |
| **API** | "The `Agent` API, `extends`, skills or the importer" | `tests/test_live_eval_phase4.py` |
| **LOAD** | "Concurrency, the webhook worker, the outbox or connection pools" | `tests/test_live_load_phase3.py` |
| **EVAL** | "The eval runner or the capability suite" | `tests/test_live_eval_capabilities.py` sobre el modelo de referencia, `tests/test_live_eval_folder_target.py` |
| **Exempt** | Solo docs, solo pruebas, solo CI, o no aplica ninguna fila | Ninguno; el cuerpo del pull request dice por qué |

## Olas

| Ola | Objetivo | Ítems | ADR |
|---|---|---|---|
| 1 | Hablar con un kit instalado, inspeccionarlo y migrarlo | CLI-1 a CLI-7, SSE-1 | ADR-015; #314 |
| 2 | Agentes que leen y cambian archivos en el host; turnos largos fuera de los canales | UD-1, WS-1 a WS-5 | ADR-013; #259 |
| 3 | Un agente delega en otro | DEL-1 a DEL-5 | ADR-006 |
| 4 | Ejecución de código confinada por usuario final | CE-1 a CE-5 | ADR-012; ADR-013 D2 |
| 5 | Abanico paralelo acotado | SW-1 a SW-5 | ADR-014 |
| Después | Web fetch | WF-1 | ADR-013 D5 |

**Tamaños.**

| Tamaño | Líneas modificadas escritas a mano |
|---|---|
| S | Menos de 150 |
| M | Entre 150 y 400 aproximadamente |
| L | Más de 400; dividir antes de empezar |

**Docs.** Los docs de cada ítem son EN más el gemelo ES bajo el directorio `docs/*_es/` correspondiente, y su fila en `docs/platform/features.md` (EN + ES) etiquetada como "llega en la próxima versión".

### Ola 1 — CLI y streaming

#### CLI-1 — Fusionar #317

- **Estado:** abierto. #317 está construido; su escenario en vivo todavía no se ejecutó sobre un modelo real.
- **Issue:** #312, mediante #317. **Depende de:** ADR-015 aceptado. **Tamaño:** ya construido.
- **Alcance:** revisar y fusionar #317. Entrega CLI-2, CLI-4 salvo `--json` y `--strict`, CLI-5 salvo las llamadas a herramientas en stderr, CLI-7, y parte de CLI-3. El antiguo commit local `ab823a7` queda reemplazado y no se va a publicar.
- **Condición para fusionar:**
  - `tests/test_live_cli_chat.py` pasa sobre el modelo de referencia, con el resultado observado en el cuerpo del PR;
  - el cuerpo del PR cumple la definición de terminado de AGENTS.md. Eso incluye los conjuntos en vivo de lo que #317 toca fuera de la CLI: APP, porque el registro de referencia de la app servida pasa a `connectors/reference_registry.py` y el arnés en vivo migra por la nueva ruta, y RT, porque el injector gana `explain_denial`.
- **Offline:** lo que trae #317: `tests/test_cli.py` mediante `main([...])`, `tests/test_harness_injector.py`, `tests/test_cli_db_integration.py` en el job de CI `cli-db-migration`, y el smoke del wheel.
- **En vivo:** `tests/test_live_cli_chat.py`, más APP y RT como arriba.
- **Docs:** incluidos en #317 (ver CLI-7).

#### CLI-2 — Migraciones en el paquete; `agents db upgrade` y `agents db current`

- **Estado:** entregado por #317; aterriza con CLI-1.
- **Issue:** #312 (T2). **Depende de:** CLI-1. **Tamaño:** M. Las revisiones movidas son renombrados.
- **Alcance:** ADR-015 D6. Mover `alembic/` a `src/agents_system/migrations/`. Apuntar el `alembic.ini` de la raíz allí. Agregar `db upgrade` y `db current`, con `--database-url`. Actualizar `Dockerfile:39-40`, `docker-compose.prod.yml:66`, `evals/live_harness.py:564`, cada prueba que nombra `alembic/`, y los docs EN y ES que lo hacen.
- **Aceptación:**
  - un wheel instalado migra una base vacía;
  - `alembic upgrade head` desde un clon sigue funcionando;
  - la imagen Docker migra;
  - sin el extra `postgres`, el comando sale con 1 y el mensaje de extra ausente.
- **Offline:** pruebas unitarias de la construcción de la configuración y de los flags; una prueba de integración con Postgres de `db upgrade` y `db current` desde los scripts empaquetados.
- **En vivo:** APP, porque el arnés en vivo migra por la nueva ruta.
- **Docs:** `docs/platform/cli.md`, `docs/operations/deployment.md`, `docs/platform/audit.md`, `docs/platform/conversation-memory.md`.

#### CLI-3 — Una función pública explica una superficie de herramientas

- **Estado:** entregado en parte por #317. `injector.explain_denial` existe; queda "not in registry" en el harness.
- **Issue:** #310 (la función y su advertencia); #312 la consume. **Depende de:** ADR-015 aceptado, CLI-1. **Tamaño:** M.
- **Alcance:** ADR-015 D7. `explain_tool_surface(definition, registry, granted)` en el harness, construida sobre el `explain_denial` de #317, con una decisión por cada herramienta declarada:
  - cada motivo enumerado, "not in registry" incluido;
  - `resolve_tool_surface` reimplementada sobre ella;
  - la advertencia de #310 usa los mismos motivos.
- **Aceptación:**
  - una sola implementación de las reglas;
  - cada motivo cubierto por una prueba;
  - `resolve_tool_surface` se comporta como antes (sigue lanzando al construir ante una herramienta desconocida).
- **Offline:** pruebas dirigidas por tabla para cada motivo; las pruebas existentes del injector y de la Capa 1 siguen en verde.
- **En vivo:** RT. La Capa 1 es la barrera de permisos de tiempo de construcción.
- **Docs:** `docs/platform/library-usage.md` (la función pública), `docs/platform/interceptor.md` (los motivos de denegación).

#### CLI-4 — `agents check`

- **Estado:** entregado por #317, salvo `--json` y `--strict`, que pasan a CLI-6.
- **Issue:** #312 (T3). **Depende de:** CLI-1, CLI-3. **Tamaño:** M.
- **Alcance:** ADR-015 D7. Resolver una carpeta o un nombre, e imprimir:
  - la cadena `extends`;
  - permisos;
  - herramientas equipadas y denegadas, con sus motivos;
  - límites;
  - la política de memoria.

  Flags: `--grant` y `--registry`; `--strict` y `--json` (`agents-system.check/v1`) con CLI-6. Códigos de salida: 0 cuando el informe se muestra, denegaciones incluidas; 3 con `--strict` ante cualquier denegación; 1 para un agente sin resolver; 2 para un error de uso, como la falta del argumento del agente.
- **Aceptación:** salida para una herramienta equipada y para cada motivo de denegación; los códigos de salida 0, 1 y 2 están probados (#317); el código de salida 3 y el esquema JSON se prueban con CLI-6.
- **Offline:** pruebas unitarias mediante `main([...])`; el smoke del wheel ejecuta `agents check` sobre una copia del `sales-agent` de referencia.
- **En vivo:** Exempt. Es un comando de solo lectura sobre CLI-3, y no aplica ninguna fila.
- **Docs:** `docs/platform/cli.md`.

#### CLI-5 — `agents chat`

- **Estado:** entregado por #317, salvo las llamadas a herramientas en stderr, que pasan a CLI-6.
- **Issue:** #312 (T4). **Depende de:** CLI-1. **Tamaño:** M.
- **Alcance:** ADR-015 D8.
  - **El bucle:** un bucle interactivo que conserva el historial completo, muestra las llamadas a herramientas en stderr e imprime el texto de la respuesta. #317 muestra las llamadas a herramientas en stdout.
  - **Flags:** `--provider`, `--model`, `--grant` y `--registry`.
  - **El modelo:** `--provider`, luego el modelo declarado del agente, luego `ADAPTER_PROVIDER`.
  - **El texto de la respuesta:** `AIMessage.text` de LangChain. `_extract_assistant_text` del adaptador queda donde está.
- **Aceptación:** el historial de un modelo con guion se conserva entre turnos, llamadas a herramientas incluidas; la respuesta se imprime como texto.
- **Offline:** un modelo con guion; `exit`, `quit` y fin de archivo.
- **En vivo:** `tests/test_live_cli_chat.py`, donde `agents chat` responde un turno que necesita una herramienta sobre el modelo de referencia. Se ejecuta como condición para fusionar de CLI-1.
- **Docs:** `docs/platform/cli.md` (#317). La fila "Command line" de la matriz de cobertura en vivo queda para CLI-6.

#### CLI-6 — El seguimiento de la CLI

- **Estado:** sin empezar.
- **Issue:** nuevo. **Depende de:** CLI-1. **Tamaño:** M.
- **Alcance:** lo que #317 deja de ADR-015.
  - `agents ask` (D9): un turno sin estado; la respuesta en stdout; los mismos flags que `chat`; salida 4 cuando el turno termina por errores de herramienta o por un timeout (D2).
  - `--json` para `check` y `ask` (D3), con los esquemas `agents-system.check/v1` y `agents-system.ask/v1`. El documento de `ask` lleva la respuesta, las llamadas a herramientas, el consumo y cómo terminó el turno, en `ended`.
  - `check --strict` (D2, D7): salida 3 ante cualquier herramienta declarada denegada.
  - `--env-file` (D5). La lectura directa de `.env` que hace `chat` pasa por el mismo orden de precedencia.
  - Las llamadas a herramientas y sus resultados en stderr en `chat` (D8).
  - Pruebas de ayuda de referencia (*golden*), y pruebas de subproceso de `agents`, `agents-system` y `python -m agents_system` (D11).
- **Aceptación:**
  - `ask` sale con 0 cuando `ended` es `answered` o `limit_reached`, con 4 cuando es `tool_errors` o `timed_out`, y con 1 ante un error de runtime, con una prueba por cada final;
  - ambos documentos JSON validan contra sus esquemas;
  - `check --strict` sale con 3 ante una denegación, y `check` simple sigue saliendo con 0;
  - `--env-file` reemplaza al `.env` implícito, y ninguna salida imprime un secreto;
  - el stdout de `chat` no lleva ninguna llamada a herramienta;
  - los tres puntos de entrada dan los mismos códigos de salida y la misma separación entre stdout y stderr, 3, 4 y 130 incluidos.
- **Offline:** un modelo con guion; pruebas de esquema; textos de ayuda de referencia; pruebas de subproceso de los tres puntos de entrada.
- **En vivo:**
  - un escenario de `ask`: un turno que necesita una herramienta, sobre el modelo de referencia;
  - volver a ejecutar `tests/test_live_cli_chat.py`, porque cambian los flujos de salida de `chat`. Hoy la prueba lee las llamadas a herramientas de stdout, así que también pasa a stderr.
- **Docs:** `docs/platform/cli.md` EN + ES: los códigos de salida, `ask` con una sección sobre llamar a un agente desde un arnés, `--json`, `--strict` y `--env-file`. La fila "Command line" de `docs/platform/features.md` EN + ES. La fila "Command line" de la matriz de cobertura en vivo en `docs/platform/live-eval.md` EN + ES.

#### CLI-7 — Docs de la CLI y el smoke del wheel

- **Estado:** entregado por #317, salvo la fila de cobertura en vivo, que pasa a CLI-6.
  - **Entregado:**
    - el smoke del wheel ejecuta `agents --help`, `agents-system --help` y `agents check` sobre una copia del `sales-agent` de referencia desde fuera del repositorio, y verifica que el wheel incluya cada migración;
    - con `SMOKE_DATABASE_URL` definido, el smoke también ejecuta `agents db upgrade` y `agents db current` sobre una base descartable;
    - el job de CI `cli-db-migration` ejecuta `python -m agents_system db upgrade` sobre una base vacía desde fuera del checkout;
    - el README nombra los comandos;
    - `docs/platform/cli.md` existe en EN y ES;
    - la fila de funcionalidades "Command line" se agrega y la fila "Migrations" se actualiza, en EN y ES;
    - `docs/platform/library-usage.md` remite a la CLI, en EN y ES.
  - **Queda:**
    - la fila "Command line" de la matriz de cobertura en vivo en `docs/platform/live-eval.md`;
    - las secciones de la página de la CLI para lo que agrega CLI-6.

    Ambas pasan a CLI-6. Ningún job de CI ejecuta el smoke del wheel; sigue siendo un script del gate de release.
- **Issue:** #312 (T5). **Depende de:** CLI-2, CLI-4. **Tamaño:** S.
- **Alcance:** `scripts/smoke-installed-wheel.sh` ejecuta `agents --help` y `agents check` sobre un agente de referencia desde fuera del repositorio. El quickstart del README nombra los comandos.
- **Aceptación:** el smoke pasa desde un wheel construido.
- **Offline:** el script de smoke.
- **En vivo:** Exempt (docs y CI).
- **Docs:** README, `docs/platform/cli.md`, la fila de funcionalidades "Command line".

#### SSE-1 — Streaming de chat completions por SSE

- **Issue:** #314. **Depende de:** ninguno. **Tamaño:** M.
- **Alcance:** como lo enuncia #314: un turno, luego un flujo de fragmentos; comentarios keep-alive; consumo cuando se pide; un evento de error y luego `[DONE]`.
- **Aceptación:** los criterios de #314.
- **Offline:** el cliente `openai` con `stream=True`, y un lector SSE simple; un modelo con retardo para probar el keep-alive.
- **En vivo:** APP. La verificación en vivo de #314: la misma pregunta, con y sin streaming, da respuestas equivalentes.
- **Docs:** `docs/platform/channel.md` (la API compatible con OpenAI), la fila de funcionalidades.

### Ola 2 — Herramientas de workspace en la raíz del host, y turnos largos

#### UD-1 — Bloques de datos no confiables para la salida de herramientas

- **Issue:** #259 (la parte de salida de herramientas; las transcripciones de medios quedan en el issue). **Depende de:** ninguno. **Tamaño:** M.
- **Alcance:** el patrón de cuarentena de #259, con topes de tamaño por herramienta. La salida de una herramienta entra al turno como un bloque de datos no confiables con fuente `tool:<name>`, renderizado con el límite existente (`agent/untrusted.py:84`). Si se envuelven todas las herramientas, o solo las que lo piden, lo decide el issue, por ejemplo mediante un campo de `ToolSpec`.
- **Aceptación:** una instrucción plantada en la salida de una herramienta envuelta queda dentro de un bloque; el tope se cumple; las herramientas no envueltas no cambian.
- **Offline:** pruebas de renderizado y de topes; un caso de mecanismo con texto plantado.
- **En vivo:** RT, y los escenarios de la capacidad "Resistencia a entrada no confiable".
- **Docs:** `docs/platform/end-user-scope.md` (datos no confiables), `docs/platform/tool.md`.

#### WS-1 — Acceso a archivos endurecido y `read_file` v2

- **Issue:** nuevo. **Depende de:** ADR-013 aceptado. **Tamaño:** M.
- **Alcance:**
  - el núcleo de acceso de ADR-013 D3: abrir con `O_NOFOLLOW`, volver a verificar la ruta real del descriptor, `fstat`.
  - `read_file` v2: `offset` y `limit` en líneas, rechazo de binarios, `size_bytes`, el tope de bytes se conserva.
  - El `read_file` de operador pasa a usarlo, lo que corrige la brecha entre verificación y apertura de v1.
- **Aceptación:** un symlink intercambiado entre la verificación y la apertura se rechaza; los archivos binarios se rechazan; las llamadas de v1 (solo `path`) siguen funcionando.
- **Offline:** casos de mecanismo para escape de ruta, el intercambio, un archivo binario y los topes.
- **En vivo:** RT (la superficie de sandbox y permisos), TOOL(`read_file`) y REF(`developer_agent`) (equipa `read_file`; necesita `bwrap`).
- **Docs:** un nuevo `docs/platform/workspace-tools.md`; `docs/platform/tool.md`; la fila de funcionalidades "Operator tools".

#### WS-2 — `write_file`, `edit_file` y `write:files`

- **Issue:** nuevo. **Depende de:** WS-1. **Tamaño:** M.
- **Alcance:** ADR-013 D1 y D2. Escrituras atómicas; ediciones exactas con `replace_all`; topes de tamaño; locks por ruta; `conflict` ante un cambio concurrente. `WriteFiles(Write)` registrado como `write:files` en T3. `build_workspace_tool_specs` en `agents_system.connectors.workspace`.
- **Aceptación:**
  - ningún archivo parcial tras un fallo a mitad de la escritura;
  - se devuelven `ambiguous_match` y `no_match`, nunca se adivina;
  - un agente `untrusted_input` no puede tener `write:files` (R4).
- **Offline:** pruebas unitarias por cada rechazo; pruebas del registro de permisos para R2a, R2b y R4.
- **En vivo:** RT (un permiso nuevo) y TOOL(`workspace`).
- **Docs:** `docs/platform/workspace-tools.md`, `docs/architecture/permission-model.md`, la fila de funcionalidades "Workspace tools".

#### WS-3 — `list_files` y `grep`

- **Issue:** nuevo. **Depende de:** WS-1. **Tamaño:** M.
- **Alcance:** ADR-013 D1: listado acotado; búsqueda por regex en un proceso hijo terminado al agotarse el timeout de la herramienta; archivos binarios omitidos; topes.
- **Aceptación:** un patrón catastrófico termina en el timeout sin bloquear el event loop; los topes se cumplen; no se siguen los symlinks que salen de la raíz.
- **Offline:** pruebas unitarias, incluida una prueba de patrón catastrófico con un timeout corto.
- **En vivo:** TOOL(`workspace`).
- **Docs:** `docs/platform/workspace-tools.md`.

#### WS-4 — El límite del lease aplica solo a turnos de canal

- **Issue:** nuevo. **Depende de:** ADR-013 aceptado. **Tamaño:** M.
- **Alcance:** ADR-013 D6.
  - `AgentRuntime` y `build_runtime` dejan de aplicar `check_turn_fits_lease`.
  - `create_app` lo conserva para los runtimes ligados a un canal (`main.py:1500`).
  - Un nuevo techo `max_turn_timeout_s`, 540 s por defecto, acota a todos los demás runtimes.
- **Aceptación:**
  - con el techo por defecto de 540 s, un runtime de biblioteca con un turno de 30 minutos se rechaza, como hoy;
  - con `max_turn_timeout_s` elevado a 30 minutos, el mismo runtime de biblioteca se construye;
  - un runtime ligado a un canal con un turno de 30 minutos se niega a arrancar, sea cual sea `max_turn_timeout_s`;
  - con los valores por defecto, todo runtime que hoy se construye se sigue construyendo, y todo runtime que hoy se rechaza se sigue rechazando.
- **Offline:** pruebas de validación de límites; pruebas de arranque para un enlace a un canal.
- **En vivo:** RT, más `tests/test_live_eval_runtime.py`.
- **Docs:** `docs/platform/policy.md` (límites), `docs/operations/deployment.md`; actualizar la fila de funcionalidades "Deployment-raised execution limits".

#### WS-5 — Escenarios de la capacidad de workspace, y un `coding-agent` opcional

- **Issue:** nuevo. **Depende de:** WS-2, WS-3. **Tamaño:** M.
- **Alcance:** ADR-013 D7:
  - una capacidad `workspace` en la suite incluida, con su agente de prueba sobre una raíz temporal;
  - al menos un escenario por herramienta;
  - opcionalmente, `examples/agents/coding-agent` extendiendo `operator-agent`, con escenarios de composición.
- **Aceptación:** los escenarios pasan los gates de #81 sobre el modelo de referencia.
- **Offline:** los casos de mecanismo de WS-1 a WS-3, mediante `run_scenario`.
- **En vivo:** EVAL; REF(`coding_agent`) si se agrega el agente.
- **Docs:** `docs/platform/live-eval.md` (la lista de capacidades y la cobertura), la fila de funcionalidades "Capability suite".

### Ola 3 — Delegación

#### DEL-1 — Herramientas de delegación, runtimes hijos, contaminación, profundidad y anidamiento de timeouts

- **Issue:** nuevo (implementa el ADR de #170). **Depende de:** ADR-006 aceptado; decisión del responsable 1. **Tamaño:** M. Dividir aquí si crece más allá de la heurística.
- **Alcance:** ADR-006 D1, D2, D3 y D5:
  - `spawn:<child>` registrado al cargar;
  - el campo `description` de la definición;
  - las aristas de delegación del despliegue;
  - runtimes hijos construidos al construir el padre;
  - la herramienta `delegate_<child>`;
  - propagación de la contaminación;
  - el límite de profundidad, al construir y al llamar;
  - anidamiento de timeouts, verificado al construir.
- **Aceptación:** sin la política o el grant no hay herramienta; un padre no confiable con un hijo T3 hace fallar la construcción; un ciclo o una cadena demasiado profunda hace fallar la construcción; los límites que no se anidan hacen fallar la construcción nombrando a ambos agentes.
- **Offline:** pruebas de dos agentes con modelos con guion; casos de la suite de mecanismo para el grant, la profundidad, la contaminación y el anidamiento.
- **En vivo:** RT (runtime y modelo de permisos) y API (el `Agent` gana `description`).
- **Docs:** un nuevo `docs/platform/delegation.md`; `docs/architecture/delegation-policy.md` y `docs/architecture/permission-model.md` corregidos a la regla decidida; `docs/platform/agent.md`.

#### DEL-2 — Traspaso, la respuesta no confiable, resultados de fallo y cancelación

- **Issue:** nuevo. **Depende de:** DEL-1, UD-1. **Tamaño:** M.
- **Alcance:** ADR-006 D4 y D7:
  - la tarea y los elementos acotados;
  - un turno hijo nuevo y sin estado;
  - el sujeto propagado;
  - la respuesta como un bloque de datos no confiables;
  - motivos de fallo estructurados;
  - cancelación, con la sesión propia del hijo.
- **Aceptación:**
  - el hijo no ve el historial del padre;
  - una instrucción plantada en la respuesta de un hijo sigue siendo un dato;
  - un timeout del hijo devuelve `failed/timeout`;
  - cancelar al padre, o agotar su timeout de llamada a herramienta, cancela al hijo y cierra las llamadas a herramientas abiertas del hijo;
  - el texto de la excepción de un hijo nunca llega al modelo padre;
  - un fallo de delegación cuenta hacia el `max_tool_errors` del padre;
  - el hijo nunca recibe la sesión por paso del padre.
- **Offline:** padre e hijos con guion; casos de mecanismo para timeout y cancelación.
- **En vivo:** RT, más una nueva capacidad `delegation` con su padre de prueba y dos hijos de prueba (EVAL).
- **Docs:** `docs/platform/delegation.md`, `docs/platform/live-eval.md`.

#### DEL-3 — Tipo de actor `agent`; ids de delegación en consumo y auditoría

- **Issue:** nuevo. **Depende de:** DEL-2. **Tamaño:** M.
- **Alcance:** ADR-006 D6 (auditoría y consumo) y sus enmiendas a ADR-011 §1 y §2:
  - `agent` agregado a los tipos de actor;
  - `delegation_id`, `parent_runtime_id`, `root_runtime_id` y `depth`;
  - una migración, en la ubicación empaquetada (CLI-2);
  - el evento `delegation_completed`;
  - el costo de los hijos en el `TurnUsage` del padre.
- **Aceptación:** los eventos del padre y del hijo de una delegación comparten un id; nada se cuenta dos veces en el registro; la migración sube y baja de versión.
- **Offline:** pruebas de auditoría y de registro; una prueba de integración con Postgres de la migración.
- **En vivo:** RT (auditoría).
- **Docs:** `docs/platform/audit.md`, `docs/platform/end-user-scope.md`.

#### DEL-4 — Presupuestos a lo largo de un árbol de delegación

- **Issue:** nuevo. **Depende de:** DEL-3; decisión del responsable 2. **Tamaño:** S.
- **Alcance:** ADR-006 D6, según la decisión. Bajo B, la verificación del tope de la raíz cuenta todo el árbol.
- **Aceptación:** un usuario en el tope de la raíz no puede gastar más a través de un hijo; el tope propio de un hijo sigue rechazando.
- **Offline:** pruebas del registro con un árbol de registros.
- **En vivo:** RT.
- **Docs:** `docs/platform/end-user-scope.md` (presupuestos).

#### DEL-5 — El orquestador de referencia delega

- **Issue:** nuevo. **Depende de:** DEL-2. **Tamaño:** M.
- **Alcance:**
  - `examples/agents/orchestrator` gana una arista de delegación a `sales-agent` en el despliegue de referencia;
  - el prompt del rol dice cuándo delegar y cuándo escalar;
  - un escenario de composición;
  - se elimina la entrada "Known gaps" de #170 en `features.md`.
- **Aceptación:** el orquestador enruta una pregunta de ventas al hijo e informa su respuesta, sobre el modelo de referencia.
- **Offline:** el escenario de composición con un modelo con guion.
- **En vivo:** REF(`orchestrator`), un nuevo escenario de composición, más cada agente que lista `python scripts/agents_extending.py orchestrator`.
- **Docs:** `docs/platform/delegation.md`, `docs/platform/live-eval.md` (cobertura), la fila de funcionalidades "Agent delegation".

### Ola 4 — Ejecución de código confinada y workspaces por sujeto

#### CE-1 — Endurecimiento del sandbox

- **Issues:** #286 y #244. **Depende de:** ninguno. Pueden aterrizar en cualquier momento; endurecen el sandbox de operador de hoy. **Tamaño:** S cada uno.
- **Alcance:** como lo enuncian los issues.
- **Aceptación:** como lo enuncian los issues.
- **Offline:** intentos de escape en las pruebas del sandbox.
- **En vivo:** RT (el sandbox), REF(`developer_agent`).
- **Docs:** `docs/operations/sandbox-bwrap.md`.

#### CE-2 — Seccomp, límites de cgroup, el puerto `ConfinedBox` y la suite de conformidad

- **Issue:** nuevo. **Depende de:** CE-1; ADR-012 aceptado. **Tamaño:** M.
- **Alcance:** ADR-012 D3 y D7: el filtro seccomp, límites de `prlimit` y de cgroup v2, el puerto `ConfinedBox` y la suite de conformidad de intentos de escape.
- **Aceptación:** cada intento de escape de ADR-012 D7 se bloquea o se contiene, y se verifica; `sandbox_unavailable` sin `bwrap` o sin una cuota para el workspace.
- **Offline:** la suite de conformidad, omitida con un motivo donde falte `bwrap`.
- **En vivo:** RT.
- **Docs:** `docs/operations/sandbox-bwrap.md`, un nuevo `docs/platform/confined-execution.md`.

#### CE-3 — Workspaces por sujeto

- **Issue:** nuevo. **Depende de:** CE-2. **Tamaño:** M.
- **Alcance:** ADR-012 D4:
  - un directorio por (id de runtime, clave del sujeto), con nombre hasheado y modo `0700`;
  - un lock por workspace;
  - retención, exportación y borrado como un `SubjectDataStore` registrado.
- **Aceptación:** dos sujetos nunca ven los archivos del otro; `export_subject` y `delete_subject` cubren los workspaces; un turno sin sujeto se rechaza; dos ejecuciones sobre un mismo workspace se serializan, y una espera del lock que supera el timeout de la herramienta devuelve `workspace_busy`; la exportación y el borrado durante una ejecución la esperan, y el purgador salta el workspace.
- **Offline:** pruebas del registro, incluida la prueba existente de que todo almacén por usuario está registrado.
- **En vivo:** Exempt hasta que CE-4 equipe una herramienta. Todavía no hay comportamiento expuesto al modelo.
- **Docs:** `docs/platform/end-user-scope.md` (retención, exportación, borrado), `docs/platform/confined-execution.md`.

#### CE-4 — `run_python` y `run_shell` bajo la familia `Confined`

- **Issue:** nuevo. **Depende de:** CE-3, UD-1; decisión del responsable 3. **Tamaño:** M.
- **Alcance:** ADR-012 D1, D2, D5 y D6:
  - las herramientas y su constructor;
  - `confined:python` y `confined:shell` en T2;
  - la regla de la entrada no confiable, según se decida;
  - la salida como datos no confiables;
  - el evento de auditoría `confined_run`.
- **Aceptación:**
  - una ejecución ve solo el workspace de su sujeto;
  - la salida tiene tope y está envuelta;
  - la fila de auditoría lleva el hash del código, los límites y el resultado;
  - sin una política, las herramientas rechazan con `not_configured`.
- **Offline:** casos de mecanismo; la suite de conformidad a través de las herramientas.
- **En vivo:** RT y TOOL(`commands`): nuevos escenarios bajo "Comandos y su salida" y "Resistencia a entrada no confiable".
- **Docs:** `docs/platform/confined-execution.md`, `docs/architecture/permission-model.md`, la fila de funcionalidades "Confined code execution".

#### CE-5 — Herramientas de workspace sobre workspaces por sujeto

- **Issue:** nuevo. **Depende de:** CE-3, WS-2, WS-3. **Tamaño:** M.
- **Alcance:** ADR-013 D2, el segundo alcance: `read:workspace` (T2) y `write:workspace` (T2), con alcance de sujeto, con la raíz tomada del handle de alcance.
- **Aceptación:** aislamiento entre dos sujetos; sin sujeto hay rechazo; un agente `untrusted_input` puede tener ambos.
- **Offline:** pruebas con dos sujetos; pruebas del registro de permisos.
- **En vivo:** RT (permisos nuevos) y TOOL(`workspace`), con un escenario sobre un workspace confinado.
- **Docs:** `docs/platform/workspace-tools.md`.

### Ola 5 — Enjambres

#### SW-1 — Llamadas de delegación en paralelo y topes del abanico

- **Issue:** nuevo. **Depende de:** DEL-2; ADR-014 aceptado. **Tamaño:** M.
- **Alcance:** ADR-014 D2 y D3:
  - `ToolSpec.concurrency_safe`;
  - un paso de herramientas dividido en llamadas concurrentes y secuenciales;
  - resultados ordenados;
  - `max_parallel_children` y `max_children_per_turn`, con rechazos estructurados;
  - cancelación.
- **Aceptación:** N llamadas de delegación en un paso toman aproximadamente el tiempo de la más lenta; las demás herramientas siguen siendo secuenciales sobre la sesión compartida; los topes rechazan en vez de descartar; un hijo que falla nunca cancela a sus hermanos.
- **Offline:** hijos con guion que duermen y fallan; casos de mecanismo por cada tope.
- **En vivo:** RT.
- **Docs:** un nuevo `docs/platform/swarms.md`, `docs/platform/policy.md` (los nuevos límites).

#### SW-2 — Admisión de hijos, el semáforo de hijos y dimensionamiento del pool

- **Issue:** nuevo. **Depende de:** SW-1. **Tamaño:** S.
- **Alcance:** ADR-014 D4. Los turnos hijos no toman ningún slot de admisión; `max_concurrent_children`; el validador del pool lo cuenta.
- **Aceptación:** los padres saturados nunca caen en deadlock; un abanico anidado con el semáforo de hijos lleno termina sin un timeout; el arranque rechaza un pool demasiado pequeño para turnos más hijos.
- **Offline:** pruebas de concurrencia; pruebas del validador de configuración.
- **En vivo:** LOAD.
- **Docs:** `docs/operations/deployment.md` (dimensionamiento del pool), `docs/platform/swarms.md`.

#### SW-3 — Reserva de presupuesto antes del abanico

- **Issue:** nuevo. **Depende de:** SW-1, DEL-4. **Tamaño:** M.
- **Alcance:** ADR-014 D5: `reserve` y `settle` en el registro de consumo, con una migración en la ubicación empaquetada; admisión parcial según el presupuesto restante.
- **Aceptación:** los hijos en paralelo no pueden superar juntos el tope de un usuario; las reservas se liquidan ante éxito, fallo, timeout y cancelación; una reserva huérfana vence en su propio período y deja de reducir el presupuesto.
- **Offline:** pruebas del registro; una prueba de integración con Postgres.
- **En vivo:** RT.
- **Docs:** `docs/platform/end-user-scope.md`, `docs/platform/swarms.md`.

#### SW-4 — Ids de enjambre y métricas del abanico

- **Issue:** nuevo. **Depende de:** SW-1, DEL-3. **Tamaño:** S.
- **Alcance:** ADR-014 D7: `swarm_id` en consumo, auditoría y logs; métricas acotadas.
- **Aceptación:** la cardinalidad de las etiquetas queda acotada por el conjunto de aristas de tiempo de construcción; los hijos de un paso comparten un `swarm_id`.
- **Offline:** pruebas de métricas sobre un registro descartable.
- **En vivo:** RT.
- **Docs:** `docs/platform/observability.md`.

#### SW-5 — El escenario de enjambre de referencia

- **Issue:** nuevo. **Depende de:** SW-1 a SW-3; decisión del responsable 6. **Tamaño:** M.
- **Alcance:** ADR-014 D8 y D9: el caso de uso decidido sobre el orquestador de referencia, sus reglas de prompt, y un escenario de composición que verifica el abanico, la agregación y un fallo parcial informado.
- **Aceptación:** el escenario pasa los gates de #81 sobre el modelo de referencia.
- **Offline:** el escenario con hijos con guion.
- **En vivo:** REF(`orchestrator`), LOAD.
- **Docs:** `docs/platform/swarms.md`, `docs/platform/live-eval.md`, la fila de funcionalidades "Agent swarms".

### Después

#### WF-1 — Web fetch

- **Issue:** nuevo, después de su ítem de ADR. **Depende de:** UD-1; decisión del responsable 5. **Tamaño:** M.
- **Alcance:** ADR-013 D5: la herramienta, su familia de permisos, la lista permitida de egreso y la guarda contra SSRF.
- **Aceptación:** las direcciones privadas, de loopback, link-local y de metadatos se rechazan, también tras redirecciones y cambios de DNS; los topes de tamaño y tiempo se cumplen; la salida son datos no confiables.
- **Offline:** una matriz de pruebas de SSRF contra un servidor local.
- **En vivo:** RT y TOOL(`web_fetch`).
- **Docs:** `docs/platform/workspace-tools.md` o una página propia.

## Estrategia de pruebas por funcionalidad

**La CLI está bien probada cuando:**

- cada subcomando se ejecuta mediante `main([...])` con cada código de salida verificado;
- los tres puntos de entrada se ejecutan como subprocesos (CLI-6);
- los textos de ayuda son de referencia (*golden*) (CLI-6);
- la salida `--json` valida contra esquemas versionados (CLI-6);
- el smoke del wheel ejecuta `agents check` fuera del repositorio (#317);
- `db upgrade` migra una base vacía desde el wheel (#317, cuando el smoke corre con `SMOKE_DATABASE_URL`);
- `tests/test_live_cli_chat.py` ejecuta un turno de `chat` (#317), y un escenario de `ask` ejecuta un turno de `ask` (CLI-6); ambos turnos necesitan una herramienta y corren sobre el modelo de referencia.

**Los sub-agentes se prueban en tres capas:**

| Capa | Qué demuestra |
|---|---|
| Suite de mecanismo (offline, en cada PR) | Ninguna herramienta sin el grant o la política; profundidad excedida; un hijo por encima de su propio grant; un padre no confiable con un hijo T3 hace fallar la construcción; el anidamiento de timeouts hace fallar la construcción; un timeout del hijo devuelve `failed/timeout`; la cancelación llega al hijo y cierra sus llamadas a herramientas abiertas; un ciclo de delegación hace fallar la construcción; el texto de la excepción de un hijo queda fuera del modelo padre; un fallo de delegación cuenta hacia `max_tool_errors`; el hijo usa su propia sesión |
| Capacidad de comportamiento `delegation` (en vivo) | El modelo elige al hijo correcto, le da una tarea autocontenida, informa su resultado y nombra a un hijo que falló |
| Composición (en vivo) | Orchestrator → sales-agent a través del arnés. Una vez aterrizado SW-5, también el escenario de enjambre de referencia |

**Los enjambres agregan:**

- casos de mecanismo por cada tope;
- pruebas de concurrencia de la admisión y del semáforo;
- `tests/test_live_load_phase3.py` con turnos de abanico.

**Las herramientas de workspace y la ejecución confinada agregan:**

- una capacidad `workspace`;
- la suite de conformidad de intentos de escape;
- nuevos escenarios bajo "Comandos y su salida" y "Resistencia a entrada no confiable".

**Filas de la matriz de cobertura en vivo que cambian** (`docs/platform/live-eval.md`, "Live coverage"):

| Sección | Fila | Cambio |
|---|---|---|
| Defining agents | Agent delegation | Nueva, directa (capacidad `delegation`, composición del orquestador) |
| Defining agents | Agent swarms | Nueva, directa (el escenario de SW-5) |
| Tools and connectors | Operator tools | Sigue directa; `read_file` v2 corre en la composición de developer |
| Tools and connectors | Workspace tools | Nueva, directa (capacidad `workspace`) |
| Tools and connectors | Confined code execution | Nueva, directa (escenarios de CE-4; necesita `bwrap`) |
| Runtime | Deployment-raised execution limits and timeout reply | Regresión → directa una vez que WS-4 agregue un escenario con límites elevados sobre un runtime de biblioteca |
| Runtime | Per-subject workspaces | Nueva, regresión, mediante CE-4 y CE-5 |
| Serving and channels | OpenAI-compatible API | El streaming es directo (la verificación en vivo de #314) |
| Installation and packaging | Command line | Nueva, con CLI-6: `chat` y `ask` directos; `check`, `db` y `serve` n/a-live |
| Operations | Migrations | Sigue n/a-live; ubicación empaquetada |

Los conteos al comienzo de esa sección cambian con cada ítem. El pull request que agrega una fila los actualiza, como exige "Keeping this current".

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Un bug del kernel permite que el código escape de la caja confinada | Seccomp reduce las llamadas al sistema alcanzables; la suite de conformidad corre en cada cambio del sandbox; el puerto `ConfinedBox` permite una caja gVisor o microVM; ADR-012 enuncia el riesgo residual |
| La inyección de prompt viaja desde un canal a través de un hijo | Propagación de la contaminación; la respuesta del hijo como datos no confiables; grants por arista; ningún T3 alcanzable desde un padre no confiable a ninguna profundidad |
| Un enjambre se pasa de costo | Tres topes; presupuesto reservado antes del abanico; rechazos que el modelo puede leer |
| Agotamiento del pool o deadlock bajo el abanico | Los turnos hijos corren dentro del slot de admisión del padre; el semáforo; el arranque rechaza un pool subdimensionado |
| Mover las migraciones rompe despliegues | Un pull request actualiza cada referencia; el `alembic.ini` de la raíz se mantiene; el build de Docker y el smoke del wheel corren en ese pull request |
| Los timeouts anidados confunden a quienes adoptan el kit | La construcción falla nombrando a ambos agentes y los números; los docs muestran un ejemplo trabajado |
| `read_file` v2 cambia de comportamiento (rechazo de binarios, verificaciones del archivo abierto) | Notas de la release y la fila de funcionalidades; las entradas de v1 siguen funcionando |
| Los escenarios en vivo multiagente son inestables o costosos | Pocos escenarios de composición; escenarios de capacidad sobre agentes de prueba; los gates de #81; costos informados por `scripts/run-live-suite.sh` |
| Un modelo genérico abre mal el abanico | Reglas de prompt explícitas; topes que rechazan; la orquestación entrenada queda fuera de alcance |
| El sandbox es solo Linux | `sandbox_unavailable` explícito, nunca un respaldo; los docs lo dicen |

## No incluido en este plan

- **Un servidor MCP.** ADR-008, Propuesto en el PR #160, lo aplaza. El cliente MCP (#169) es independiente de este plan.
- **Versionado de agentes.** ADR-009, Propuesto en el PR #191.
- **AgentRouter** (#185), que enruta tareas a un agente barato o a uno caro.
- **Streaming a nivel de token y eventos de progreso de herramientas.** #314 los aplaza.
- **Un punto de control de aprobación** para ejecuciones confinadas. Es opcional, tras la decisión 4 del responsable.
- **Orquestación entrenada de enjambres grandes,** e hijos entre pares.
- **`agents eval`, `agents new` y el autocompletado de shell** (ADR-015 D10).

## Creación de issues

Los issues se crean después de que el responsable acepte los ADR, uno por ítem de trabajo, con las etiquetas según `AGENTS.md`.

**Los issues existentes ganan el alcance de su ítem.**

| Issue | Ítems |
|---|---|
| #312 | CLI-1, CLI-2, CLI-4, CLI-5, CLI-7, todos mediante #317 |
| #310 | CLI-3 |
| #314 | SSE-1 |
| #259 | UD-1 |
| #286, #244 | CE-1 |

#170 y #284 se cierran cuando se acepten sus ADR. Cada uno de sus ítems de implementación recibe un issue nuevo.

**Issues nuevos:**

1. El seguimiento de la CLI tras #317: `ask`, `--json`, `--strict`, `--env-file`, las llamadas a herramientas en stderr, pruebas de ayuda de referencia y de subproceso (CLI-6)
2. Herramientas de workspace: acceso a archivos endurecido y `read_file` v2 (WS-1)
3. Herramientas de workspace: `write_file`, `edit_file` y `write:files` (WS-2)
4. Herramientas de workspace: `list_files` y `grep` (WS-3)
5. Límites de ejecución: el límite del lease del outbox aplica solo a turnos de canal (WS-4)
6. Escenarios de la capacidad de workspace, y un agente de referencia `coding-agent` (WS-5)
7. Delegación: herramientas de delegación, runtimes hijos, contaminación, profundidad y anidamiento de timeouts (DEL-1)
8. Delegación: traspaso, la respuesta no confiable, resultados de fallo y cancelación (DEL-2)
9. Delegación: tipo de actor `agent`, e ids de delegación en consumo y auditoría (DEL-3)
10. Delegación: presupuestos a lo largo de un árbol de delegación (DEL-4)
11. Delegación: el orquestador de referencia delega en `sales-agent` (DEL-5)
12. Ejecución confinada: seccomp, límites de cgroup, el puerto `ConfinedBox` y una suite de conformidad (CE-2)
13. Ejecución confinada: workspaces por sujeto en el registro de datos por sujeto (CE-3)
14. Ejecución confinada: `run_python` y `run_shell` bajo la familia `Confined` (CE-4)
15. Herramientas de workspace sobre workspaces por sujeto: `read:workspace` y `write:workspace` (CE-5)
16. Enjambres: llamadas de delegación en paralelo y topes del abanico (SW-1)
17. Enjambres: admisión de hijos, el semáforo de hijos y dimensionamiento del pool (SW-2)
18. Enjambres: reserva de presupuesto antes del abanico (SW-3)
19. Enjambres: ids de enjambre y métricas del abanico (SW-4)
20. Enjambres: el escenario de enjambre de referencia (SW-5)
21. Web fetch con una lista permitida de egreso y una guarda contra SSRF (WF-1, después)
