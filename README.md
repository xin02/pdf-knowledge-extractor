# PDF Knowledge Extractor

PDF → 文本（自动 OCR）→ 大模型整理 → Markdown 知识笔记。

把书、论文、报告等 PDF 自动沉淀为结构化知识笔记：全书概要、分章知识点、术语表、复习问答。

## 特性

- **自动 OCR 路由**：基于 MinerU 4.x，文字版页面直取文本层，扫描页自动走 OCR，混合型 PDF 逐页处理
- **三级 LLM 整理**：块级提炼 → 章级汇总 → 全书概要/术语表/复习问答，长文档按章节分块不爆上下文
- **防幻觉约束**：所有整理 prompt 强制"只基于给定文本"，省略不存在的小节而非编造
- **批量 + 断点续跑**：目录级批量处理，`state.json` 状态库，中断重跑自动跳过已完成项
- **失败可定位**：单本失败不阻断批量，错误原因写入状态库与日志，MinerU 中间产物保留可排查
- **厂商无关**：任何 OpenAI 兼容端点均可（DeepSeek、通义、Kimi、自建 vLLM/Llama.cpp 网关…）

## 架构

```
PDF ──> MinerU 解析（自动路由: 文本层直取 / 扫描页 OCR，GPU 加速）
    ──> 章节分块（自适应标题层级 H1→H2→H3，超长滑窗）
    ──> LLM 三级整理（块级提炼 → 章级汇总 → 全书概要/术语表/Q&A）
    ──> output/notes/<书名>.md
```

## 快速开始

### 1. 环境安装

需要 Python 3.10+ 和 NVIDIA GPU（4GB 显存起，8GB 舒适；无 GPU 时 onnxruntime-directml/CPU 也可跑，速度慢）。

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows；Linux/macOS: source .venv/bin/activate

# 先装 CUDA 版 torch，再装 mineru（顺序不能反，否则 GPU 不生效）
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 国内网络建议全程走清华源/ModelScope。无 NVIDIA GPU 可跳过 CUDA torch，直接装 requirements。

### 2. 下载解析模型（约 2GB，走国内镜像）

```bash
set MINERU_MODEL_SOURCE=modelscope          # Windows；Linux/macOS: export
mineru-kit models download --tier standard
```

### 3. 配置 LLM

```bash
copy .env.example .env     # 填入 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
```

### 4. 运行

```bash
:: 生成一份测试 PDF 验证全链路
python tools/make_test_pdf.py

python main.py check                        # 环境自检（torch/GPU/mineru/key）
python main.py run 测试用例-人工智能基础.pdf        # 单本
python main.py run D:\books --recursive     # 批量（含子目录）
python main.py run D:\books --force         # 强制重跑已完成项
python main.py run D:\books --no-qa         # 不生成复习问答
```

## 输出说明

| 路径 | 内容 |
|---|---|
| `output/notes/<书名>.md` | 最终知识笔记（📖 概要 / 📑 分章知识点 / 📚 术语表 / ❓ 复习问答） |
| `output/raw/<书名>/` | MinerU 原始 Markdown（中间产物，排查用） |
| `output/state.json` | 处理状态库（断点续跑依据） |
| `logs/run.log` | 运行日志 |

## 配置

| 文件 | 内容 |
|---|---|
| `.env` | `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` |
| `config.yaml` | 分块大小、并发数、Q&A 开关、MinerU 解析档位（flash/basic/standard/advanced）、页码范围 |

## 已知注意事项（Windows）

- 必须先装 CUDA torch 再装 mineru，否则 GPU 不生效
- 输入文件名过长会撞 Windows 260 字符路径限制，建议用短文件名
- MinerU 首次运行需本地服务：`mineru server start`（本工具已集成自动启动）
- 环境变量 `MINERU_MODEL_SOURCE=modelscope` 控制模型下载源

## 技术选型

详见 [技术选型与实现方案.md](docs/技术选型与实现方案.md)：基于 OmniDocBench v1.6 与 olmOCR-Bench（2025-2026）的对比调研，MinerU（综合榜第一 95.75）为主选，PaddleOCR-VL（中文专项）与 RapidOCR（纯 CPU 兜底）为备选。

## License

MIT
