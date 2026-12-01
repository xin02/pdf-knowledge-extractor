"""LLM 整理器：块级提炼 -> 章级汇总 -> 全书汇总（概要/术语表/Q&A）。"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from openai import OpenAI

from chunker import Chunk
from log_util import get_logger

log = get_logger(__name__)


class Organizer:
    def __init__(self, api_key: str, base_url: str, model: str, llm_cfg: dict):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        self.temperature = float(llm_cfg.get("temperature", 0.2))
        self.concurrency = int(llm_cfg.get("concurrency", 4))
        self.max_retries = int(llm_cfg.get("max_retries", 3))
        self.qa_enabled = bool(llm_cfg.get("qa_enabled", True))
        self.qa_count = int(llm_cfg.get("qa_count", 15))

    # ---------- 基础调用 ----------
    def _chat(self, system: str, user: str) -> str:
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    temperature=self.temperature,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                )
                return (resp.choices[0].message.content or "").strip()
            except Exception as e:  # noqa: BLE001 网络类异常统一重试
                last_err = e
                wait = 2 ** attempt * 3
                log.warning("LLM 请求失败(第 %d 次): %s，%ds 后重试", attempt, e, wait)
                time.sleep(wait)
        raise RuntimeError(f"LLM 请求最终失败: {last_err}") from last_err

    @staticmethod
    def _guard(book_title: str, part_desc: str, text: str) -> str:
        return f"""你是一名严谨的知识整理助手。下面是《{book_title}》的{part_desc}，请基于且仅基于这段文本整理知识点。

要求：
1. 绝对不要编造文本中不存在的内容、结论或数据；
2. 提取核心概念、关键要点、重要结论，用 Markdown 输出；
3. 保留必要的技术细节、数字、公式（原样保留 LaTeX）；
4. 输出结构：### 核心要点（要点列表）→ ### 关键概念（概念名: 解释）→ ### 重要结论（如有）；
5. 如果某类内容文本中不存在，直接省略对应小节，不要写"文中未提及"之类的占位话。

<原文>
{text}
</原文>"""

    # ---------- 一级：块级提炼 ----------
    def distill_chunk(self, book_title: str, chunk: Chunk) -> str:
        part = f"「{chunk.chapter}」章节的第 {chunk.index}/{chunk.total} 部分"
        return self._chat(
            "你是知识整理助手，输出简洁准确的 Markdown 中文笔记。",
            self._guard(book_title, part, chunk.content),
        )

    def distill_all_chunks(self, book_title: str, chunks: list[Chunk]) -> dict[str, list[str]]:
        """并发整理所有块，返回 {章节: [块级笔记...]}（保持顺序）。"""
        results: dict[int, str] = {}
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futures = {
                pool.submit(self.distill_chunk, book_title, c): i
                for i, c in enumerate(chunks)
            }
            done = 0
            for fut in as_completed(futures):
                i = futures[fut]
                results[i] = fut.result()
                done += 1
                log.info("块整理进度 %d/%d", done, len(chunks))

        by_chapter: dict[str, list[str]] = {}
        for i, c in enumerate(chunks):
            by_chapter.setdefault(c.chapter, []).append(results[i])
        return by_chapter

    # ---------- 二级：章级汇总 ----------
    def merge_chapter(self, book_title: str, chapter: str, notes: list[str]) -> str:
        joined = "\n\n".join(f"<!-- 部分 {i} -->\n{n}" for i, n in enumerate(notes, 1))
        return self._chat(
            "你是知识整理助手，输出简洁准确的 Markdown 中文笔记。",
            f"""以下是《{book_title}》「{chapter}」一章分部分整理出的知识点笔记。
请合并为一份该章的完整知识点清单：去重、按逻辑重组、补齐小节编号。
保持事实不变，不要添加新内容。直接输出 Markdown。

<各部分笔记>
{joined}
</各部分笔记>""",
        )

    # ---------- 三级：全书汇总 ----------
    def book_overview(self, book_title: str, chapter_summaries: dict[str, str]) -> str:
        joined = "\n\n".join(f"## {ch}\n{s}" for ch, s in chapter_summaries.items())
        return self._chat(
            "你是知识整理助手。",
            f"""以下是《{book_title}》各章知识点清单。请写一份 300-600 字的全书概要：
这本书讲什么、核心论点/主线、章节逻辑关系、适合什么人读。
只基于以下内容，不要编造。直接输出 Markdown 段落。

<各章知识点>
{joined[:60000]}
</各章知识点>""",
        )

    def glossary(self, book_title: str, chapter_summaries: dict[str, str]) -> str:
        joined = "\n\n".join(f"## {ch}\n{s}" for ch, s in chapter_summaries.items())
        return self._chat(
            "你是知识整理助手。",
            f"""从《{book_title}》各章知识点中提取全书术语表。
输出 Markdown 表格：| 术语 | 解释（1-2 句）| 首次出现章节 |
只收录书中实际出现的核心术语（10-40 个），按章节顺序排列，不要编造。

<各章知识点>
{joined[:60000]}
</各章知识点>""",
        )

    def review_qa(self, book_title: str, chapter_summaries: dict[str, str]) -> str:
        joined = "\n\n".join(f"## {ch}\n{s}" for ch, s in chapter_summaries.items())
        return self._chat(
            "你是知识整理助手。",
            f"""基于《{book_title}》各章知识点，生成 {self.qa_count} 道复习问答。
覆盖各章、难度混合（记忆题+理解题+应用题）。输出格式：
### Q1. 问题
**A:** 答案（2-4 句，注明出自哪章）
只基于以下内容出题，答案必须能在知识点中找到依据。

<各章知识点>
{joined[:60000]}
</各章知识点>""",
        )

    # ---------- 组合入口 ----------
    def organize(self, book_title: str, chunks: list[Chunk]) -> dict:
        """三级流水线，返回笔记各部分内容。"""
        log.info("一级整理: %d 块提炼中...", len(chunks))
        chunk_notes = self.distill_all_chunks(book_title, chunks)

        log.info("二级整理: %d 章汇总中...", len(chunk_notes))
        chapter_summaries = {
            ch: self.merge_chapter(book_title, ch, notes)
            for ch, notes in chunk_notes.items()
        }

        log.info("三级整理: 全书概要 / 术语表 / Q&A...")
        overview = self.book_overview(book_title, chapter_summaries)
        glossary = self.glossary(book_title, chapter_summaries)
        qa = self.review_qa(book_title, chapter_summaries) if self.qa_enabled else ""

        return {
            "overview": overview,
            "chapters": chapter_summaries,
            "glossary": glossary,
            "qa": qa,
        }
