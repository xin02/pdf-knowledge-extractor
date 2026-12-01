"""调度器：扫描输入、状态库断点续跑、逐本执行完整流水线。"""

import json
import traceback
from pathlib import Path

from chunker import chunk_markdown
from log_util import get_logger
from organizer import Organizer
from parser import ParseError, parse_pdf
from writer import render_note

log = get_logger(__name__)


class StateStore:
    """output/state.json —— 每个 PDF 的处理状态，支持断点续跑。"""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data: dict = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                log.warning("状态文件损坏，重建: %s", self.path)

    def is_done(self, pdf: Path) -> bool:
        return self.data.get(str(pdf), {}).get("status") == "ok"

    def mark(self, pdf: Path, status: str, **extra) -> None:
        import datetime as dt

        self.data[str(pdf)] = {"status": status, "finished_at": dt.datetime.now().isoformat(), **extra}
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )


def collect_pdfs(target: Path, recursive: bool) -> list[Path]:
    """收集目标路径下所有 PDF（单文件或目录）。"""
    if target.is_file():
        if target.suffix.lower() != ".pdf":
            raise ValueError(f"不是 PDF 文件: {target}")
        return [target]
    if target.is_dir():
        pattern = "**/*.pdf" if recursive else "*.pdf"
        pdfs = sorted(target.glob(pattern))
        return pdfs
    raise FileNotFoundError(f"路径不存在: {target}")


def process_one(
    pdf: Path,
    cfg: dict,
    organizer: Organizer,
    notes_dir: Path,
    raw_dir: Path,
) -> Path:
    """完整流水线：解析 -> 分块 -> LLM 整理 -> 写笔记。返回笔记路径。"""
    book_title = pdf.stem

    md_path, content = parse_pdf(pdf, raw_dir / book_title, cfg.get("parser", {}))

    max_chars = int(cfg.get("llm", {}).get("max_chunk_chars", 24000))
    chunks = chunk_markdown(content, max_chars)
    if not chunks:
        raise ParseError("解析结果为空，无法整理")

    parts = organizer.organize(book_title, chunks)

    notes_dir.mkdir(parents=True, exist_ok=True)
    note_path = notes_dir / f"{book_title}.md"
    note_path.write_text(
        render_note(book_title, str(pdf), parts, organizer.qa_enabled),
        encoding="utf-8",
    )
    log.info("✅ 笔记已生成: %s", note_path)
    # 返回 md 路径供状态记录
    return note_path


def run(target: Path, cfg: dict, organizer: Organizer, force: bool, recursive: bool) -> None:
    paths = cfg.get("paths", {})
    notes_dir = Path(paths.get("notes", "./output/notes"))
    raw_dir = Path(paths.get("raw", "./output/raw"))
    state = StateStore(Path(paths.get("state", "./output/state.json")))

    pdfs = collect_pdfs(target, recursive)
    if not pdfs:
        log.warning("未找到任何 PDF: %s", target)
        return
    log.info("共 %d 个 PDF 待处理", len(pdfs))

    ok = failed = skipped = 0
    for pdf in pdfs:
        pdf = pdf.resolve()
        if not force and state.is_done(pdf):
            log.info("⏭ 跳过（已完成）: %s", pdf.name)
            skipped += 1
            continue

        log.info("========== 开始: %s ==========", pdf.name)
        try:
            note = process_one(pdf, cfg, organizer, notes_dir, raw_dir)
            state.mark(pdf, "ok", note=str(note))
            ok += 1
        except Exception as e:  # noqa: BLE001 单本失败不阻断批量
            err = f"{type(e).__name__}: {e}"
            log.error("❌ 失败: %s —— %s", pdf.name, err)
            log.debug(traceback.format_exc())
            state.mark(pdf, "failed", error=err)
            failed += 1

    log.info("批量结束: 成功 %d / 失败 %d / 跳过 %d", ok, failed, skipped)
