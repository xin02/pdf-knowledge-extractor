"""pdf-knowledge-extractor 主入口。

用法:
  python main.py run <PDF 文件或目录>            # 单本或批量
  python main.py run ./input --recursive         # 递归扫描子目录
  python main.py run <...> --force               # 强制重跑（忽略已完成状态）
  python main.py run <...> --no-qa               # 本次不生成复习问答
  python main.py check                           # 检查环境（torch/GPU/mineru/LLM key）
"""

import argparse
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

# 保证 src 目录可导入
sys.path.insert(0, str(Path(__file__).parent / "src"))

from dispatcher import run  # noqa: E402
from log_util import get_logger, setup_logging  # noqa: E402

log = get_logger(__name__)


def load_config() -> dict:
    with open(Path(__file__).parent / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def make_organizer(cfg: dict, qa_override: bool | None):
    from organizer import Organizer

    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("LLM_MODEL", "deepseek-chat")
    if not api_key:
        sys.exit("错误: 未配置 LLM_API_KEY。请复制 .env.example 为 .env 并填入 key。")

    llm_cfg = dict(cfg.get("llm", {}))
    if qa_override is True:
        llm_cfg["qa_enabled"] = False
    log.info("LLM: model=%s base_url=%s", model, base_url)
    return Organizer(api_key, base_url, model, llm_cfg)


def cmd_run(args) -> None:
    cfg = load_config()
    setup_logging(Path(cfg.get("paths", {}).get("logs", "./logs")))
    target = Path(args.target)
    organizer = make_organizer(cfg, qa_override=args.no_qa)
    run(target, cfg, organizer, force=args.force, recursive=args.recursive)


def cmd_check(_args) -> None:
    cfg = load_config()
    setup_logging(Path(cfg.get("paths", {}).get("logs", "./logs")))
    log.info("--- 环境检查 ---")

    try:
        import torch

        log.info("torch %s ｜ CUDA: %s", torch.__version__, torch.cuda.is_available())
        if torch.cuda.is_available():
            log.info("GPU: %s", torch.cuda.get_device_name(0))
    except ImportError:
        log.error("torch 不可用（.pth 本地引用是否失效？）")

    from parser import _find_mineru_cli

    try:
        log.info("mineru CLI: %s", " ".join(_find_mineru_cli()))
    except Exception as e:  # noqa: BLE001
        log.error("%s", e)

    key = os.getenv("LLM_API_KEY")
    if key:
        log.info("LLM_API_KEY 已配置 ｜ model=%s", os.getenv("LLM_MODEL", "deepseek-chat"))
    else:
        log.warning("LLM_API_KEY 未配置（复制 .env.example 为 .env）")


def main() -> None:
    load_dotenv(Path(__file__).parent / ".env")
    ap = argparse.ArgumentParser(prog="pdf-knowledge-extractor")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="处理 PDF（单本或目录）")
    p_run.add_argument("target", help="PDF 文件或目录路径")
    p_run.add_argument("-r", "--recursive", action="store_true", help="递归扫描子目录")
    p_run.add_argument("-f", "--force", action="store_true", help="强制重跑已完成项")
    p_run.add_argument("--no-qa", action="store_true", help="不生成复习问答")
    p_run.set_defaults(func=cmd_run)

    p_chk = sub.add_parser("check", help="环境自检")
    p_chk.set_defaults(func=cmd_check)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
