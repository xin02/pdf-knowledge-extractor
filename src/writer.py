"""笔记渲染：组装最终 .md 知识笔记。"""

import datetime as _dt


def render_note(book_title: str, source: str, parts: dict, qa_enabled: bool) -> str:
    lines: list[str] = []
    lines.append(f"# 《{book_title}》知识笔记")
    lines.append("")
    lines.append(
        f"> 来源: `{source}` ｜ 生成时间: {_dt.datetime.now():%Y-%m-%d %H:%M} ｜ "
        "由 PDF 解析 + 大模型整理自动生成"
    )
    lines.append("")

    lines.append("## 📖 全书概要")
    lines.append("")
    lines.append(parts["overview"])
    lines.append("")

    lines.append("---")
    lines.append("")
    for chapter, summary in parts["chapters"].items():
        lines.append(f"## 📑 {chapter}")
        lines.append("")
        lines.append(summary)
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 📚 术语表")
    lines.append("")
    lines.append(parts["glossary"])
    lines.append("")

    if qa_enabled and parts.get("qa"):
        lines.append("---")
        lines.append("")
        lines.append("## ❓ 复习问答")
        lines.append("")
        lines.append(parts["qa"])
        lines.append("")

    return "\n".join(lines)
