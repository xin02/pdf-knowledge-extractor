"""生成测试用中文 PDF（文字版，带章节结构），用于端到端验证。"""
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

title_style = ParagraphStyle("t", fontName="STSong-Light", fontSize=16, spaceAfter=12)
h1_style = ParagraphStyle("h1", fontName="STSong-Light", fontSize=14, spaceBefore=18, spaceAfter=8)
body_style = ParagraphStyle("b", fontName="STSong-Light", fontSize=11, leading=18, firstLineIndent=22)

CHAPTERS = {
    "第一章 机器学习基础概念": [
        "机器学习是人工智能的一个分支，它研究如何让计算机系统从数据中自动学习规律，并利用学到的规律对未知数据进行预测或决策。与传统的规则编程不同，机器学习不需要人工编写明确的规则，而是通过数据驱动的方式获得模型。",
        "监督学习是机器学习最主要的形式之一。在监督学习中，训练数据带有标签，模型的目标是学习从输入到输出的映射关系。典型的监督学习任务包括分类和回归：分类任务预测离散的类别标签，回归任务预测连续的数值。",
        "无监督学习则处理没有标签的数据，其目标是发现数据内在的结构。聚类是无监督学习的代表任务，K-means 算法通过迭代优化将数据划分为 K 个簇，使得簇内样本尽可能相似、簇间样本尽可能不同。",
    ],
    "第二章 神经网络与深度学习": [
        "神经网络由大量相互连接的神经元组成。每个神经元接收上一层多个神经元的输入，对输入进行加权求和并通过激活函数产生输出。常用的激活函数包括 Sigmoid、Tanh 和 ReLU，其中 ReLU 因计算简单且能有效缓解梯度消失问题而在深度网络中被广泛使用。",
        "反向传播算法是训练神经网络的核心方法。它通过链式法则计算损失函数对各层参数的梯度，并使用梯度下降法更新参数。学习率是梯度下降中最重要的超参数之一，过大会导致训练不稳定，过小则收敛缓慢。",
        "卷积神经网络（CNN）专门用于处理图像等网格结构数据。卷积层通过局部感受野和权值共享大幅减少参数数量，池化层降低特征图的空间分辨率，使模型对平移具有一定程度的不变性。",
    ],
    "第三章 大语言模型原理": [
        "Transformer 架构是大语言模型的基础，其核心是自注意力机制。自注意力允许序列中的每个位置直接关注其他所有位置，从而有效捕获长距离依赖关系，解决了循环神经网络难以并行化和长程依赖建模困难的问题。",
        "预训练与微调范式是大语言模型的标准训练流程。模型首先在海量无标注文本上进行自监督预训练，学习语言的通用表示；随后在下游任务上进行微调，以较少的数据获得良好的任务性能。",
        "指令微调与人类反馈强化学习（RLHF）使大语言模型对齐人类意图。指令微调让模型学会遵循自然语言指令，RLHF 则通过人类偏好数据训练奖励模型，引导模型生成更有帮助、更安全的回答。",
    ],
}

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("input/测试用例-人工智能基础.pdf")
out.parent.mkdir(parents=True, exist_ok=True)

doc = SimpleDocTemplate(str(out), pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
story = [Paragraph("人工智能基础教程（测试用例）", title_style), Spacer(1, 6)]
story.append(Paragraph("本书是自动化流水线的端到端测试文档，内容涵盖机器学习、神经网络与大语言模型的基础知识。", body_style))
for ch, paras in CHAPTERS.items():
    story.append(Paragraph(ch, h1_style))
    for p in paras:
        story.append(Paragraph(p, body_style))
doc.build(story)
print(f"OK: {out.resolve()} ({out.stat().st_size} bytes)")
