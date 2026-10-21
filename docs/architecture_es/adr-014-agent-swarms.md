# ADR-014 — Enjambres de agentes

**Estado:** Propuesto · **Fecha:** 2026-10-18 · **Enmienda:** ADR-005 §9 (la admisión y el dimensionamiento del pool cuentan los turnos hijos); ADR-011 §5 (reserva de presupuesto antes de abrirse en abanico) · **Depende de:** ADR-006 · **Issue:** aún no hay

## Resumen

Un enjambre es un abanico (*fan-out*) paralelo y acotado dentro de un turno de un orquestador: cuando el modelo del orquestador pide varias llamadas de delegación de ADR-006 en un mismo paso, se ejecutan al mismo tiempo. Eso es todo lo que es.

- **Topología.** Los hijos forman una estrella alrededor del orquestador. No hablan entre sí, y nada se ejecuta una vez terminado el turno.
- **Topes.** Tres topes acotan un enjambre: hijos por paso, hijos por turno y un semáforo de hijos de todo el proceso.
- **Admisión.** Los turnos hijos se ejecutan dentro del slot de admisión del padre, de modo que un enjambre no puede bloquear el servidor en un deadlock.
- **Presupuesto.** Se reserva antes del abanico y se liquida a medida que termina cada hijo, de modo que los hijos en paralelo no pueden superar el tope de un usuario.
- **Resultados.** El resultado de cada hijo vuelve como datos no confiables, y el modelo orquestador los agrega, informando los fallos parciales.

El kit aporta el arnés, los topes y las reglas de prompt. No entrena a un orquestador.

## Contexto

**La postura registrada.** "Ningún enjambre siempre activo por defecto" (`docs/architecture/agent-platform.md:69`). Este ADR la mantiene: un enjambre existe solo dentro de un turno que pidió uno.

**Hoy las llamadas a herramientas son secuenciales.** `_execute_tools` (`src/agents_system/agent/graph.py:617`) abre una `AsyncSession` por paso de herramientas y ejecuta las llamadas de ese paso en un bucle. Su docstring dice por qué: "una AsyncSession compartida no debe usarse de forma concurrente (no hay asyncio.gather aquí)". Varias llamadas de delegación en un paso se ejecutarían, por lo tanto, una tras otra.

**Con qué choca un abanico:**

- **Admisión.** El servidor admite como máximo `max_concurrent_turns` turnos (10 por defecto, `src/agents_system/config.py:267`; `TurnAdmissionLimiter`, `src/agents_system/services/admission.py:50`).
- **Dimensionamiento del pool.** El validador de configuración exige `database_pool_size + database_max_overflow >= max_concurrent_turns + 2` (`config.py:514-522`).
- **Presupuestos.** Los topes por usuario se verifican antes de cada llamada al modelo (ADR-011 §5), pero el consumo se escribe en el registro solo al final del turno (`_record_usage`, `graph.py:1917`). Los hijos que corren en paralelo no pueden ver el gasto de los demás.
- **Sin limitador de llamadas al modelo.** Nada limita la tasa de llamadas al modelo; un abanico las multiplica.
- **La auditoría y el consumo** no tienen correlación de delegación hasta que se aterrice ADR-006 D6.

**Orquestación entrenada frente a orquestación por prompt.** Algunos modelos de pesos abiertos están entrenados para orquestar enjambres grandes; un ejemplo público maneja hasta unos 100 sub-agentes. Esa habilidad viene del entrenamiento. Una biblioteca que sirve cualquier modelo solo puede aportar mecánica acotada y reglas de prompt explícitas, y debe seguir siendo segura cuando un modelo genérico abre un abanico de mala manera.

## Decisión

### D1 — Definición

