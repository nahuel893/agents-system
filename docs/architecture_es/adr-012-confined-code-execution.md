# ADR-012 — Ejecución de código confinada y workspaces por sujeto

**Estado:** Propuesto · **Fecha:** 2026-10-18 · **Enmienda:** ADR-002 C.11, C.14; ADR-003 (una nueva familia `Confined`); ADR-011 §3, §6 · **Issue:** #284

## Resumen

El kit incorpora ejecución de código confinada: las herramientas `run_python` y `run_shell`, que ejecutan código escrito por el modelo dentro de una caja bubblewrap endurecida.

**La caja.**

- Monta un directorio de workspace por (id de runtime, clave del sujeto), y ningún otro.
- No tiene red, no tiene secretos y tiene el entorno vacío.
- Ve un sistema de solo lectura con la lista permitida de `/etc`.
- La contienen seccomp y límites de recursos. Solo Linux.

**Las herramientas.**

- Una nueva familia de permisos T2, `Confined`, las controla.
- Quien despliega las habilita con un grant y una política; ningún agente las habilita por sí solo.
- La salida vuelve al modelo como datos no confiables con tope de tamaño.
- Cada ejecución se audita con el hash del código, sus límites y su resultado.

**Workspaces.** Son datos por usuario: se crean en el primer uso y se retienen, exportan y borran mediante el registro de datos por sujeto de ADR-011.

**La pregunta abierta.** Si los agentes marcados como `untrusted_input` pueden tener este perfil es una decisión del responsable. La recomendación es que sí, porque un modelo totalmente controlado por un atacante dentro de la caja solo puede alcanzar el workspace propio del usuario actual.

## Contexto

**Qué ejecuta código hoy.** Dos casos acotados, ambos dentro del sandbox de `connectors/operator.py`:

- **Herramientas de operador.** `use_term` y `read_file` son herramientas T3 construidas a partir de un `TerminalPolicy` del despliegue (`src/agents_system/connectors/operator.py:141`; `build_operator_tool_specs`, `:959`). `use_term` recibe solo argv, nunca un shell, de una lista permitida de nombres exactos.
- **Herramientas de comando declarativas.** Plantillas argv fijas con parámetros verificados por patrón (ADR-002 C.12). Se ejecutan en un directorio temporal nuevo por llamada (`src/agents_system/connectors/command_tools.py:198`) bajo la familia `run:`. Esa familia es T2 y está deliberadamente separada de `exec:*`, "para que un rol `untrusted_input` pueda tener una" (`src/agents_system/harness/loader.py:353-355`).

**El sandbox hoy** (ADR-002 C.14, `docs/operations/sandbox-bwrap.md`):

- `bwrap --unshare-all --die-with-parent` (`operator.py:386`), con la red compartida de nuevo solo cuando `SandboxPolicy.network` es verdadero (falso por defecto, `operator.py:100`);
- `--clearenv` (`operator.py:411`) y una lista permitida de `/etc`;
- `prlimit` para espacio de direcciones y CPU, 512 MiB por defecto (`operator.py:112`, `:440`);
- un timeout de 10 s y 8.192 bytes de salida (`operator.py:173`, `:176`);
- se niega a montar el directorio de secretos (`_SECRETS_DIR`, `operator.py:84`);
- falla de forma cerrada: sin `bwrap` o `prlimit` devuelve `sandbox_unavailable` (`operator.py:562-578`).

Hay dos issues de endurecimiento abiertos: #286, donde un comando dentro del sandbox puede crear un user namespace anidado, y #244, sobre la resolución de binds y el rechazo de `/proc`, `/sys` y archivos shadow.

