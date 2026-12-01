"""MinerU 解析封装：调用 CLI 子进程，隔离崩溃，返回章节 Markdown。"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from log_util import get_logger

log = get_logger(__name__)


class ParseError(Exception):
    pass


def _find_mineru_cli() -> list[str]:
    """定位 mineru 可执行入口。"""
    exe = shutil.which("mineru")
    if exe:
        return [exe]
    # venv Scripts 目录兜底
    candidate = Path(sys.executable).parent / "mineru.exe"
    if candidate.exists():
        return [str(candidate)]
    raise ParseError(
        "未找到 mineru 命令。请先在项目 venv 中安装: pip install mineru[torch]"
    )


def _ensure_server(env_extra: dict | None = None) -> None:
    """确保 mineru 本地服务在运行；未运行则启动并等待就绪。"""
    cli = _find_mineru_cli()

    def _running() -> bool:
        r = subprocess.run(cli + ["server", "status"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return "运行中" in (r.stdout or "") or "PID" in (r.stdout or "")

    if _running():
        return

    log.info("mineru 服务未运行，自动启动...")
    env = {**os.environ, **(env_extra or {})}
    subprocess.run(cli + ["server", "start"], capture_output=True, text=True,
                   encoding="utf-8", errors="replace", env=env)

    for _ in range(30):  # 最多等 60s
        if _running():
            log.info("mineru 服务已就绪")
            return
        time.sleep(2)
    raise ParseError("mineru 服务启动后 60s 内未就绪，请手动检查: mineru server status")


def parse_pdf(pdf_path: Path, raw_dir: Path, cfg: dict) -> tuple[Path, str]:
    """解析单个 PDF，返回 (markdown 文件路径, markdown 内容)。"""
    pdf_path = pdf_path.resolve()
    raw_dir.mkdir(parents=True, exist_ok=True)

    _ensure_server()

    timeout = int(cfg.get("timeout_seconds", 7200))
    max_wait_retries = int(cfg.get("server_ready_retries", 6))

    # MinerU 4.x: mineru parse <path> --tier X -p all -o <输出.md 文件路径>
    # -p all 必须显式指定（默认只解析前 10 页）；-o 是文件而非目录；
    # --wait 是 CLI 内联等待上限（默认 60s），整本书远不够，须显式给足
    out_file = raw_dir / f"{pdf_path.stem}.md"
    cmd = _find_mineru_cli() + [
        "parse",
        str(pdf_path),
        "--tier", cfg.get("tier", "standard"),
        "-p", cfg.get("pages", "all"),
        "-o", str(out_file),
        "--wait", str(max(timeout - 60, 300)),
    ]
    log.info("MinerU 解析开始: %s", pdf_path.name)
    log.debug("命令: %s", " ".join(cmd))

    for attempt in range(max_wait_retries + 1):
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise ParseError(f"MinerU 解析超时（>{timeout}s）: {pdf_path.name}") from e

        if proc.returncode == 0:
            break

        combined = (proc.stderr or "") + (proc.stdout or "")
        # 服务进程在但解析引擎（模型）未加载完，或同文档解析仍在进行：等待后重试
        if ("not ready" in combined or "未就绪" in combined or "仍在进行中" in combined) and attempt < max_wait_retries:
            wait = 30
            log.info("MinerU 引擎未就绪（冷启动加载模型中），%ds 后重试（%d/%d）",
                     wait, attempt + 1, max_wait_retries)
            time.sleep(wait)
            continue
        raise ParseError(f"MinerU 退出码 {proc.returncode}: {pdf_path.name}\n{combined[-2000:]}")

    if not out_file.exists() or out_file.stat().st_size == 0:
        raise ParseError(f"MinerU 未产出 Markdown: {out_file}")

    content = out_file.read_text(encoding="utf-8", errors="replace")
    log.info("MinerU 解析完成: %s（%d 字符）", pdf_path.name, len(content))
    return out_file, content