- **Qué es un enjambre.** Un turno de orquestador emite varias llamadas de delegación (ADR-006 D1) en un solo paso del modelo, y se ejecutan de forma concurrente.
- **Topología en estrella en v1.** Los hijos no hablan entre sí, no comparten memoria y no ven la tarea de ningún otro hijo. Un hijo que delega a su vez lo hace bajo el límite de profundidad de ADR-006, y su propio abanico cuenta contra los mismos topes (D3).
- **Ningún enjambre siempre activo.** Los hijos viven durante una llamada de delegación. Nada persiste entre turnos salvo lo que registra ADR-006.

### D2 — Llamadas de delegación en paralelo

- **Una nueva bandera de `ToolSpec`.** `ToolSpec` incorpora `concurrency_safe: bool = False`. Una herramienta la activa solo cuando su conector no usa la sesión compartida del paso. El interceptor no pasa ninguna sesión compartida a un conector así.
- **Las herramientas de delegación la activan.** Cada hijo abre su propia sesión (ADR-006 D7), así que las herramientas de delegación de ADR-006 activan `concurrency_safe=True`.
- **El paso de herramientas se divide en dos.** `_execute_tools` ejecuta las llamadas seguras para concurrencia de un paso de forma concurrente en un grupo de tareas, acotado por D3. Ejecuta todas las demás llamadas en secuencia sobre la sesión compartida, como hoy.
- **Cada llamada conserva sus propias guardas.** Cada llamada concurrente conserva su propio `asyncio.timeout(tool_call_timeout_s)` y su propia auditoría y métricas.
- **Un hijo que falla nunca cancela a sus hermanos.** La tarea de cada hijo captura sus propias excepciones y las devuelve como su resultado `failed` (ADR-006 D7), de modo que ninguna excepción llega al grupo de tareas. Solo el timeout del turno, o la cancelación del padre, cancela a todos los hijos.
- **Orden.** Los resultados se agregan en el orden en que el modelo emitió las llamadas, sea cual sea el orden en que terminen, de modo que la transcripción es determinista.
- **Conteo.** Cada llamada de delegación cuenta como una llamada a herramienta contra `max_tool_calls`. Cada fallo cuenta hacia `max_tool_errors`.
- **Cancelación.** El timeout del turno cancela a todos los hijos que sigan en ejecución. Cada uno se cierra como describe ADR-006 D7.

### D3 — Topes

| Tope | Alcance | Valor propuesto por defecto | Al superar el tope |
|---|---|---|---|
| `max_parallel_children` | Un paso del modelo | 4 | Las llamadas que pasan del tope no se ejecutan; cada una recibe un resultado estructurado `refused/over_parallel_cap`, de modo que el modelo puede volver a llamar en su siguiente paso |
| `max_children_per_turn` | Un turno raíz, a todas las profundidades | 8 | `refused/over_turn_cap` |
| `max_concurrent_children` | El proceso | 8 | Un hijo espera un slot, dentro de su propio timeout de llamada a herramienta |

- **Dónde viven.** Los dos primeros son límites de ejecución: la definición puede ajustarlos a la baja y el despliegue fija su techo, como los límites de #278. El tercero es un ajuste del servidor junto a `max_concurrent_turns`.
- **Topes duros.** Los tres tienen topes duros en el código.
- **Ningún slot se retiene mientras se espera.** Un hijo que espera sus propias llamadas de delegación libera su slot de `max_concurrent_children` durante la espera, y vuelve a tomar un slot antes de su siguiente paso del modelo, dentro de su timeout de llamada a herramienta. Mientras espera no retiene ni un slot ni la sesión compartida de su paso. Solo los hijos en ejecución retienen slots, así que un abanico anidado no puede llenar el semáforo con hijos que esperan slots. Es la regla de D4 para los slots de admisión, un nivel más abajo.

### D4 — Admisión

