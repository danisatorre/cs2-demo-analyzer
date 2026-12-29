"""Reúne las licencias de lo que se distribuye con el ejecutable en un solo archivo de texto."""

import re
import sys
from importlib.metadata import Distribution, PackageNotFoundError, distribution
from pathlib import Path

ROOT = Path(__file__).parent.parent
NODE = ROOT / "frontend" / "node_modules"
IS_LICENSE = re.compile(r"(licen[cs]e|copying|notice|authors)[^/\\]*$", re.IGNORECASE)


def runtime(name: str, found: dict[str, Distribution]) -> dict[str, Distribution]:
    """Las dependencias de un paquete, y las de ellas, sin las de desarrollo ni las opcionales."""
    try:
        package = distribution(name)
    except PackageNotFoundError:  # solo hace falta en otro sistema operativo
        return found
    key = re.sub(r"[-_.]+", "-", package.name).lower()
    if key not in found:
        found[key] = package
        for requirement in package.requires or []:
            if "extra ==" not in requirement:
                runtime(re.match(r"[\w.-]+", requirement).group(), found)
    return found


def python_packages() -> list[tuple[str, str]]:
    result = []
    for name, package in sorted(runtime("cs2-demo-analyzer", {}).items()):
        if name == "cs2-demo-analyzer":
            continue
        texts = [f.read_text(encoding="utf-8") for f in package.files or [] if IS_LICENSE.search(str(f))]
        meta = package.metadata
        declared = meta.get("License-Expression") or meta.get("License") or "sin texto; consulta la web del proyecto"
        result.append((f"{package.name} {package.version}", "\n\n".join(texts) or declared))
    return result


def web_packages() -> list[tuple[str, str]]:
    names = ("react", "react-dom", "scheduler", "@fontsource-variable/archivo")
    return [
        (name, "\n\n".join(f.read_text(encoding="utf-8") for f in (NODE / name).iterdir() if IS_LICENSE.search(f.name)))
        for name in names
    ]


def main() -> None:
    python = (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8")
    entries = [("Python", python), *python_packages(), *web_packages()]
    empty = [name for name, text in entries if not text.strip()]
    if empty:
        sys.exit(f"Falta la licencia de: {', '.join(empty)}")
    line = "=" * 80
    text = "\n\n".join(f"{line}\n{name}\n{line}\n\n{text.strip()}" for name, text in entries)
    Path(sys.argv[1]).write_text(text + "\n", encoding="utf-8")
    print(f"{len(entries)} licencias")


if __name__ == "__main__":
    main()
