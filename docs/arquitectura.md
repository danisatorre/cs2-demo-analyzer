# Arquitectura

```
demo .dem → parser/ → metrics/ → db/ → api/ → interfaz (fase 3)
                 importer/ coordina el proceso en segundo plano
```

| Módulo | Responsabilidad |
| --- | --- |
| `parser/` | Único que usa awpy. Convierte una demo en `ParsedMatch`, con rondas limpias y SteamID como texto. |
| `metrics/` | Funciones puras sobre `ParsedMatch`. Definiciones en [metricas.md](metricas.md). |
| `db/` | Esquema, migraciones y consultas SQLite. |
| `importer/` | Cola de importación y proceso de análisis. |
| `api/` | FastAPI en 127.0.0.1. No calcula nada. |

## Datos

Están en `%LOCALAPPDATA%\CS2DemoAnalyzer` (o en la carpeta que indique `CS2DA_DATA_DIR`):

- `analyzer.db`: partidas, eventos, métricas por ronda, ajustes y cola.
- `positions/<sha256>.parquet`: posiciones a 8 muestras por segundo, alrededor de 1 MB por partida.
- `errores.log`: detalle de los errores inesperados al importar.

La versión del esquema está en `PRAGMA user_version`. Las migraciones publicadas no se editan: se añade otra.
Si cambia lo que se extrae o cómo se calcula, se sube `DATA_VERSION`: las partidas antiguas aparecen como
`outdated` y al reimportar la demo se sustituyen, conservando su id y la fecha corregida a mano.

## Importación

- Una demo cada vez, en un proceso aparte: la interfaz no se bloquea y la RAM se libera al terminar.
- Si una demo falla o su proceso muere, la cola sigue con la siguiente.
- Si la aplicación se cierra a medias, el trabajo se reanuda al volver a abrirla.
- El progreso avanza por etapas, porque awpy no informa del avance dentro de cada una.
- La demo solo se abre para leerla. Borrar una partida elimina su análisis, nunca el archivo.

## Seguridad de la API

Solo escucha en 127.0.0.1, exige un token aleatorio por sesión en `X-Token` y rechaza peticiones dirigidas a otro
host. Así, una página web abierta en el navegador no puede leer los datos ni importar archivos.
