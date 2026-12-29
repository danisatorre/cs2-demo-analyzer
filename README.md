# CS2 Demo Analyzer

Analiza demos (`.dem`) de Counter-Strike 2 para ver en qué fallas. Solo lee archivos: nunca interactúa con el juego.

> En desarrollo. Fase 1 de 7: parser y métricas por consola.

## Uso

Requiere [uv](https://docs.astral.sh/uv/), que instala Python 3.12 y las dependencias.

```powershell
uv sync
uv run cs2da demos                              # todas las demos de una carpeta
uv run cs2da demos\partida.dem -j "TU NOMBRE"   # bandos, duelos y granadas de un jugador
uv run cs2da demos --validar                    # compara con los contadores del juego
uv run pytest                                   # tests; los de demos reales usan .\demos
```

## Documentación

- [Definición de las métricas y contraste con el juego](docs/metricas.md)
