"""日志工具：控制台 + 文件双输出。"""

import logging
import sys
from pathlib import Path

_FMT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
_configured = False


def setup_logging(log_dir: Path, level: int = logging.INFO) -> None:
    """初始化全局日志，幂等。"""
    global _configured
    if _configured:
        return
    log_dir.mkdir(parents=True, exist_ok=True)
    handlers = [
        logging.StreamHandler(sys.stderr),
        logging.FileHandler(log_dir / "run.log", encoding="utf-8"),
    ]
    logging.basicConfig(level=level, format=_FMT, handlers=handlers, force=True)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