**La regla que bloquea a quienes adoptan el kit.** ADR-002 C.11, tal como la entrega ADR-003 R4, prohíbe todo permiso T3 a un agente `untrusted_input` (`_validate_untrusted_input_exec`, `loader.py:3067`). Un agente que lee un canal y debe analizar datos con Python, confinado a una carpeta por usuario final, no se puede construir con el kit. Quienes lo adoptan escriben su propio sandbox fuera de los grants, la auditoría y los límites del kit (#284).

**Sobre qué construir.**

- **El sujeto.** El sujeto del turno (ADR-011 §1) y las herramientas con alcance de sujeto: `ToolSpec.subject_scoped`, `src/agents_system/harness/registry.py:69`.
- **El registro.** El registro de datos por sujeto: `SubjectDataStore`, `src/agents_system/subject_data.py:42`, registrado en `:86`.
- **Datos no confiables.** Bloques de datos no confiables (`src/agents_system/agent/untrusted.py:43`, #258; #259 abierto para la salida de herramientas).
- **Límites elevados.** Límites de ejecución elevados por el despliegue (#278).
- **Aprobación.** No existe nada: en `src/` no hay implementado ningún punto de control de aprobación.

## Decisión

Los ítems de decisión siguen las siete preguntas de #284, en orden.

### D1 — La ejecución confinada es una familia de herramientas propia

- **Dos herramientas.**
  - `run_python` ejecuta un script, pasado como texto, con `python3 -I` dentro de la caja.
  - `run_shell` ejecuta un script con `/bin/sh` dentro de la caja.
  - Ambas se ejecutan con el workspace como directorio de trabajo.
- **Construidas desde una política del despliegue.** Un constructor, `build_confined_tool_specs(policy)`, devuelve ambas a partir de un `ConfinedPolicy` del despliegue: el directorio base de los workspaces, los límites y los intérpretes a montar. Sin política, se registran y rechazan con `not_configured`, como las herramientas de operador.
- **Permisos.** Una nueva familia de primer nivel, `Confined`, en T2, con wire names `confined:python` y `confined:shell`.
  - No es una subclase de `Exec`, así que ningún grant `exec:*` la cubre.
  - No es T3, porque nada se ejecuta en el host. La frontera es la caja, no el tier.
  - Al ser T2, cada llamada se revalida al llamar (ADR-002 C.10).
- **Tienen alcance de sujeto.** `subject_scoped=True`: un turno sin sujeto se rechaza y se audita.
- **Las herramientas de operador no cambian.** Siguen siendo T3, con raíz en el host y solo para agentes confiables.

### D2 — La regla de la entrada no confiable

> **Decisión del responsable (abierta):** ¿puede un agente marcado `untrusted_input: true` tener la familia `Confined`?
>
> - **Opción A — mantener C.11 absoluta.** El loader rechaza `confined:*` para agentes `untrusted_input`, como rechaza T3. Es la regla más simple de explicar, pero el caso de uso de #284 sigue sin poder construirse, y quienes adoptan el kit siguen ejecutando sus propios sandboxes sin auditar.
> - **Opción B — permitir el perfil confinado.** Un agente `untrusted_input` puede tener `confined:*`, porque el perfil está construido de modo que un modelo totalmente controlado por un atacante no gane nada que valga la pena:
>   - la caja no contiene ningún secreto y no tiene red;
>   - no ve nada del host fuera de un sistema de solo lectura;
>   - ve solo el workspace del sujeto actual, nunca el de otro sujeto;
>   - cada ejecución está limitada y auditada.
>
>   Opcionalmente, el responsable también puede exigir un punto de control de aprobación por ejecución para estos agentes. Eso es una fase posterior, porque hoy no existe ninguno.
>
> **Recomendación:** Opción B, sin el punto de control de aprobación en la fase 1. El resto de este ADR se sostiene bajo ella.

**Riesgo residual bajo la Opción B, dicho con claridad:**

- **Abuso de recursos.** Un atacante puede consumir CPU, memoria, disco y tiempo de reloj hasta los límites, en cada turno que pueda provocar. Los límites, los presupuestos por usuario (ADR-011 §5) y la admisión de turnos lo acotan, pero no pueden eliminarlo.
- **Los datos del propio usuario.** Un atacante que controla la conversación de un usuario puede leer, cambiar o borrar el workspace de ese usuario, y puede escribir contenido que turnos posteriores vuelvan a leer. El contenido del workspace siempre vuelve como datos no confiables, nunca como instrucciones.
- **Escape por el kernel.** La caja comparte el kernel del host. Un bug del kernel alcanzable mediante las llamadas al sistema permitidas queda fuera de lo que pueden detener los namespaces y seccomp. Un despliegue que necesite una frontera más fuerte conecta una caja más pesada (D3).

La intención de C.11 sobrevive en ambos casos: una instrucción plantada en un mensaje nunca se convierte en código en el host.

### D3 — La caja

- **Aislamiento.** Mantener bubblewrap, como hace hoy `_bwrap_argv` (`operator.py:357`), y endurecerlo:
  - `--unshare-user --disable-userns`, para que no se pueda crear un user namespace anidado (#286);
  - binds resueltos y rechazados según #244 (`/proc`, `/sys`, archivos shadow);
  - un filtro seccomp pasado a `bwrap --seccomp` que deniega la creación de namespaces, `mount`, `ptrace`, `keyctl`, `bpf`, `perf_event_open` y las llamadas a módulos del kernel;
  - sin red: `--share-net` nunca se pasa;
  - `--clearenv`, más un `PATH` fijo, `HOME` apuntando al workspace y un locale;
  - el sistema montado en solo lectura con la lista permitida de `/etc` existente; un `/tmp` privado; el workspace como único bind escribible.
- **Límites.** Cada uno es configurable por el despliegue hasta un tope duro:
  - tiempo de CPU, memoria (espacio de direcciones), cantidad de procesos y tamaño de archivo, mediante `prlimit`;
  - límites de CPU, memoria y pids de cgroup v2 cuando el host delega un cgroup al servicio;
  - tiempo de reloj mediante el timeout de la herramienta, con el grupo de procesos terminado;
  - uso de disco mientras una ejecución está en curso. El `/tmp` privado es un tmpfs con tope fijado por `bwrap --size`. El workspace está sobre un sistema de archivos con cuotas, como una cuota de proyecto XFS por workspace, cuyo límite duro es el tope de tamaño del workspace. Una bomba de disco se detiene en el tope, no con el disco del host lleno. Un host que no puede dar una cuota al workspace devuelve `sandbox_unavailable`, como un host sin `bwrap`;
  - tamaño del workspace, verificado tras cada ejecución, que marca el workspace como excedido de cuota y rechaza más escrituras hasta que se reduzca.
- **Un puerto para cajas más pesadas.** La caja está detrás de un puerto, `ConfinedBox`. Un despliegue puede conectar una implementación más pesada, como gVisor o una microVM, si pasa la suite de conformidad de D7.
- **Solo Linux.** En cualquier otro sistema operativo, y en un host Linux sin `bwrap`, las herramientas devuelven `sandbox_unavailable` y nunca recurren a ejecutar sin confinamiento.

### D4 — El workspace

- **Uno por (id de runtime, clave del sujeto)**, bajo el directorio base de la política. El nombre del directorio es un hash del par, nunca la clave en bruto. Se crea en el primer uso, con modo `0700`.
- **Una ejecución a la vez.** Solo una ejecución por workspace a la vez, garantizada por un lock por workspace. Dos turnos de un mismo usuario por la API no pueden intercalar escrituras.
  - **Qué es el lock.** Un lock en proceso con clave en el nombre hasheado del workspace. Admite un proceso por directorio base de workspaces, con el servidor, su webhook worker y el purgador de retención en ese mismo proceso.
  - **Por qué no un lock de base de datos.** Los workspaces no necesitan base de datos: la cerca es una ruta (más abajo). La admisión de turnos también es por proceso (ADR-005 §9), así que un lock por proceso no agrega ningún límite nuevo a un despliegue.
  - **El límite.** Varios workers o réplicas que comparten un directorio base no están soportados, porque un lock en proceso no se sostiene entre ellos. Los docs lo dicen. Un lock entre procesos llega con el limitador compartido de ADR-005 §9.
  - **La espera cuenta contra el timeout.** Una ejecución espera el lock dentro de su timeout de llamada a herramienta. Si el timeout vence antes, no se ejecuta nada y la llamada devuelve `workspace_busy`.
- **Datos de entrada:** archivos escritos por las herramientas de archivos con alcance de workspace de ADR-013, o por código del despliegue mediante el handle de alcance del sujeto. Nunca credenciales de base de datos ni valores de entorno.
- **Datos de salida:** la salida de la ejecución (D5), y las herramientas de archivos de ADR-013 que leen el workspace.
- **Ciclo de vida mediante el registro de ADR-011.**
  - **Retención.** En segundos o `never`, aplicada con la forma de purgador existente y medida desde el último uso.
  - **Exportación.** Un archivo comprimido del directorio.
  - **Borrado.** Elimina el directorio.
  - **Registro.** El almacén de workspaces se registra como un `SubjectDataStore`, de modo que `export_subject` y `delete_subject` lo cubren.
  - **Frente a una ejecución en curso.** La purga, la exportación y el borrado toman el mismo lock por workspace antes de tocar el directorio. Ninguno captura ni elimina un estado escrito a medias, y ninguna ejecución escribe en un directorio eliminado. Una ejecución retiene el lock como máximo durante su timeout de herramienta, porque entonces se termina su grupo de procesos. La exportación y el borrado esperan eso como máximo; el purgador salta un workspace con el lock tomado hasta su siguiente pasada.
- **La cerca es una ruta, no la seguridad a nivel de fila.** Un workspace son archivos, no filas, así que la cerca de base de datos de ADR-011 §3 no aplica. La cerca es la caja: el proceso deriva la ruta del handle de alcance, y el modelo nunca la proporciona.

### D5 — Salida y auditoría

- **Qué ve el modelo.** stdout y stderr tienen tope (8.192 bytes cada uno por defecto, como hoy), más el código de salida, las banderas de truncamiento y la duración. Vuelven como un bloque de datos no confiables con fuente `confined:<tool>` (#259), nunca como texto plano.
- **Qué registra la auditoría.** Un evento `confined_run` por ejecución lleva:
  - el actor y el sujeto (ADR-011 §2) y el id de runtime;
  - el SHA-256 y el tamaño del código, pero nunca el texto del código, que puede contener datos personales;
  - los límites efectivos;
  - el resultado: código de salida, timeout, terminado por un límite, `workspace_busy` o `sandbox_unavailable`;
  - los bytes de salida.

### D6 — Quién lo habilita

- **Solo un grant del despliegue.** Ejecutar código necesita una entrada de `DEPLOY_GRANTS` para `confined:*` y un `ConfinedPolicy` pasado por el despliegue. Una definición de agente por sí sola no habilita nada.
- **Aprobación, si el responsable la quiere.** Si la decisión de D2 agrega un punto de control de aprobación, se aplica por ejecución a los agentes `untrusted_input`, y la ejecución espera una decisión del operador dentro del timeout de la herramienta. Esa sería una decisión aparte, posterior.

### D7 — Migración y conformidad

- **Migrar a quien ya tiene su sandbox.** Quien adopta el kit con un sandbox propio reemplaza su `ToolSpec` por `build_confined_tool_specs(policy)`, o envuelve su sandbox como un `ConfinedBox`.
- **La suite de conformidad.** Toda caja debe pasar un conjunto de intentos de escape de la suite de mecanismo, ejecutado offline donde exista `bwrap`:
  - conexión de red;
  - leer el directorio de secretos, un directorio home del host, `/proc/1/root` o el workspace de otro sujeto;
  - escribir fuera del workspace;
  - un symlink que salga del workspace;
  - `ptrace`;
  - un user namespace anidado;
  - bombas de fork y de memoria, y bombas de disco en el workspace y en `/tmp`;
  - imprimir el entorno;
  - un timeout que debe terminar todo el grupo de procesos.
- **Cada intento tiene un resultado esperado.** Bloqueado, o contenido dentro de los límites, y la suite lo verifica.

## Consecuencias

- El caso de uso de #284 pasa a poder construirse dentro de los grants, los límites y la auditoría del kit.
- Las herramientas de operador y las herramientas de comando declarativas conservan sus contratos actuales, y ganan #286 y #244 mediante el código de sandbox compartido.
- El kit asume una funcionalidad solo Linux con una frontera de seguridad que mantener. Cada cambio del sandbox ejecuta la suite de conformidad.
- Los workspaces cuentan como datos por usuario: todo despliegue que los habilite tiene su retención, exportación y borrado.
- Bajo la Opción B, el abuso de recursos por parte de un atacante que controla una conversación queda acotado, no impedido.
- Los workspaces admiten un proceso por directorio base. Varios workers o réplicas necesitan antes un lock entre procesos.
- El workspace necesita un sistema de archivos con cuotas. Un host sin él no puede habilitar las herramientas.

## Alternativas consideradas

- **gVisor o una microVM como única caja.** Aislamiento más fuerte, pero una dependencia pesada para cada adoptante y no disponible en muchos hosts. Se conserva en cambio como un `ConfinedBox` conectable.
- **Un tier T3 para las herramientas confinadas.** Rechazada: T3 significa ejecución en el host y excluiría a todo agente `untrusted_input` por R4, decidiendo D2 por accidente.
- **Reutilizar nombres `exec:*`.** Rechazada: `exec:*` se lee como ejecución en el host en ADR-002 C.11 y en todos los documentos. Una familia distinta mantiene legibles los grants.
- **Un workspace por runtime, no por sujeto.** Rechazada: los usuarios de un mismo agente leerían los archivos de los demás.

## Entrega

| Fase | Alcance | Demuestra |
|---|---|---|
| 1 | #286 y #244 en el sandbox compartido; seccomp; límites de cgroup, de `prlimit` y de disco durante la ejecución; el puerto `ConfinedBox`; la suite de conformidad | La suite de conformidad, offline donde exista `bwrap` |
| 2 | Workspaces por sujeto: el almacén, el lock, retención, exportación y borrado mediante el registro | Pruebas del registro: dos sujetos, borrado y exportación. Pruebas del lock: dos ejecuciones sobre un mismo workspace se serializan; una espera del lock que supera el timeout de la herramienta devuelve `workspace_busy`; la exportación y el borrado durante una ejecución la esperan, y el purgador salta el workspace |
| 3 | `run_python`, `run_shell`, la familia `Confined`, la regla de D2, el evento de auditoría `confined_run`, la salida como datos no confiables | Casos de la suite de mecanismo; escenarios en vivo bajo las capacidades existentes de ADR-010 "Comandos y su salida" y "Resistencia a entrada no confiable" |
| 4 | Opcional, si el responsable lo quiere: un punto de control de aprobación para agentes `untrusted_input` | Su propio ítem de ADR |

Los ítems de trabajo están en el [plan de capacidades de agentes](../delivery_es/agent-capabilities-plan.md).
