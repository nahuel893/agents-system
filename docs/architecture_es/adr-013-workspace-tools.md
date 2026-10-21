# ADR-013 — Herramientas de workspace: herramientas incorporadas de archivos y comandos

**Estado:** Propuesto · **Fecha:** 2026-10-18 · **Enmienda:** ADR-003 (nuevos wire names y tiers); ADR-005 §3 (el límite del lease aplica solo a turnos de canal); ADR-010 §1 (una nueva capacidad) · **Issue:** aún no hay

## Resumen

El kit incluye un toolkit opcional de cinco herramientas de archivos:

- `read_file`, versión 2;
- `write_file`;
- `edit_file`;
- `list_files`;
- `grep`.

Un constructor recibe una política de workspace y devuelve sus `ToolSpec`. Nada se registra a menos que el usuario lo registre.

**Dos alcances, y el tier sigue el radio de impacto.**

- **La raíz del host del despliegue.** Las herramientas son T3, porque tocan el sistema de archivos del host.
- **Un workspace confinado por sujeto (ADR-012).** Las herramientas son T2, porque tocan solo la carpeta propia de un usuario.

**Endurecimiento.** Cada acceso se verifica sobre el archivo realmente abierto, no sobre una cadena de ruta, lo que además cierra una brecha entre verificación y uso en el `read_file` actual.

**Comandos.** `use_term` sigue siendo solo argv. Un shell existe únicamente dentro de la caja de ADR-012.

**También se decide aquí.** El web fetch se aplaza, y el límite del lease del outbox sobre la duración del turno deja de aplicarse a los turnos que nunca pasan por el outbox.

## Contexto

**Qué existe.** Dos herramientas de operador, `use_term` y `read_file`, construidas a partir de un único `TerminalPolicy(root, allowed_commands, sandbox)` del despliegue por `build_operator_tool_specs` (`src/agents_system/connectors/operator.py:141`, `:959`). Ambas son T3, con `always_revalidate`; `read_file` requiere `read:files`, que `ReadFiles(Read)` escala a T3 (`src/agents_system/permissions/builtins.py:69`).

**`read_file` hoy** (`build_file_reader_connector`, `operator.py:829-907`):

- **Límites.** Resuelve la ruta, verifica `candidate.is_relative_to(root)` (`:857`), lee fuera del event loop (`:893`), limita la lectura a `max_output_bytes`, 8.192 por defecto (`:176`), y decodifica con `errors="replace"` (`:903`).
- **Funciones ausentes.** Sin offset ni rango de líneas, y sin detección de binarios.
- **Una brecha entre verificación y uso.** La verificación se hace sobre la ruta resuelta, pero el archivo se abre después, por ruta (`_read_bounded`, `:834-837`). Un symlink intercambiado entre ambos momentos se sigue.

**Qué falta.**

- Ninguna herramienta escribe, edita, lista ni busca archivos.
- Ninguna herramienta obtiene una URL, y nada protege contra la falsificación de peticiones del lado del servidor (SSRF).
- Las herramientas de comando se ejecutan en un directorio temporal nuevo por llamada (`src/agents_system/connectors/command_tools.py:198`). Nada persiste entre llamadas.
- Nada se registra por defecto; el usuario registra cada `ToolSpec`.