- **Ningún slot de turno nuevo.** Los turnos hijos se ejecutan dentro del slot de admisión del padre y no toman ningún slot de `TurnAdmissionLimiter`. De lo contrario, diez padres esperando a sus hijos ocuparían los diez slots y provocarían un deadlock.
- **Qué los acota en cambio.** El semáforo de hijos de todo el proceso de D3.
- **Dimensionamiento del pool.** El validador del pool pasa a ser `pool_size + max_overflow >= max_concurrent_turns + max_concurrent_children + 2`, porque cada hijo en ejecución puede tener una sesión mientras el paso de su padre tiene otra. Un hijo que espera a sus propios hijos no tiene ninguna sesión (D3), así que la cuenta se sostiene a todas las profundidades.
- **Solo servidor.** El uso como biblioteca no tiene limitador ni validador. Allí solo se aplican los topes de D3.

### D5 — Presupuesto

- **Reservar antes del abanico.** Cuando el sujeto del turno raíz tiene topes (ADR-011 §5), el abanico reserva una estimación por hijo.
  - **La estimación.** Un `child_reservation_usd` configurado por el despliegue, o una estimación en tokens, por hijo.
  - **El techo.** Las reservas están limitadas por el presupuesto restante por usuario.
- **Admisión parcial.** Se ejecutan solo tantos hijos como cubra el presupuesto restante. El resto devuelve `refused/budget_reserved`.
- **Liquidar al terminar el hijo.** El consumo real de cada hijo reemplaza su reserva cuando termina, con éxito o con fallo, y los turnos que agotaron su tiempo conservan su cota inferior.
- **La liquidación sobrevive a la cancelación.** La escritura de la liquidación está protegida de la cancelación, de modo que un hijo cancelado por el timeout del turno (D2) igual se liquida.
- **Las reservas vencen.** Cada reserva lleva un vencimiento: el `total_execution_timeout_s` del turno raíz más un margen. Una reserva que sigue abierta después de su vencimiento, por una caída, una liquidación fallida o una sesión perdida, cuenta como consumo por su estimación en el período en que se hizo. Sale de la cuenta con el período diario o mensual del tope en vez de reducir para siempre el presupuesto del usuario.
- **Qué gana el registro.** Las operaciones `reserve` y `settle`, y la verificación del tope cuenta las reservas abiertas.
- **Por qué.** Esto cierra el sobrepaso que deja abierto un registro escrito solo al final del turno.
- **Qué topes.** Siguen la decisión de ADR-006 D6. Bajo su recomendación, los topes de la raíz cubren todo el árbol.

### D6 — Agregación

- **Los resultados son datos.** El resultado de cada hijo vuelve como su propio bloque de datos no confiables (ADR-006 D4), y el modelo orquestador los agrega en su siguiente paso.
- **Se permiten resultados parciales.** Cada hijo informa `ok` o `failed` con su motivo. Las reglas de prompt del orquestador (D9) le exigen decir qué partes fallaron en vez de disimularlas, lo que la capacidad existente de recuperación ante errores de herramienta ya prueba para herramientas individuales.
- **Sin fusión por la plataforma.** La plataforma nunca fusiona por sí misma las salidas de los hijos; fusionar es tarea del modelo.

### D7 — Observabilidad

- **El id del enjambre.** `swarm_id` es el id del grupo de delegación de un paso del padre. Cada hijo del paso lo lleva junto a su `delegation_id` en el consumo, la auditoría y los logs de turno.
- **Métricas.** Solo etiquetas acotadas, con `child` tomado del conjunto de aristas de tiempo de construcción:
  - un histograma de hijos por paso;
  - un contador de resultados de hijos por motivo;
  - un gauge de quienes esperan en el semáforo de hijos;
  - el tiempo que los hijos pasan esperando un slot.

### D8 — Primer caso de uso

