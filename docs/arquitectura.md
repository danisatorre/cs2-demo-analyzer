# Arquitectura

```
demo .dem → parser/ → metrics/ → db/ → api/ → frontend/ (React), dentro de desktop/
                 importer/ coordina el proceso en segundo plano
```

| Módulo | Responsabilidad |
| --- | --- |
| `parser/` | Único que usa awpy. Convierte una demo en `ParsedMatch`, con rondas limpias y SteamID como texto. |
| `metrics/` | Funciones puras sobre `ParsedMatch`. Definiciones en [metricas.md](metricas.md). |
| `maps/` | Descarga de radares y geometría 3D, paso de coordenadas del juego a la imagen y líneas de visión. |
| `db/` | Esquema, migraciones y consultas SQLite. |
| `importer/` | Cola de importación y proceso de análisis. |
| `api/` | FastAPI en 127.0.0.1. No calcula nada. También sirve la interfaz compilada (`src/cs2da/web`). |
| `desktop/` | Ventana WebView2 con pywebview, diálogos de Windows y una sola instancia por carpeta de datos. |
| `frontend/` | React y TypeScript. Solo muestra lo que devuelve la API. |

## Datos

Están en `%LOCALAPPDATA%\CS2DemoAnalyzer` (o en la carpeta que indique `CS2DA_DATA_DIR`):

- `analyzer.db`: partidas, eventos, métricas por ronda, ajustes y cola.
- `positions/<sha256>.parquet`: posiciones a 8 muestras por segundo, alrededor de 1 MB por partida.
- `positions/<sha256>.aim.parquet`: atacante y víctima tick a tick en los 3 s previos al primer disparo de cada
  enfrentamiento, alrededor de 1 MB por partida.
- `analyzer.db` guarda también el recorrido de cada granada (16 puntos por segundo) y dónde y cuánto actúa.
- `maps/`: radares, calibración y geometría 3D, descargados una vez de awpy-data cuando el usuario lo pide.
- `errores.log`: detalle de los errores inesperados al importar.

La versión del esquema está en `PRAGMA user_version`. Las migraciones publicadas no se editan: se añade otra.
Si cambia lo que se extrae o cómo se calcula, se sube `DATA_VERSION`: las partidas antiguas aparecen como
`outdated` y al reimportar la demo se sustituyen, conservando su id y la fecha corregida a mano.

El índice de sospecha no se guarda: se calcula al abrir la pestaña (1 o 2 s) y se recuerda hasta cerrar la aplicación,
porque depende de si está descargada la geometría.

## Importación

- Una demo cada vez, en un proceso aparte: la interfaz no se bloquea y la RAM se libera al terminar.
- Si una demo falla o su proceso muere, la cola sigue con la siguiente.
- Si la aplicación se cierra a medias, el trabajo se reanuda al volver a abrirla.
- El progreso avanza por etapas, porque awpy no informa del avance dentro de cada una.
- La demo solo se abre para leerla. Borrar una partida elimina su análisis, nunca el archivo.

## Arrastrar archivos

Una página web no puede conocer la ruta de un archivo arrastrado. WebView2 se la da a Python, que la reenvía a la
página con el evento `demos-dropped`; a partir de ahí se importa igual que con los botones.

## Ejecutable

`scripts/construir.ps1` compila la interfaz y crea `dist/` con PyInstaller (`packaging/cs2da.spec`).

- **En carpeta, no en un solo archivo:** un único `.exe` se descomprimiría entero en cada arranque y en cada
  importación, que usa un proceso nuevo.
- **`CS2 Demo Analyzer.exe.config`:** Windows marca lo que se extrae de un `.zip` descargado, y .NET se niega a cargar
  las DLL marcadas. Sin ese archivo la ventana no abre.
- **WebView2:** viene con Windows 11 y no se incluye. Si falta, la aplicación lo dice al arrancar.
- **Sin firmar:** Windows SmartScreen avisa la primera vez. Evitarlo exige un certificado de pago.

## Seguridad de la API

Solo escucha en 127.0.0.1, exige un token aleatorio por sesión en `X-Token` y rechaza peticiones dirigidas a otro
host. Así, una página web abierta en el navegador no puede leer los datos ni importar archivos.
