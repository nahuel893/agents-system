# Registros de decisiones de arquitectura

Todos los ADR de este repositorio, con su estado y el lugar donde se sigue su decisión. Un ADR registra una decisión, por qué se tomó y qué cambia; el código y los documentos de funcionalidades dicen cómo se usa la decisión.

## Índice

| ADR | Título | Estado | Issue | Documento |
|---|---|---|---|---|
| 001 | Topología del runtime | Aceptado | — (tarea D-029) | [adr-001](adr-001-runtime-topology.md) |
| 002 | Modelo de agentes y capacidades | Aceptado, implementación pendiente por ítem | — (los ítems se corresponden con issues) | [adr-002](adr-002-agent-model-and-capabilities.md) |
| 003 | Jerarquía de permisos | Aceptado | — | [adr-003](adr-003-permission-hierarchy.md) |
| 004 | Agentes personalizados con enfoque de biblioteca | Aceptado | — | [adr-004](adr-004-library-first-agents.md) |
| 005 | Hoja de ruta de seguridad operativa y gobernanza | Propuesto | — | [adr-005](adr-005-operational-safety-roadmap.md) |
| 006 | Delegación entre agentes (sub-agentes) | Propuesto | #170 | [adr-006](adr-006-agent-delegation.md) |
| 007 | Herramienta SQL de solo lectura | Aceptado | #80 | [adr-007](adr-007-read-only-sql-tool.md) |
| 008 | Soporte del Model Context Protocol (MCP) | Propuesto, en el PR #160, sin fusionar | #159 | Aún no está en `main` |
| 009 | Versionado de agentes y un ciclo de desarrollo por agente | Propuesto, en el PR #191, sin fusionar | #189 | Aún no está en `main` |
| 010 | Evals por capacidad, con los roles predefinidos como agentes de referencia | Aceptado | #219 | [adr-010](adr-010-capability-evals-and-reference-agents.md) |
| 011 | Alcance por usuario final: sujeto del turno, datos por usuario, presupuestos y acciones proactivas | Aceptado | #253 | [adr-011](adr-011-end-user-scope.md) |
| 012 | Ejecución de código confinada y workspaces por sujeto | Propuesto | #284 | [adr-012](adr-012-confined-code-execution.md) |
| 013 | Herramientas de workspace: herramientas incorporadas de archivos y comandos | Propuesto | aún no hay | [adr-013](adr-013-workspace-tools.md) |
| 014 | Enjambres de agentes | Propuesto | aún no hay | [adr-014](adr-014-agent-swarms.md) |
| 015 | La interfaz de línea de comandos | Propuesto | #312 | [adr-015](adr-015-command-line-interface.md) |

Cada ADR tiene un gemelo en inglés con el mismo nombre de archivo bajo [`docs/architecture/`](../architecture/).

## Números

- **Reservados antes de escribir.** Un issue puede reservar un número antes de que exista el ADR, como #170 hizo con el 006 y #284 con el 012. Un número reservado nunca se reutiliza para otra cosa.
- **Propuestos en una rama.** El 008 y el 009 están tomados por sus pull requests abiertos, aunque sus archivos no estén en `main`.
- **El siguiente número libre** es uno más que el número más alto de la tabla o reservado por un issue. Cuando este índice se actualizó por última vez, era el 016. Al tomar un número, agregar su fila, para que la tabla siga siendo la fuente.

## Convenciones

- **La plantilla.** La línea 1 es `# ADR-NNN — Título`. La línea 3 es la línea de estado: `**Estado:** … · **Fecha:** … · **Enmienda:** … · **Issue:** #N`. Las secciones son Resumen, Contexto, Decisión, Consecuencias, Alternativas consideradas y Entrega.
- **Numeración dentro de un ADR.** Los ADR más nuevos numeran sus ítems de decisión `D1`, `D2`, …. ADR-002 numera sus ítems globalmente, de A.1 a H.34, y una referencia a uno nombra ambos, como "ADR-002 C.11".
- **Citas.** `#NN` es un issue o un pull request. Un hash entre comillas invertidas es un commit.
- **Notas de enmienda.** Un ADR que cambia a uno anterior lista los ítems cambiados en su línea `Enmienda:`. Cada ítem enmendado recibe una cita en bloque al comienzo: `> **Enmendado por ADR-0NN:** …`. Una nota de un ADR Propuesto dice "(Propuesto)" hasta que el responsable lo acepte.
- **Decisiones del responsable.** Una decisión que el responsable aún no tomó se marca como `> **Decisión del responsable (abierta):** …`, con las opciones, sus compensaciones y una recomendación. El resto del ADR se escribe para sostenerse bajo la recomendación.
- **Aceptación.** El responsable acepta un ADR. Su línea de estado gana entonces la fecha, y sus decisiones abiertas se resuelven como queda registrado.
