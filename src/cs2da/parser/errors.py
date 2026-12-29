"""Errores de lectura con mensajes pensados para mostrarse al usuario."""


class DemoError(Exception):
    """La demo no se puede analizar."""


class NotADemoError(DemoError):
    """El archivo no es una demo de CS2."""


class DamagedDemoError(DemoError):
    """La demo está incompleta o dañada."""


class EmptyMatchError(DemoError):
    """La demo es válida, pero no contiene rondas terminadas."""
