# CS2 Demo Analyzer

Analiza demos (`.dem`) de Counter-Strike 2 para ver en qué fallas. Solo lee archivos: nunca interactúa con el juego.

> En desarrollo. Fase 2 de 7: base de datos, cola de importación y API.

## Uso

Requiere [uv](https://docs.astral.sh/uv/), que instala Python 3.12 y las dependencias.

```powershell
uv sync
uv run cs2da demos                              # todas las demos de una carpeta
uv run cs2da demos\partida.dem -j "TU NOMBRE"   # bandos, duelos y granadas de un jugador
uv run cs2da demos --validar                    # compara con los contadores del juego
uv run pytest                                   # tests; los de demos reales usan .\demos
```

### API local

```powershell
uv run cs2da-servidor
```

Muestra una dirección y un token. Abre la dirección, pulsa **Authorize**, pega el token y prueba cualquier petición.
Esa página de pruebas necesita conexión a internet; la API no.

## Documentación

- [Arquitectura, datos y seguridad](docs/arquitectura.md)
- [Definición de las métricas y contraste con el juego](docs/metricas.md)
