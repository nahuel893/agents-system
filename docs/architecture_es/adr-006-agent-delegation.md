# ADR-006 — Delegación entre agentes (sub-agentes)

**Estado:** Propuesto · **Fecha:** 2026-10-18 · **Enmienda:** ADR-002 A.6; ADR-003 (familia `Spawn`); ADR-005 §3; ADR-010 §1 (una capacidad `delegation`), §2 (permisos spawn incorporados); ADR-011 §1, §2, §5 · **Issue:** #170

## Resumen

Un agente padre delega en un agente hijo llamando a una herramienta. Cada hijo que el padre puede usar se convierte en una herramienta del padre, `delegate_<child>`. La herramienta existe solo cuando la `delegation_policy` del padre permite al hijo y el despliegue otorga `spawn:<child>`. Los runtimes hijos se construyen una sola vez, cuando se construye el padre, a partir de los agentes que el despliegue registra. El modelo nunca nombra un agente que no se haya conectado en tiempo de construcción.

El hijo ejecuta un turno nuevo y acotado:

- **Entrada:** el texto de la tarea del padre.
- **Identidad:** el mismo usuario final (sujeto del turno), con el agente padre como actor.
- **Límites:** los suyos, anidados dentro del timeout de llamada de herramienta del padre.
- **Permisos:** su propio grant, que el padre nunca amplía.

Su respuesta vuelve al padre como datos no confiables. Los fallos vuelven como resultados estructurados, nunca como excepciones. La profundidad se aplica. El consumo y la auditoría llevan un mismo id de correlación entre el padre y el hijo. Si el padre lee entrada no confiable, el hijo también se construye como no confiable. Como resultado, un agente de cara a un canal nunca puede alcanzar una herramienta T3 mediante delegación.

## Contexto

**Lo que existe es solo la declaración.**

- **La política.** `delegation_policy` es un campo de `AgentDefinition` (`src/agents_system/agent/spec.py:281`), que se mezcla como `memory_policy`. Nada la lee.
- **El límite de profundidad.** `max_delegation_depth` vale 2 por defecto (`src/agents_system/harness/loader.py:178`). El grafo dice que "aún no se lee aquí" (`src/agents_system/agent/graph.py:113-114`).
- **La familia de permisos.** `Spawn` es una familia T2 (`src/agents_system/permissions/builtins.py:49`). Sus tres wire names, `spawn:sales-agent`, `spawn:data-agent` y `spawn:summary-agent` (`builtins.py:152-154`), no tienen consumidor. ADR-010 los mantiene registrados "hasta que ADR-006 (#170) decida la delegación".
- **El orquestador de referencia.** Declara esos tres permisos (`examples/agents/orchestrator/manifest.md:14-16`) y `delegation_policy {allowed: true, permitted_child_roles: [...], max_depth: 2}` (`examples/agents/orchestrator/policy.md:17-23`).
- **El runtime.** No existe en `src/` ninguna herramienta spawn ni código de ejecución de hijos.
- **ADR-002 A.6** lo registra como "declarada, no ejecutable".

**Los documentos no coinciden sobre los permisos del hijo.**

- `docs/architecture/permission-model.md:85-94` dice que el conjunto del hijo es el manifiesto del hijo intersectado con "los grants RBAC actuales del usuario solicitante", y que el padre no puede otorgar más allá de sus propios grants.
- `docs/architecture/delegation-policy.md:71-73` dice que el hijo se evalúa "de forma independiente contra el conjunto RBAC del usuario solicitante", sea lo que sea que tenga el padre.
- #170 dice "un hijo nunca puede exceder a su padre".