**Los límites están dimensionados para el chat.** Los valores por defecto de la plataforma son 10 s por llamada a herramienta, 60 s por turno y 20 llamadas a herramientas (`src/agents_system/harness/loader.py:171-174`). Un despliegue puede elevarlos (#278), pero cada turno debe seguir cabiendo en el lease del outbox:

- **El límite.** `total_execution_timeout_s + 60 < 600` (`check_turn_fits_lease`, `src/agents_system/execution_limits.py:64-75`).
- **Dónde se verifica.** `validate_execution_limits` y `check_effective_limits` lo aplican (`:111`, `:169-170`), y `AgentRuntime.__init__` ejecuta ambos en cada runtime (`src/agents_system/agent/graph.py:1366-1387`), incluidos los runtimes de biblioteca y de API que nunca tocan el outbox.
- **La verificación de canal ya existe.** `create_app` verifica el lease por separado para cada runtime ligado a un canal (`src/agents_system/main.py:1500`).

**Estructura de paquetes.** Las herramientas viven bajo `connectors/` (`operator.py`, `command_tools.py`, `report_connector.py`). No hay un paquete `tools`.

## Decisión

### D1 — El toolkit

- **Dónde vive.** Un módulo `agents_system.connectors.workspace`, con `build_workspace_tool_specs(policy)` que devuelve los cinco `ToolSpec`, a imagen de `build_operator_tool_specs`.
- **Nada se registra automáticamente.**
- **`read_file` es compartida.** La versión 2 reemplaza al conector detrás del `read_file` de operador. Sus nuevas entradas son opcionales, así que quienes ya la llaman siguen funcionando.

| Herramienta | Entradas | Comportamiento |
|---|---|---|
| `read_file` v2 | `path`, `offset` (línea, desde 1), `limit` (líneas) | Rechaza archivos binarios: un byte NUL en los primeros 8 KiB da `binary_file`, con el tamaño. Devuelve las líneas, el rango de líneas, `size_bytes` y si hay más. El tope de bytes se mantiene. Primero se intenta UTF-8 estricto; `errors="replace"` queda como respaldo, y el resultado se marca |
| `write_file` | `path`, `content`, `create_dirs` (por defecto false) | Escribe de forma atómica: un archivo temporal en el mismo directorio, `fsync`, luego `os.replace`. Con tope de tamaño. Rechaza un directorio o un destino que no sea un archivo regular |
| `edit_file` | `path`, `old_string`, `new_string`, `replace_all` (por defecto false) | Solo coincidencia exacta. Cero coincidencias dan `no_match`, y más de una sin `replace_all` da `ambiguous_match` con la cuenta. Solo UTF-8; rechaza archivos binarios. Se escribe de forma atómica; el resultado tiene tope de tamaño |
| `list_files` | `path`, `pattern` (glob) | Entradas y profundidad acotadas. Devuelve nombre, tipo y tamaño, y una bandera de truncamiento. Nunca sigue un symlink fuera de la raíz |
| `grep` | `pattern` (regex de Python), `path`, `glob`, `ignore_case` | Coincidencias, bytes y tamaño por archivo acotados; omite archivos binarios; las líneas largas se truncan. La búsqueda se ejecuta en un proceso hijo que se termina al agotarse el timeout de la herramienta, así que un patrón catastrófico cuesta un proceso y el timeout, nunca el event loop |

### D2 — Dos alcances; el tier sigue el radio de impacto

| Alcance | Raíz | Leer, listar, grep | Escribir, editar | Quién puede tenerlo |
|---|---|---|---|---|
| Raíz del host | La raíz del despliegue, el `TerminalPolicy.root` actual | `read:files` (T3, existe) | `write:files`, nuevo: un `WriteFiles(Write)` escalado a T3, como `ReadFiles` escala | Solo agentes confiables: R4 prohíbe T3 a `untrusted_input` (ADR-003) |
| Workspace confinado | El workspace de ADR-012 del sujeto, desde el handle de alcance | `read:workspace`, nuevo: una subclase de `Read` escalada a T2 | `write:workspace`, nuevo: una subclase de `Write` en T2 | Cualquier agente al que el despliegue otorgue el grant, `untrusted_input` incluido; ver abajo |

- **Las herramientas de workspace tienen alcance de sujeto.** Un turno sin sujeto se rechaza.
- **No ejecutan nada.** Leen y escriben la carpeta propia de un usuario, como la memoria por usuario (`read:user_memory` y `write:user_memory` son T0 y T2; `builtins.py:141`, `:149`). Por eso R4 no las excluye, y su disponibilidad para agentes `untrusted_input` no depende de la decisión D2 de ADR-012: esa decisión rige solo la ejecución de código.
- **Su salida son datos.** El contenido de archivos devuelto desde cualquiera de los alcances entra al turno como datos no confiables una vez que se aterrice #259.
- **Cómo los cubren los grants** (ADR-003 R3):
  - un permiso escalado necesita un grant explícito: `read:workspace`, `read:files` y `write:files`;
  - un grant de la familia `Write` del mismo tier cubre `write:workspace`, como hoy cubre todo `write:*` T2.

### D3 — En proceso, endurecido

- **Verificar el archivo abierto, no la ruta.**
  - Resolver la ruta.
  - Abrirla con `O_NOFOLLOW | O_CLOEXEC`.
  - Volver a verificar la ruta real del descriptor abierto (`/proc/self/fd/N` en Linux) contra la raíz, y con `fstat` que sea un archivo regular.
  - Leer solo a través de ese descriptor.

  Esto cierra la brecha entre verificación y uso, y `read_file` v1 recibe la misma corrección.
- **Las escrituras se verifican igual.** Una escritura pasa por un descriptor de directorio verificado de la misma manera, con `os.replace(..., src_dir_fd=, dst_dir_fd=)`. Un componente intercambiado a mitad de la llamada no puede redirigirla.
- **Escrituras concurrentes.**
  - **En un proceso.** Un lock `asyncio` por ruta serializa las llamadas de escritura y edición.
  - **Entre procesos.** Los workers escriben de forma atómica, así que gana el último escritor sin corrupción.
  - **Ediciones perdidas.** `edit_file` vuelve a verificar el tamaño y la hora de modificación del archivo antes de reemplazarlo, y se rechaza con `conflict` si cambiaron.
- **Límites.** Cada límite (bytes leídos, líneas, tamaño de escritura, entradas de listado, coincidencias y bytes de grep) es configurable por el despliegue, hasta un tope duro en el código.
- **Sin dependencias nuevas.** Ningún binario ripgrep ni motor de regex de terceros.

### D4 — Comandos

- **`use_term` no cambia.** Sigue siendo solo argv, desde una lista permitida de nombres exactos, dentro del sandbox.
- **Sin shell en la raíz del host.** Allí no hay ninguna herramienta `bash -c`.
- **Un shell existe solo dentro de la caja de ADR-012,** como `run_shell` sobre un workspace confinado.

### D5 — Web fetch, aplazado

- **Qué será.** Una fase posterior agrega una herramienta opcional `web_fetch` con:
  - su propia familia de permisos;
  - una lista permitida de hosts de egreso definida por el despliegue;
  - una guarda contra SSRF, que:
    - resuelve el nombre una vez y se conecta solo a esa dirección;
    - rechaza los rangos privados, de loopback, link-local y de metadatos, también tras cada redirección;
    - limita las redirecciones a http y https;
    - limita el tamaño y el tiempo;
  - la salida como un bloque de datos no confiables.
- **Necesita su propio ítem de ADR.** Ese ítem nombra la familia y su tier.

> **Decisión del responsable (abierta):** el tier del web fetch.
>
> - **T1.** Un fetch es una lectura.
> - **T2.** Una URL saca datos, así que un fetch también es un canal de exfiltración.
>
> **Recomendación:** T2, revalidado al llamar como toda herramienta T2.

### D6 — Trabajo de larga duración

- **Los agentes de código necesitan límites más altos** que los del chat por defecto: minutos por llamada a herramienta, y turnos de decenas de minutos. El despliegue los eleva (#278).
- **El límite del lease pasa a ser una regla de canal.**
  - **Qué deja de ocurrir.** `AgentRuntime` y `build_runtime` ya no aplican `check_turn_fits_lease` a todos los runtimes.
  - **Qué se mantiene.** `create_app` sigue aplicándolo a todo runtime ligado a un canal (`main.py:1500`).
  - **Qué reciben en cambio los runtimes de biblioteca, CLI y adaptador.** Un techo `max_turn_timeout_s` separado, configurable por el despliegue. Vale por defecto los 540 s de hoy, de modo que nada cambia hasta que un despliegue lo eleve.
- **El adaptador.** Los clientes HTTP y los proxies cortan las peticiones largas por timeout. Un turno de más de unos pocos minutos a través del adaptador compatible con OpenAI necesita streaming SSE (#314) para mantenerse conectado; los docs lo dicen.
- **La enmienda a ADR-005.** Esto enmienda ADR-005 §3, cuyos límites de ejecución asumían un único límite para todo turno.

### D7 — Evals

- **Una nueva capacidad.** Una capacidad `workspace` se suma a la suite de capacidades de ADR-010: el modelo lee un rango de líneas, edita un tramo exacto, lista y busca, e informa un rechazo. Su agente de prueba usa una raíz temporal.
- **Casos de mecanismo.** Escape de ruta, un symlink intercambiado entre la verificación y la apertura, rechazo de binarios, topes de tamaño, una edición ambigua y una regex catastrófica.
- **Escenarios en vivo.** Al menos uno por herramienta, cada uno con una solicitud completa (ADR-010 §1).
- **Agente de referencia opcional.** Un `coding-agent` en `examples/agents/` que extiende `operator-agent` y equipa las herramientas de raíz del host, con escenarios de composición.

## Consecuencias

- **Los agentes ahora pueden cambiar archivos**, no solo leerlos, con un grant T3 en el host y un grant T2 en un workspace confinado.
- **`read_file` cambia de comportamiento de dos maneras:**
  - rechaza archivos binarios en vez de devolver caracteres de reemplazo;
  - rechaza una ruta cuyo archivo abierto cae fuera de la raíz, aun cuando una verificación de cadena haya pasado.
- **Son posibles turnos más largos** para todo runtime no ligado a un canal. Un turno de canal conserva el límite del lease.
- **Nuevos wire names** se suman al registro de ADR-003: `write:files` (T3), `read:workspace` (T2) y `write:workspace` (T2).
- **El web fetch espera** su propia decisión.

## Alternativas consideradas

- **Una herramienta `bash -c` en la raíz del host.** Rechazada: una instrucción inyectada llegaría al host con los privilegios del servicio. La caja de ADR-012 es el único lugar donde un shell es aceptable.
- **Ejecutar las herramientas de archivos dentro del sandbox.** Rechazada para la fase 1: el acceso en proceso con verificaciones por descriptor es más rápido y se puede probar en cualquier lugar. El sandbox es para el código que escribe el modelo, no para operaciones fijas que implementa el kit.
- **Una dependencia de ripgrep para `grep`.** Rechazada: el núcleo no gana ninguna dependencia binaria, y un proceso hijo de Python da la misma seguridad de terminación por timeout.
- **Un solo permiso para todo el acceso a archivos.** Rechazada: leer y escribir difieren en radio de impacto, y los alcances difieren en órdenes de magnitud.

## Entrega

| Fase | Alcance | Demuestra |
|---|---|---|
| 1 | El núcleo de acceso endurecido y `read_file` v2, que corrige v1 | Casos de mecanismo; la ejecución de composición de developer-agent (equipa `read_file`) |
| 2 | `write_file`, `edit_file` y `write:files` (T3) | Pruebas offline; escenarios de capacidad |
| 3 | `list_files` y `grep` | Pruebas offline, incluida la regex catastrófica; escenarios de capacidad |
| 4 | D6, el límite del lease solo para turnos de canal | Pruebas de límites; las ejecuciones en vivo de runtime y de capacidades |
| 5 | El alcance de workspace (`read:workspace`, `write:workspace`) sobre los workspaces de ADR-012 | Pruebas de aislamiento entre dos sujetos; escenarios de capacidad |
| Después | Web fetch (D5) | Su propio ítem de ADR |

Los ítems de trabajo están en el [plan de capacidades de agentes](../delivery_es/agent-capabilities-plan.md).
