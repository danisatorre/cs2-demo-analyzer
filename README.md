# CS2 Demo Analyzer

Analiza demos (`.dem`) de Counter-Strike 2 para ver en qué fallas. Solo lee archivos: nunca interactúa con el juego.

> En desarrollo. Fase 4 de 7: mapas de calor y granadas.

## Uso

Requiere Windows 11, [Node.js](https://nodejs.org/) y [uv](https://docs.astral.sh/uv/), que instala Python 3.12 y
las dependencias.

```powershell
npm --prefix frontend ci
npm --prefix frontend run build   # compila la interfaz; repítelo si cambia frontend/
uv run cs2da-app
```

Arrastra a la ventana una o varias demos, o una carpeta, y elige quién eres.

La primera vez que abras la pestaña **Mapa** se descargan los radares (unos 3 MB). Es lo único que necesita internet.
Vienen de [awpy-data](https://github.com/pnxenopoulos/awpy-data), son propiedad de Valve y no se incluyen aquí.

### Consola y tests

```powershell
uv run cs2da demos                              # todas las demos de una carpeta
uv run cs2da demos\partida.dem -j "TU NOMBRE"   # bandos, duelos y granadas de un jugador
uv run cs2da demos --validar                    # compara con los contadores del juego
uv run pytest                                   # tests; los de demos reales usan .\demos
npm --prefix frontend test                      # tests de la interfaz
```

### API local

```powershell
uv run cs2da-servidor
```

Muestra una dirección y un token. Abre la dirección, pulsa **Authorize**, pega el token y prueba cualquier petición.
Esa página de pruebas necesita conexión a internet; la API no.

Para desarrollar la interfaz con recarga automática, arranca la API con `--puerto 8765`, ejecuta
`npm --prefix frontend run dev` y abre `http://localhost:5173/?token=<token>`. Ahí no funciona elegir ni arrastrar
archivos, porque depende de la ventana de escritorio.

## Documentación

- [Arquitectura, datos y seguridad](docs/arquitectura.md)
- [Definición de las métricas y contraste con el juego](docs/metricas.md)