El RBAC por usuario aún no existe (#15). El grant que existe es el del despliegue, por id de runtime (`DEPLOY_GRANTS`; ADR-003, decisión resuelta 5).

**Los prerrequisitos de A.6, revisados.** A.6 aplazó la delegación hasta que existieran A.1 (identidad durable del agente, #23) y A.2 (identidad por principal, #15). Ambos tienen hoy sustitutos:

- **Qué agente.** ADR-004 D5 da a cada agente registrado un id de runtime estable, elegido por quien despliega.
- **Qué usuario final.** ADR-011 liga un sujeto del turno y un actor del turno a cada turno (`run_turn(subject=, actor=)`, `graph.py:1467-1478`).

La delegación se apoya en estos dos. No necesita #23.

**Hechos del runtime que dan forma al diseño:**

- **Las llamadas a herramientas se ejecutan una a una.** `_execute_tools` (`graph.py:617`) abre una `AsyncSession` por paso de herramientas y ejecuta las llamadas de ese paso en secuencia; su docstring prohíbe `asyncio.gather`.
- **Los límites se anidan.** Una llamada a herramienta debe caber en su turno (`check_effective_limits`, `src/agents_system/execution_limits.py:96-111`). Un turno de canal debe caber en el lease del outbox, con un margen de 60 s (`check_turn_fits_lease`, `execution_limits.py:64-75`).
- **Los tipos de actor son un conjunto cerrado:** `channel`, `api`, `operator`, `scheduler` y `library` (`src/agents_system/subject.py:24-25`).
- **Los eventos de auditoría** llevan `actor` y `subject` (`src/agents_system/audit/events.py:27-28`), pero ningún id de agente ni de padre.
- **El consumo** se escribe en el registro una sola vez, al final del turno, bajo el id de runtime, el sujeto y el actor (`_record_usage`, `graph.py:1917`).
- **Los datos no confiables tienen una primitiva.** `UntrustedData` (`src/agents_system/agent/untrusted.py:43`) se renderiza con un límite aleatorio por turno (`render_untrusted_blocks`, `untrusted.py:84`). #259, bloques no confiables para la salida de herramientas, está abierto.

**Secuenciación.** #170 lo colocó después del MVP de memoria y del cliente MCP. Los issues de memoria (#24, #28) están cerrados. #169 (cliente MCP) está abierto, pero la delegación no depende de él. Una herramienta de delegación es un `ToolSpec` común; las herramientas MCP serían solo más herramientas que un hijo puede tener.

## Decisión

### D1 — La delegación es una herramienta

- **Una herramienta por hijo.** Cada hijo permitido se convierte en una herramienta del padre, `delegate_<child>`. Requiere `spawn:<child>`, una subclase de `Spawn` en T2, de modo que la Capa 2 revalida cada llamada (ADR-002 C.10).
- **El nombre y su permiso.** `<child>` es el nombre del hijo tal como lo lista `delegation_policy.permitted_child_roles` del padre. Un `spawn:<child>` declarado en un manifiesto se registra como subclase de `Spawn` al cargar, igual que un permiso `run:` se registra como subclase de `Run` (ADR-003, "Registro y formato de cable"). Un nombre que no forma un nombre de herramienta válido falla al cargar.
- **La descripción.** La descripción de la herramienta es la descripción propia del hijo, un campo nuevo, tipado y acotado, de la definición (`description:` en el frontmatter, `Agent(description=...)`). Un hijo sin descripción no puede ser destino de delegación, y la construcción del padre falla. Hoy `AgentDefinition` no tiene campo de descripción.
- **Ambos lados deben permitirlo.** Los `delegation_policy.allowed` y `permitted_child_roles` del padre deben nombrar al hijo, y el despliegue debe otorgar `spawn:<child>` al id de runtime del padre. Sin política, o sin grant, no hay herramienta. El valor por defecto sigue siendo "sin delegación".
- **Delegar no es escalar.** La escalación a un humano sigue siendo `send:escalation` (`delegation-policy.md`); una herramienta de delegación nunca la reemplaza.

### D2 — Los runtimes hijos se construyen una vez, al construir el padre

- **El despliegue conecta cada arista.** Cada arista es un id de runtime padre, un nombre de hijo y el id de runtime registrado del hijo. En modo servido, es un nuevo argumento `create_app(delegates=...)` o una variable `DELEGATES` con la forma de `DEPLOY_GRANTS`. En uso como biblioteca, quien llama pasa el `Agent` hijo y su grant a la construcción del padre. Estos nombres son ilustrativos; el issue de implementación los fija.
- **Un runtime dedicado por arista.** La construcción del padre construye un runtime hijo por arista. Usa la definición del hijo, el grant de despliegue del hijo y los límites del hijo, con la contaminación (*taint*) del padre aplicada (D3).
- **La recursión está acotada.** Un hijo que delega construye a sus propios hijos de la misma manera, hasta la profundidad de D5. Un ciclo hace fallar la construcción.
- **Falla al construir, no a mitad de turno.** Un hijo ausente, un hijo que no se puede construir, un hijo que excede el límite de profundidad o límites que no se anidan (D5) hacen fallar la construcción del padre con un error que nombra a ambos agentes.
- **Nada se construye después.** Nunca se construye un runtime por llamada. El modelo elige solo entre las herramientas que ya existen.

### D3 — Permisos del hijo

> **Decisión del responsable (abierta):** de dónde salen los permisos efectivos de un hijo. Esto resuelve el conflicto entre `permission-model.md`, `delegation-policy.md` y #170.
>
> - **Opción A — hijo ⊆ padre.** El conjunto del hijo es su techo ∩ los grants efectivos del padre. Es simple y coincide con la redacción de #170. Pero entonces el padre debe tener todos los permisos que cualquier hijo especialista necesite, así que el orquestador termina tan privilegiado como la unión de sus hijos. Eso anula el sentido de los hijos especialistas y amplía lo que un prompt inyectado en el orquestador puede alcanzar con sus propias herramientas.
> - **Opción B — el grant propio del hijo.** El conjunto efectivo del hijo es el techo del hijo ∩ el grant del despliegue para el id de runtime del hijo. Cuando #15 agregue grants por principal, los grants del principal actual también se intersectan, que es el "RBAC del usuario" que describen ambos documentos. El padre nunca puede ampliar el conjunto, y `spawn:<child>` es la única arista de autorización entre los dos agentes.
>
> **Recomendación:** Opción B. El mínimo privilegio se mantiene por agente, quien despliega lee los poderes de cada agente en su propio grant, y la intención de #170 ("un hijo nunca puede exceder" lo que se le dio) se cumple, porque nada fluye del padre al hijo. El resto de este ADR asume la Opción B.

**La contaminación se propaga en ambas opciones.**

- **La regla.** Si el padre resuelve `untrusted_input: true`, el runtime hijo dedicado se construye con `untrusted_input: true`, diga lo que diga la propia definición del hijo.
- **Qué bloquea.** La construcción aplica entonces R4 (ningún permiso T3; ADR-003) y C.11, de modo que un hijo que tenga un permiso T3 o `exec:*` hace fallar la construcción del padre.
- **Qué garantiza.** Ninguna herramienta T3 ni `exec:*` es alcanzable mediante delegación desde un agente de cara a un canal, a ninguna profundidad.
- **El texto no es contaminación.** Un hijo construido para un padre confiable conserva su propia bandera. La entrada no confiable aún puede llegarle como texto de la tarea, que D4 trata como datos.

### D4 — Traspaso

- **Qué envía el padre.** La entrada de la herramienta de delegación es una cadena de tarea más elementos de contexto opcionales, todos acotados: los valores propuestos son 4.000 caracteres para la tarea y como máximo 8 elementos de 2.000 caracteres cada uno, todos configurables por el despliegue con topes duros. El hijo los recibe como su mensaje de usuario, nunca en su prompt de sistema.
- **Una conversación nueva.** El hijo no recibe el historial del padre. Su turno no tiene estado: sin `thread_id`, por lo tanto sin hilo del checkpointer. Su memoria por usuario, si la tiene, es la propia del runtime hijo, indexada por su id de runtime (ADR-011 §3).
- **Identidad.**
  - **Sujeto:** el sujeto del turno del padre se propaga sin cambios al turno del hijo.
  - **Actor:** el agente padre, como un nuevo tipo de actor `agent` con id `<parent runtime id>`. Esto enmienda ADR-011 §1, cuyo conjunto cerrado incorpora `agent`.
  - **Un hijo sin sujeto.** Una herramienta con alcance de sujeto en el hijo se rechaza, como en cualquier turno sin sujeto.
- **Qué vuelve.** La respuesta final del hijo vuelve al padre envuelta en un bloque de datos no confiables con fuente `delegate:<child>`, renderizada con el mismo límite que `render_untrusted_blocks`, y nunca como instrucciones en texto plano. El bloque tiene un tope de tamaño (8.000 caracteres por defecto). #259 decide el mecanismo general para la salida de herramientas, y el plan lo aterriza primero. Si aún no se aterrizó, la herramienta de delegación envuelve su propio resultado con el mismo renderizado, de modo que la delegación nunca es segura solo de forma condicional.
- **Qué más vuelve.** El resultado también lleva `status`, `child`, `delegation_id` y el consumo del hijo.

### D5 — Límites

- **Profundidad.** `max_delegation_depth` se aplica. Vale 2 por defecto (ADR-005 §3), cuenta aristas desde la raíz y toma el valor más estricto a lo largo de la cadena. Se verifica al construir (D2), y de nuevo al llamar, desde una variable de contexto que lleva la profundidad, como defensa en profundidad.
- **Anidamiento de timeouts.**
  - **La regla.** El `total_execution_timeout_s` de un hijo debe ser menor que el `tool_call_timeout_s` del padre, verificado al construir.
  - **Qué significa con los valores por defecto.** Los valores por defecto de la plataforma (10 s por llamada a herramienta, 60 s por turno; `loader.py:171-174`) no se anidan. Un padre que delega necesita límites elevados por el despliegue (#278), por ejemplo 120 s por llamada a herramienta y 300 s por turno.
  - **Canales.** Un padre de cara a un canal debe seguir cabiendo en el lease (`execution_limits.py:64-75`).
- **Límites del hijo.** Son los propios del hijo, acotados por el techo del despliegue para el id de runtime del hijo.
- **Conteo.** Una llamada de delegación cuenta como una llamada a herramienta del padre. Las llamadas a herramientas propias del hijo cuentan contra el `max_tool_calls` del hijo.

### D6 — Consumo, presupuestos y auditoría

- **Consumo.**
  - **Dónde se registra.** El consumo del hijo va bajo el id de runtime del hijo, con el mismo sujeto, más tres campos nuevos: `delegation_id` (uno por llamada de delegación), `parent_runtime_id` y `root_runtime_id`.
  - **Qué informa el padre.** El `TurnUsage` del padre informa el costo de sus hijos en un campo aparte, de modo que el registro nunca lo cuenta dos veces.
- **Auditoría.**
  - **Campos de correlación.** Los eventos del padre y del hijo llevan el mismo `delegation_id`, más `parent_runtime_id` y `depth`, en columnas anulables agregadas por una migración de Alembic.
  - **Un nuevo tipo de evento.** `delegation_completed` registra el hijo, el resultado, la duración y el consumo.
  - **Métricas.** Una etiqueta acotada `child` tomada del conjunto de aristas de tiempo de construcción, nunca del texto del modelo.

> **Decisión del responsable (abierta):** contra qué topes cuenta el gasto de un hijo.
>
> - **Opción A — solo los topes del hijo.** Simple, pero un usuario puede gastar más allá del tope del agente raíz a través de sus hijos.
> - **Opción B — los topes de la raíz cubren el árbol.** Los topes por usuario del agente raíz cuentan todo el árbol de delegación: los registros cuyo `runtime_id` o `root_runtime_id` es la raíz. Los topes propios de cada hijo también se aplican.
>
> **Recomendación:** Opción B. El usuario habla con el agente raíz, y su tope es el que razona quien despliega.

### D7 — Fallo y cancelación

- **El fallo es un resultado.** Un timeout, error, límite alcanzado, rechazo de presupuesto o rechazo conocido en tiempo de construcción del hijo devuelve al padre un resultado de fallo estructurado: `status: failed` y un `reason` fijo, uno de `timeout`, `error`, `limit_reached`, `tool_errors`, `budget_refused`, `depth_exceeded` o `refused`. Nunca es una excepción hacia el grafo del padre, y cuenta como un error de herramienta hacia el `max_tool_errors` del padre (#289).
- **No se filtra texto de error.** El texto de la excepción del hijo nunca llega al modelo padre; va al log y a la auditoría.
- **La cancelación fluye hacia abajo.** El turno del hijo se ejecuta dentro del `await` del conector de delegación. Cancelar el turno del padre, o su timeout de llamada a herramienta, cancela por lo tanto al hijo, y el hijo cierra sus llamadas a herramientas abiertas como lo hace hoy un turno que agotó su tiempo.
- **Sin sesión compartida.** El hijo abre su propia sesión de base de datos mediante su propio `session_provider`; nunca recibe la sesión por paso del padre.

### D8 — Pruebas

- **Sin conexión (offline):**
  - pruebas de dos agentes con modelos con guion: la herramienta aparece solo con política y grant, y se cumplen los topes del traspaso, el envoltorio no confiable, la propagación del sujeto y el actor `agent`;
  - casos de la suite de mecanismo (`tests/test_mechanism_suite.py`) para cada guarda: profundidad excedida, grant ausente, hijo por encima de su propio grant (Opción B), un padre no confiable con un hijo T3 que hace fallar la construcción, un anidamiento de timeouts que hace fallar la construcción, y un timeout del hijo que devuelve `failed/timeout`;
  - casos de la suite de mecanismo para las garantías de D2 y D7, cada uno con una aserción observable:
    - un ciclo de delegación hace fallar la construcción, nombrando a ambos agentes;
    - cancelar el turno del padre, o agotar su timeout de llamada a herramienta, cancela al hijo, y se cierran las llamadas a herramientas abiertas del hijo;
    - un hijo que lanza una excepción devuelve `failed/error`, y el texto de su excepción no aparece en la entrada del modelo padre pero sí en el log y en la auditoría;
    - un fallo de delegación cuenta hacia el `max_tool_errors` del padre;
    - la sesión de base de datos del hijo es la suya, nunca la sesión por paso del padre.
- **En vivo:**
  - una capacidad de comportamiento `delegation` en la suite de ADR-010: un padre de prueba con dos hijos de prueba sobre los backends de referencia. El modelo debe elegir al hijo correcto, darle una tarea autocontenida, informar el resultado del hijo y decirlo cuando un hijo falló;
  - un escenario de composición, orchestrator → sales-agent, sobre el modelo de referencia mediante `tests/test_live_eval_composition.py`;
  - las ejecuciones de capacidades, guardrails y composición que AGENTS.md exige para un cambio de runtime y de modelo de permisos.

## Consecuencias

- El orquestador de referencia funciona como su manifiesto siempre ha afirmado, y los tres wire names `spawn:*` obtienen un consumidor.
- La delegación no agrega ninguna ruta de confianza nueva. Cada llamada a un hijo pasa por la Capa 1, la Capa 2, el grant propio del hijo, sus límites y la auditoría.
- Un padre que delega necesita límites elevados y anidados. Los valores por defecto no se anidan, y la construcción lo dice.
- La respuesta del hijo es un dato para el padre, lo que cuesta algo de fluidez: un hijo no puede decirle a un modelo padre qué hacer.
- La auditoría y el consumo ganan columnas anulables y una migración.
- `delegation-policy.md` y `permission-model.md` se corrigen a la Opción B, o a la elección del responsable, cuando se acepte este ADR.
- La delegación en paralelo queda fuera de alcance aquí; ADR-014 la construye sobre estas herramientas.

## Alternativas consideradas

- **Una única herramienta genérica `spawn(role, task)`.** Rechazada: el modelo nombraría al hijo, el esquema de la herramienta ocultaría qué hijos existen, y una inyección de prompt podría apuntar a cualquier rol que el grant cubra. Una herramienta por hijo mantiene la superficie visible y otorgable por arista.
- **Construir hijos por llamada.** Rechazada: traslada a los turnos los fallos de tiempo de construcción y cuesta una construcción por llamada. Los runtimes se almacenan en caché al arrancar por diseño (ADR-001, `app.state.runtimes`).
- **Compartir el historial del padre con el hijo.** Rechazada: filtra contexto entre agentes con grants distintos y deja los turnos del hijo sin acotar.
- **Devolver la respuesta del hijo como texto plano.** Rechazada: un hijo que leyó datos no confiables podría dirigir a su padre.
- **Esperar a #169 (cliente MCP).** Rechazada: no hay dependencia técnica.

## Entrega

| Fase | Alcance | Demuestra |
|---|---|---|
| 1 | Registro de `spawn:<child>`, el campo `description`, aristas de delegación al construir, la herramienta de delegación, contaminación, profundidad, anidamiento de timeouts, topes del traspaso, la respuesta no confiable, resultados de fallo | Las pruebas offline y de mecanismo de D8 |
| 2 | Tipo de actor `agent`; campos de correlación de consumo y auditoría y su migración; contabilidad de presupuesto según la decisión de D6 | Pruebas de integración del registro y la auditoría sobre Postgres |
| 3 | El orquestador de referencia conectado a `sales-agent`; el escenario de composición en vivo; docs EN + ES (`delegation-policy.md`, `permission-model.md`, un nuevo `docs/platform/delegation.md`, la fila de funcionalidades) | La ejecución en vivo que exige AGENTS.md |

Los ítems de trabajo, sus issues y sus pruebas están en el [plan de capacidades de agentes](../delivery_es/agent-capabilities-plan.md).
