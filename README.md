# CS2 Demo Analyzer

Aplicación de escritorio para Windows 11 que analiza demos (`.dem`) de Counter-Strike 2 y te enseña en qué fallas.
Todo se procesa en tu equipo.

![Repetición 2D de una ronda, con economía y sucesos](docs/capturas/rondas.png)

## Qué hace

- **Resumen:** K/D/A, ADR, KAST, headshots, primeras kills, trades y clutches, en total y por bando.
- **Consejos:** de 3 a 5 puntos de mejora por partida, con reglas claras, sin IA. Cada uno muestra los datos y las
  rondas que lo justifican, y avisa si la muestra es pequeña.
- **Duelos:** contra cada rival, por arma y por distancia.
- **Rondas:** economía, kills, bomba o rehenes, y repetición 2D con pausa y velocidad.
- **Mapa:** mapas de calor de posiciones, kills y muertes, también en mapas de dos niveles.
- **Granadas:** lanzamientos, daño y cegados.
- **Sospecha:** índice de 0 a 100 de cuánto se sale cada jugador de lo normal, con su tiempo de reacción en verde o
  rojo y las jugadas que conviene revisar. [No es una probabilidad ni una prueba](docs/metricas.md#sospecha).
- **Evolución:** tus partidas por fecha y mapa, y los fallos que se repiten.

| Consejos | Mapa de calor |
| --- | --- |
| ![Consejos de una partida](docs/capturas/consejos.png) | ![Mapa de calor de posiciones](docs/capturas/mapa.png) |

![Evolución partida a partida y por mapa](docs/capturas/evolucion.png)

*Capturas de partidas reales con los nombres cambiados.*

## Usar la aplicación

No hace falta instalar Python, Node.js ni nada más.

1. Extrae **toda** la carpeta de `CS2-Demo-Analyzer-<versión>.zip`.
2. Abre `CS2 Demo Analyzer.exe`. Como no está firmado, Windows puede avisar: **Más información → Ejecutar de todas
   formas**.
3. Arrastra tus demos, o una carpeta con ellas, y elige quién eres. Cada una tarda unos segundos.
4. La primera vez que abras **Mapa** o **Rondas**, descarga los radares (unos 3 MB). En **Sospecha**,
   la geometría 3D de los mapas (unos 47 MB). Es lo único que usa internet.

En CS2, tus demos se descargan desde el historial de partidas.

### Privacidad y seguridad

- Solo lee archivos `.dem`. No lee la memoria del juego, no inyecta nada y no interactúa con el proceso de CS2.
- No modifica ni borra las demos originales.
- Los datos se quedan en `%LOCALAPPDATA%\CS2DemoAnalyzer`. Para desinstalar, borra esa carpeta y la del programa.

### Limitaciones

- Las métricas propias pueden diferir algo de las del juego. Está medido y explicado en
  [Contraste con el juego](docs/metricas.md#contraste-con-el-juego).
- No se ha podido probar con demos reales de prórrogas, bots, Vertigo ni Train.
- El índice de sospecha no se ha podido contrastar con tramposos confirmados, solo con trampas simuladas.
- La demo no guarda la fecha: se estima y se puede corregir a mano.

## Desarrollo

Requiere Windows 11, [Node.js](https://nodejs.org/) y [uv](https://docs.astral.sh/uv/), que instala Python 3.12 y las
dependencias.

```powershell
npm --prefix frontend ci
npm --prefix frontend run build   # compila la interfaz; repítelo si cambia frontend/
uv run cs2da-app
```

| Tarea | Comando |
| --- | --- |
| Crear el ejecutable y el `.zip` en `dist\` | `powershell -ExecutionPolicy Bypass -File scripts\construir.ps1` |
| Tests de Python (los de demos reales usan `.\demos`) | `uv run pytest` |
| Tests de la interfaz | `npm --prefix frontend test` |
| Analizar demos por consola | `uv run cs2da demos -j "TU NOMBRE"` |
| Comparar con los contadores del juego | `uv run cs2da demos --validar` |
| Probar la API en el navegador | `uv run cs2da-servidor` |

`cs2da-servidor` muestra una dirección y un token: abre la dirección, pulsa **Authorize** y pega el token. Esa página
necesita internet; la API no.

Para desarrollar la interfaz con recarga automática, arranca la API con `--puerto 8765`, ejecuta
`npm --prefix frontend run dev` y abre `http://localhost:5173/?token=<token>`. Ahí no funciona elegir ni arrastrar
archivos, porque depende de la ventana de escritorio.

### Tecnologías

Python 3.12, [awpy](https://github.com/pnxenopoulos/awpy), Polars, FastAPI, SQLite, React, TypeScript, Vite, pywebview
y PyInstaller.

- [Arquitectura, datos y seguridad](docs/arquitectura.md)
- [Definición de las métricas y contraste con el juego](docs/metricas.md)

## Créditos

Los radares vienen de [awpy-data](https://github.com/pnxenopoulos/awpy-data) y son propiedad de Valve; el programa no
los incluye. Este proyecto no está afiliado a Valve ni cuenta con su respaldo. Counter-Strike es una marca de Valve
Corporation.
