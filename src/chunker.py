"""分块器：按 Markdown 标题层级切章，超长章节滑窗切分。"""

import re
from dataclasses import dataclass, field

from log_util import get_logger

log = get_logger(__name__)

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass
class Chunk:
    """一个待整理文本块。"""

    chapter: str          # 所属章节标题（无标题文档用 "全文"）
    index: int            # 章内块序号（从 1 开始）
    total: int            # 章内总块数
    content: str          # 块正文（含子标题结构）


@dataclass
class _Section:
    title: str
    parts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.parts).strip()


def split_into_sections(md: str) -> list[_Section]:
    """按文档中实际存在的最高标题层级切章（H1 优先，无 H1 则用 H2，依此类推）。"""
    levels = [len(m.group(1)) for line in md.splitlines() if (m := _HEADING.match(line))]
    split_level = min(levels) if levels else 0

    sections: list[_Section] = []
    current: _Section | None = None

    for line in md.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group(1)) == split_level:
            current = _Section(title=m.group(2).strip())
            sections.append(current)
        else:
            if current is None:
                current = _Section(title="全文")
                sections.append(current)
            current.parts.append(line)

    result = [s for s in sections if s.text]
    if not result:
        result = [_Section(title="全文", parts=[md])]
    return result


def _split_long_text(text: str, max_chars: int) -> list[str]:
    """段落边界优先的滑窗切分，重叠约 200 字符。"""
    if len(text) <= max_chars:
        return [text]

    paragraphs = text.split("\n")
    pieces: list[str] = []
    buf: list[str] = []
    size = 0
    for para in paragraphs:
        if size + len(para) + 1 > max_chars and buf:
            pieces.append("\n".join(buf))
            # 保留尾部作为重叠上下文
            tail = "\n".join(buf)[-200:]
            buf = [tail] if tail.strip() else []
            size = len(buf[0]) if buf else 0
        buf.append(para)
        size += len(para) + 1
    if buf:
        pieces.append("\n".join(buf))
    return pieces


def chunk_markdown(md: str, max_chunk_chars: int) -> list[Chunk]:
    """Markdown -> 章节化文本块列表。"""
    chunks: list[Chunk] = []
    for section in split_into_sections(md):
        pieces = _split_long_text(section.text, max_chunk_chars)
        for i, piece in enumerate(pieces, 1):
            chunks.append(
                Chunk(chapter=section.title, index=i, total=len(pieces), content=piece)
            )
    log.info(
        "分块完成: %d 章 / %d 块（单块上限 %d 字符）",
        len(split_into_sections(md)),
        len(chunks),
        max_chunk_chars,
    )
    return chunks
