# El comando `agents`

*Llega en el próximo release.* Al instalar `agents-system` se instala una herramienta de línea de comandos, `agents`, de modo que no hace falta conocer la ruta de un módulo ni escribir Python para ejecutar la plataforma.

```bash
agents --help
agents --version
agents serve --agents-root ./agents --port 8000
```

## Dos nombres

El paquete instala el mismo comando dos veces: `agents` y `agents-system`. Usá `agents`. El alias existe porque otro paquete del mismo entorno también puede instalar un comando `agents`, y entonces gana uno de los dos; `agents-system` siempre llega a este. `python -m agents_system` también lo ejecuta.

## Liviano por diseño

La CLI se construye sobre `argparse` de la biblioteca estándar, así que el núcleo no suma ninguna dependencia. Cada subcomando se carga solo cuando lo ejecutás: `agents --help` e `import agents_system` no importan ningún paquete opcional. Un subcomando cuyo extra no está instalado se detiene con el mensaje habitual que nombra el extra (por ejemplo `agents-system[server]`) y un código de salida distinto de cero, sin traceback. Ver [Extras](library-usage.md#extras).

## `agents serve`

Ejecuta la app servida (la API HTTP, el adaptador compatible con OpenAI y los canales) con uvicorn. Necesita el extra `server` y lanza exactamente lo que antes lanzaba `uvicorn agents_system.main:app`, construido por `agents_system.server:get_application`.

```bash
agents serve [--agents-root DIR] [--host HOST] [--port PORT]
             [--workers N] [--reload] [--log-level LEVEL]
```

| Flag | Valor por defecto | Significado |
|---|---|---|
| `--agents-root DIR` | sin definir | El directorio que contiene las carpetas de los agentes. Define `AGENTS_ROOT` para el proceso (ver abajo). Debe existir; una ruta relativa se convierte en absoluta. |
| `--host HOST` | `127.0.0.1` | Dirección de escucha. Usá `0.0.0.0` para aceptar conexiones externas. |
| `--port PORT` | `8000` | Puerto de escucha. |
| `--workers N` | un proceso | Cantidad de procesos worker. Al menos 1. |
| `--reload` | desactivado | Reinicia al cambiar los archivos fuente. Es para desarrollo; uvicorn ignora `--workers` mientras recarga. |
| `--log-level LEVEL` | `info` | Uno de `critical`, `error`, `warning`, `info`, `debug`, `trace`. |

`--agents-root` no agrega una vía de configuración nueva. La app lee `AGENTS_ROOT` de sus settings, y el flag define esa variable antes de que arranque uvicorn, de modo que el supervisor de recarga y los workers la heredan. Todo lo demás, como `AGENT_REGISTRATIONS` (las entradas `folder:<nombre>` se resuelven bajo la raíz), `REGISTRY_FACTORY`, `DATABASE_URL` y los settings de los canales, se sigue leyendo del entorno o de `.env`, como en [Despliegue](deployment.md).

```bash
# Desarrollo
agents serve --agents-root ./agents --reload

# Producción
agents serve --agents-root /srv/agents --host 0.0.0.0 --workers 4
```

La app siempre se le pasa a uvicorn como una cadena de importación (una fábrica de app), que es lo que exigen `--workers` y `--reload`.

## Lo que viene

Estos subcomandos se siguen en #312 y todavía no están disponibles:

- `agents check <agente>`: a qué se resuelve un agente, qué herramientas quedan equipadas y cuáles se deniegan, y por qué.
- `agents chat <agente>`: una conversación interactiva en la terminal.
- `agents db upgrade` (y `agents db current`): aplicar las migraciones desde un wheel instalado.