> **Decisión del responsable (abierta):** qué caso de uso es el escenario de referencia. El caso de uso fija las reglas de prompt del orquestador y el escenario en vivo, así que conviene elegirlo antes de empezar la implementación.
>
> - **Generación de reportes en paralelo sobre `data-agent`.** El orquestador divide una pregunta de negocio de varias partes en consultas de reportes independientes, las ejecuta en paralelo y combina las respuestas. Corre sobre los backends de referencia de hoy, y su resultado se puede contrastar con datos fijos.
> - **Investigación multifuente.** Varios hijos investigan cada uno una fuente, y luego el orquestador compara. Necesita una herramienta de web fetch, que ADR-013 D5 aplaza, así que no puede ser el primero.
> - **Revisión de archivos en paralelo.** Cada hijo revisa archivos de un workspace e informa hallazgos. Necesita ADR-013 y, para quienes llaman sin confianza, ADR-012.
>
> **Recomendación:** generación de reportes en paralelo sobre `data-agent`. No necesita nada que no esté ya construido o planificado antes de la Ola 5, y es determinista de evaluar.

### D9 — Guía para el modelo

- **Un modelo genérico necesita reglas explícitas.** El prompt del orquestador las enuncia:
  - abrir un abanico solo para subtareas independientes;
  - nunca superar los topes;
  - dar a cada hijo una tarea autocontenida;
  - agregar solo lo que los hijos devolvieron;
  - nombrar cada parte que falló.
- **Dónde viven las reglas.** En el `role.md` del orquestador de referencia, de modo que quien adopta el kit las copia junto con el agente. El contrato base no cambia.
- **Fuera de alcance.** La orquestación de enjambres grandes que depende del entrenamiento.

## Consecuencias

- El abanico queda acotado de tres maneras, se admite sin deadlock y se paga antes de ejecutarse.
- `ToolSpec` gana una bandera. Toda herramienta existente conserva el comportamiento secuencial de hoy.
- El dimensionamiento del pool debe crecer con `max_concurrent_children`, y el arranque falla si no lo hace.
- El registro gana reservas, que los presupuestos por usuario también podrán usar más adelante para turnos únicos largos.
- Un modelo que abre mal el abanico recibe rechazos que puede leer, no descartes silenciosos.

## Alternativas consideradas

- **Hijos entre pares, o una pizarra compartida.** Rechazada para v1. Cada canal entre hijos es una nueva vía para instrucciones inyectadas, y una estrella mantiene al orquestador como único punto de agregación.
- **Turnos hijos que toman slots de admisión del servidor.** Rechazada: los padres que retienen slots mientras esperan a sus hijos caen en deadlock una vez que se toman todos los slots.
- **Una herramienta dedicada `swarm(tasks=[...])`.** Rechazada: duplica las herramientas y los grants por hijo de ADR-006, y oculta qué hijos se ejecutan.
- **Verificar presupuestos solo al terminar el hijo.** Rechazada: N hijos ven cada uno el mismo presupuesto restante y lo superan en conjunto.
- **Ejecutar de forma concurrente todas las llamadas a herramientas de un paso.** Rechazada: la `AsyncSession` por paso no debe compartirse de forma concurrente. Solo pueden correr en paralelo los conectores que no la usan.

## Entrega

| Fase | Alcance | Demuestra |
|---|---|---|
| 1 | `concurrency_safe`, el paso de herramientas dividido, los topes y rechazos de D3, resultados ordenados, cancelación | Pruebas offline con hijos con guion que duermen y fallan, donde los hermanos de un hijo que falla igual terminan; casos de la suite de mecanismo por cada tope |
| 2 | Admisión dentro del slot del padre, el semáforo de hijos, el validador del pool, reserva y liquidación de presupuesto | Pruebas de concurrencia, incluido un abanico anidado con el semáforo de hijos lleno, que termina sin un timeout; pruebas de integración del registro sobre Postgres, donde un hijo cancelado se liquida y una reserva huérfana vence en su propio período; `tests/test_live_load_phase3.py` |
| 3 | `swarm_id`, métricas, el caso de uso de referencia (D8), las reglas de prompt del orquestador, docs EN + ES | El escenario de composición en vivo del caso de uso elegido |

Los ítems de trabajo están en el [plan de capacidades de agentes](../delivery_es/agent-capabilities-plan.md).
