from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import yaml
import yfinance as yf
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

T = TypeVar("T")


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "research_scope.yaml"


def load_config(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def configure_logging(name: str) -> logging.Logger:
    log_dir = ROOT / "outputs" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(log_dir / f"{name}.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


def setup_yfinance_cache() -> None:
    cache_dir = ROOT / ".cache" / "yfinance"
    cache_dir.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache_dir))


def archive_path(as_of: str, source: Path) -> Path:
    """Map a flat output path to its dated archive twin under outputs/archive/<as_of>/."""
    rel = source.resolve().relative_to(ROOT)
    return ROOT / "outputs" / "archive" / as_of / rel


def archive_file(as_of: str, source: Path) -> None:
    """Copy a single file into the dated archive, overwriting any prior copy."""
    import shutil

    if not source.exists():
        return
    target = archive_path(as_of, source)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def archive_dir(as_of: str, source_dir: Path) -> None:
    """Mirror an entire directory (files only, one level deep) into the dated archive."""
    if not source_dir.exists():
        return
    for child in source_dir.iterdir():
        if child.is_file():
            archive_file(as_of, child)


def retry_yf(fn: Callable[..., T]) -> Callable[..., T]:
    """Decorator: retry transient yfinance failures with exponential backoff."""
    return retry(
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1, min=1, max=20),
        retry=retry_if_exception_type((ConnectionError, TimeoutError, ValueError, OSError)),
        reraise=True,
    )(fn)
