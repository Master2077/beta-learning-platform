"""Устанавливает зависимости проекта без локальных Windows-путей."""

import subprocess
import sys
import tomllib
from pathlib import Path


if __name__ == "__main__":
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    subprocess.run(
        [sys.executable, "-m", "pip", "install", *project["project"]["dependencies"]],
        check=True,
    )
