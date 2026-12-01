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
        # 二级整理时一组合并的小节数（组数 = 小节总数 / group_size）
        self.group_size = int(llm_cfg.get("group_size", 10))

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
5. 如果这段文本只是封面、版权页、目录、空白页等，没有实质知识内容，仅输出一行：（无）。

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

    # ---------- 二级：组级汇总（多个小节合成一个"大章"） ----------
    def merge_group(self, book_title: str, sec_titles: list[str], notes: list[str]) -> str:
        joined = "\n\n".join(
            f"<!-- 小节「{t}」 -->\n{n}" for t, n in zip(sec_titles, notes)
        )
        return self._chat(
            "你是知识整理助手，输出简洁准确的 Markdown 中文笔记。",
            f"""以下是《{book_title}》连续 {len(sec_titles)} 个小节分别整理出的知识点笔记。
请合并为一份完整的知识点清单，要求：
1. **跨小节去重**：不同小节重复出现的概念、观点只保留一次最完整的表述；
2. 按主题重组（而非逐小节罗列），可保留小节名作为出处标注；
3. 保持事实不变，不要添加新内容。直接输出 Markdown。

<各小节笔记>
{joined[:80000]}
</各小节笔记>""",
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
        """三级流水线，返回笔记各部分内容。

        二级整理按"大章分组"批量合并：group_size 个小节合成一组，
        每组一次 LLM 调用，避免小节过多时调用次数爆炸。
        """
        import re

        log.info("一级整理: %d 块提炼中...", len(chunks))
        chunk_notes = self.distill_all_chunks(book_title, chunks)

        # 过滤无实质内容的块（封面/版权页/空白页）
        empty_pat = re.compile(
            r"^(?:\(?\s*无\s*\)?|（无）|\(无\)|（无实质内容）|\(无实质内容\))\s*$",
            re.MULTILINE,
        )
        sections: dict[str, list[str]] = {}
        dropped = 0
        for ch, notes in chunk_notes.items():
            real = [n for n in notes if not empty_pat.search(n.strip())]
            if real:
                sections[ch] = real
            else:
                dropped += 1
        if dropped:
            log.info("过滤空小节 %d 个（封面/版权页等）", dropped)

        # 大章分组：(组号, 小节标题列表)
        titles = list(sections.keys())
        groups: list[tuple[int, list[str]]] = [
            (i // self.group_size + 1, titles[i:i + self.group_size])
            for i in range(0, len(titles), self.group_size)
        ]
        log.info("二级整理: %d 小节分 %d 组批量汇总（每组 ≤%d 节）...",
                 len(titles), len(groups), self.group_size)

        def _short(t: str) -> str:
            t = re.sub(r"\s+", " ", t).strip()
            return t[:24] + ("…" if len(t) > 24 else "")

        def _group_title(idx: int, sec_titles: list[str]) -> str:
            return f"第{idx}部分（{_short(sec_titles[0])} ～ {_short(sec_titles[-1])}）"

        def _merge_one(idx: int, sec_titles: list[str]) -> tuple[int, str, str]:
            notes = [n for t in sec_titles for n in sections[t]]
            return idx, _group_title(idx, sec_titles), \
                self.merge_group(book_title, sec_titles, notes)

        ordered: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futures = {pool.submit(_merge_one, idx, gtitles): idx for idx, gtitles in groups}
            done = 0
            for fut in as_completed(futures):
                idx, gtitle, summary = fut.result()
                ordered[gtitle] = summary
                done += 1
                log.info("组汇总进度 %d/%d", done, len(groups))

        # 按原书小节顺序重排各组
        ordered = {
            _group_title(idx, gtitles): ordered[_group_title(idx, gtitles)]
            for idx, gtitles in groups
        }

        log.info("三级整理: 全书概要 / 术语表 / Q&A...")
        overview = self.book_overview(book_title, ordered)
        glossary = self.glossary(book_title, ordered)
        qa = self.review_qa(book_title, ordered) if self.qa_enabled else ""

        return {
            "overview": overview,
            "chapters": ordered,
            "glossary": glossary,
            "qa": qa,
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
