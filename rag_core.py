from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_RE = re.compile(r"[a-zA-Z0-9_]+")

# \u5c55\u793a\u65f6\u53bb\u6389\u6587\u4ef6\u540d\u4e2d\u7684\u4e0b\u8f7d\u7ad9\u3001\u7248\u6743\u6807\u8bb0\u7b49\u65e0\u5173\u540e\u7f00
_SOURCE_NOISE_RE = re.compile(
    r"\s*\("
    r"[^)]*(?:z-library|1lib|z-lib|Pdg2Pic|zlibrary|archive\.org|libgen|etc\.)[^)]*"
    r"\)",
    re.IGNORECASE,
)

_COURSE_SOURCE_NAMES = {
    "保险科技 第一部分 保险科技导论": "《保险科技导论》",
    "保险科技 第三部分 保险欺诈与人工智能": "《保险欺诈与人工智能》",
    "保险科技 第二部分 2": "《机器学习与人工智能》",
    "保险科技 第二部分": "《机器学习基础》",
    "保险科技 第四部分 健康保险.part2": "《健康保险》",
    "保险科技中的大数据与人工智能": "《保险科技中的大数据与人工智能》",
    "人工智能导论 -- 吴飞编著": "《人工智能导论》",
    "大模型综述 人大高瓴": "《大模型综述》",
    "大模型应用：从提示工程到AI智能体（讲义版-20250403）": "《大模型应用：从提示工程到AI智能体》讲义",
    "机器学习 (周志华": "《机器学习》",
    "机器学习 (周志华)": "《机器学习》",
    "机器学习实战：基于Scikit-Learn、Keras和TensorFlow：原书第2版 (Aurélien Géron": "《机器学习实战：基于Scikit-Learn、Keras和TensorFlow》",
    "机器学习实战：基于Scikit-Learn、Keras和TensorFlow：原书第2版 (Aurélien Géron": "《机器学习实战：基于Scikit-Learn、Keras和TensorFlow》",
    "基于python的金融分析与风险管理-第二版 (斯文": "《基于Python的金融分析与风险管理》",
    "风险管理与金融机构(原书第5版) (约翰·赫尔": "《风险管理与金融机构》",
    "金融风险管理": "《金融风险管理》",
}


def clean_source_name(source: str) -> str:
    """Return a formal display name instead of a raw file name."""

    raw = str(source or "").strip()
    if "/" in raw:
        folder, _, filename = raw.partition("/")
        title = clean_source_name(filename)
        if folder == "智能体配置方案":
            return f"智能体配置方案：{title.strip('《》')}"
        return title

    name = _SOURCE_NOISE_RE.sub("", raw).strip()
    name = re.sub(r"\s{2,}", " ", name)
    name = name.strip(" (),")
    stem = re.sub(r"\.(pdf|epub|csv|py|md|ipynb)$", "", name, flags=re.IGNORECASE).strip()
    stem = stem.strip(" (),")

    if stem in _COURSE_SOURCE_NAMES:
        return _COURSE_SOURCE_NAMES[stem]
    stem = re.sub(r"\s*\([^)]*(?:z-library|1lib|z-lib|Pdg2Pic|etc\.)[^)]*\)", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"\s*\([^)]{1,60}\)\s*$", "", stem)
    stem = re.sub(r"\s*\([^()]*$", "", stem)
    stem = re.sub(r"\s{2,}", " ", stem).strip(" (),")
    if stem.startswith("基于"):
        return f"数据分析案例：{stem}"
    if stem in {"credit_card", "air_data", "train", "test", "data"}:
        return f"案例数据表：{stem}"
    if stem.endswith("color") or stem in {"feature_name", "apriori"}:
        return f"案例代码文件：{stem}"
    if raw.lower().endswith((".pdf", ".epub")):
        return f"《{stem}》"
    if raw.lower().endswith(".md"):
        return stem.replace("_", " ")
    return stem or raw


STOPWORDS = {
    "的",
    "了",
    "和",
    "与",
    "及",
    "或",
    "在",
    "是",
    "为",
    "对",
    "中",
    "从",
    "到",
    "等",
    "一个",
    "什么",
    "如何",
    "为什么",
}


@dataclass
class Chunk:
    chunk_id: str
    source: str
    page: int | None
    title: str
    text: str
    tags: list[str]


@dataclass
class SearchHit:
    chunk: Chunk
    score: float
    highlights: list[str]


def normalize_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(text: str) -> list[str]:
    """Small dependency-free tokenizer for Chinese-heavy course notes.

    It combines Chinese unigrams/bigrams with Latin words. Bigrams give the
    retriever enough phrase awareness without requiring jieba or sklearn.
    """

    normalized = normalize_text(text).lower()
    tokens: list[str] = []
    cjk_chars = CJK_RE.findall(normalized)
    tokens.extend(ch for ch in cjk_chars if ch not in STOPWORDS)
    tokens.extend(
        cjk_chars[i] + cjk_chars[i + 1]
        for i in range(len(cjk_chars) - 1)
        if cjk_chars[i] + cjk_chars[i + 1] not in STOPWORDS
    )
    tokens.extend(word for word in LATIN_RE.findall(normalized) if word not in STOPWORDS)
    return tokens


def chunk_text(text: str, max_chars: int = 760, overlap: int = 120) -> Iterable[str]:
    text = normalize_text(text)
    if not text:
        return
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        if end == len(text):
            break
        start = max(0, end - overlap)


def snippet(text: str, terms: list[str], width: int = 150) -> str:
    clean = normalize_text(text)
    if not clean:
        return ""
    positions = []
    for term in terms:
        if len(term) < 2:
            continue
        pos = clean.find(term)
        if pos >= 0:
            positions.append(pos)
    center = min(positions) if positions else 0
    start = max(0, center - width // 3)
    end = min(len(clean), start + width)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end]}{suffix}"


class KnowledgeBase:
    def __init__(self, index_path: str | Path):
        self.index_path = Path(index_path)
        data = json.loads(self.index_path.read_text(encoding="utf-8"))
        self.meta = data.get("meta", {})
        self.chunks = [
            Chunk(
                chunk_id=item["chunk_id"],
                source=item["source"],
                page=item.get("page"),
                title=item.get("title", ""),
                text=item["text"],
                tags=item.get("tags", []),
            )
            for item in data.get("chunks", [])
        ]
        self.doc_count = len(self.chunks)
        self.term_freqs = [Counter(tokenize(chunk.text + " " + chunk.title + " " + " ".join(chunk.tags))) for chunk in self.chunks]
        doc_freq: Counter[str] = Counter()
        for freqs in self.term_freqs:
            doc_freq.update(freqs.keys())
        self.idf = {
            term: math.log((self.doc_count + 1) / (freq + 0.5)) + 1
            for term, freq in doc_freq.items()
        }
        self.doc_norms = []
        for freqs in self.term_freqs:
            norm = math.sqrt(sum((count * self.idf.get(term, 0.0)) ** 2 for term, count in freqs.items()))
            self.doc_norms.append(norm or 1.0)

    def search(self, question: str, top_k: int = 5) -> list[SearchHit]:
        query_tokens = tokenize(question)
        if not query_tokens:
            return []
        query_freq = Counter(query_tokens)
        query_norm = math.sqrt(sum((count * self.idf.get(term, 0.0)) ** 2 for term, count in query_freq.items())) or 1.0
        scored: list[SearchHit] = []
        unique_terms = list(dict.fromkeys([t for t in query_tokens if len(t) >= 2]))

        for idx, freqs in enumerate(self.term_freqs):
            dot = 0.0
            for term, q_count in query_freq.items():
                if term in freqs:
                    dot += (q_count * self.idf.get(term, 0.0)) * (freqs[term] * self.idf.get(term, 0.0))
            if dot <= 0:
                continue
            score = dot / (query_norm * self.doc_norms[idx])
            if any(tag in question for tag in self.chunks[idx].tags):
                score *= 1.08
            scored.append(
                SearchHit(
                    chunk=self.chunks[idx],
                    score=round(score, 4),
                    highlights=[snippet(self.chunks[idx].text, unique_terms)],
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def stats(self) -> dict:
        raw_sources = sorted({chunk.source for chunk in self.chunks})
        # 展示时清理文件名，去掉下载站水印等无关信息
        display_sources = sorted({clean_source_name(s) for s in raw_sources})
        tags = sorted({tag for chunk in self.chunks for tag in chunk.tags})
        return {
            "chunk_count": len(self.chunks),
            "source_count": len(display_sources),
            "sources": display_sources,
            "tags": tags,
            "built_at": self.meta.get("built_at"),
            "mode": "local_index",
        }


def build_context(hits: list[SearchHit], max_chars: int = 3600) -> str:
    blocks: list[str] = []
    total = 0
    for idx, hit in enumerate(hits, 1):
        page = f"第{hit.chunk.page}页" if hit.chunk.page else "无页码"
        head = f"[{idx}] {clean_source_name(hit.chunk.source)} / {page} / {hit.chunk.title}".strip()
        body = hit.chunk.text
        block = f"{head}\n{body}"
        if total + len(block) > max_chars:
            remaining = max_chars - total
            if remaining <= 240:
                break
            block = block[:remaining]
        blocks.append(block)
        total += len(block)
    return "\n\n".join(blocks)


def markdown_cell(value: str) -> str:
    return normalize_text(value).replace("|", "｜")


def fallback_answer(question: str, hits: list[SearchHit]) -> str:
    if not hits:
        return (
            "## ⚠️ 当前材料不足\n"
            "知识库没有检索到足够相关的材料。建议换一种更具体的问法，例如加入 **健康保险**、"
            "**保险欺诈**、**K-Means客户分群** 等课程关键词。\n\n"
            "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
        )
    source_lines = []
    for idx, hit in enumerate(hits[:3], 1):
        page = f"第{hit.chunk.page}页" if hit.chunk.page else "无页码"
        source_lines.append(
            f"| {idx} | {markdown_cell(clean_source_name(hit.chunk.source))} | {page} | {markdown_cell(hit.highlights[0])} |"
        )
    return (
        "## 🧭 结论\n"
        f"针对“**{question}**”，系统先给出课程知识库依据卡片，并可结合 DeepSeek 接口生成课程学伴回复。\n\n"
        "## 📚 依据\n"
        "| # | 来源 | 位置 | 命中片段 |\n"
        "|---|---|---|---|\n"
        + "\n".join(source_lines)
        + "\n\n## ✅ 学习建议\n"
        "- 先阅读表格中的来源页或章节。\n"
        "- 再让智能体按 **结论—依据—解释—学习建议** 的结构生成完整回答。\n"
        "- 正式作业中请用自己的话复述，不要直接复制 AI 输出。\n\n"
        "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
    )


def classify_question(question: str) -> str:
    q = question.lower()
    if any(word in question for word in ["批改", "点评", "打分", "评分", "修改建议", "作业反馈", "报告反馈"]):
        return "review"
    if any(word in question for word in ["数据分析", "写代码", "代码", "实操", "手动操作", "建模流程", "训练模型", "代码骨架", "回归", "聚类"]):
        return "lab"
    if any(word in q for word in ["python", "pandas", "sklearn", "scikit", "matplotlib", "seaborn"]):
        return "lab"
    if any(word in question for word in ["预习题", "讨论题", "评分", "命题", "教案", "教师", "课堂活动", "教学"]):
        return "teacher"
    if any(word in question for word in ["报告", "提纲", "作业", "检查清单", "评分标准", "变量解释"]):
        return "homework"
    if any(word in q for word in ["k-means", "kmeans", "聚类", "客户分群", "案例", "欺诈识别", "图神经网络"]):
        return "case"
    return "concept"


def mode_label(intent: str) -> str:
    return {
        "concept": "课程问答",
        "case": "案例研学",
        "homework": "作业辅导",
        "teacher": "教师助手",
        "lab": "数据实训",
        "review": "作业批改",
    }.get(intent, "课程问答")


def scope_label(scope: str) -> str:
    return {
        "strict": "只按资料",
        "balanced": "课程+通识",
        "explore": "开放拓展",
    }.get(scope, "课程+通识")


def open_extension(question: str, intent: str, scope: str) -> str:
    if scope == "strict":
        return ""

    if intent == "lab" or intent == "case" or any(word in question for word in ["机器学习", "深度学习", "风险识别", "风控", "欺诈"]):
        detail = (
            "- **监督学习**：适合已有标签的风险识别，例如是否欺诈、是否违约、是否高风险客户，可用逻辑回归、随机森林、XGBoost、神经网络等模型。\n"
            "- **无监督学习**：适合标签不足时做异常检测或客户分群，例如 K-Means、孤立森林、自编码器等，用来发现异常理赔、异常交易或相似客户群。\n"
            "- **深度学习**：适合处理图像、文本、时序或关系网络，如理赔文本审核、医疗影像辅助、通话文本质检、关系网络欺诈识别。\n"
            "- **落地流程**：业务定义风险事件 → 数据清洗与特征工程 → 训练/验证/测试划分 → 模型评估 → 可解释性与合规复核 → 嵌入核保、理赔或预警流程。"
        )
    elif intent == "review":
        detail = (
            "- 形成性批改更适合指出“下一版怎么改”，不宜只给一个分数。\n"
            "- 对数据分析作业，应同时看代码可复现性、模型解释、业务含义和学术诚信标注。\n"
            "- 如果涉及学生真实作业，建议先匿名化姓名、学号和个人经历。"
        )
    elif intent == "teacher":
        detail = (
            "- 可把课程来源作为“底座材料”，再引入近期行业新闻、监管案例或公开研究作为课堂讨论素材。\n"
            "- 教师使用时应让学生区分 **教材依据、联网案例、个人推理** 三类信息，训练资料核验意识。"
        )
    elif intent == "homework":
        detail = (
            "- 可以补充通用研究框架，如“问题定义—数据说明—方法选择—结果解释—稳健性/局限—业务启示”。\n"
            "- 如引用互联网资料，应记录网页标题、机构来源、访问日期，并由教师确认其可靠性。"
        )
    else:
        detail = (
            "- 可以在课程定义之外加入通用行业解释、算法直觉和现实案例，帮助理解概念的使用场景。\n"
            "- 但涉及政策、医学、金融风险和精算判断时，应把通识拓展视为学习提示，而不是最终依据。"
        )

    label = "开放拓展" if scope == "explore" else "通识拓展"
    return (
        f"## 🌐 {label}\n"
        f"{detail}\n\n"
        "> 这一部分来自通用学科知识与教学推理，不是课程资料原文；正式引用时请另行核验。"
    )


def local_structured_answer(question: str, hits: list[SearchHit], intent: str | None = None, scope: str = "balanced") -> str:
    intent = intent or classify_question(question)
    if not hits:
        if scope != "strict":
            return (
                f"## ⚠️ {mode_label(intent)}：课程材料命中不足\n"
                "当前知识库没有检索到足够相关的课程片段，因此下面只给出开放学习方向，不作为教材依据。\n\n"
                f"{open_extension(question, intent, scope)}\n\n"
                "## ✅ 下一步建议\n"
                "- 换一种更具体的问法，例如加入 **健康保险**、**道德风险**、**保险欺诈**、**K-Means客户分群** 等课程关键词。\n"
                "- 如果要引用互联网资料，建议通过 Coze/Dify 的网页搜索插件接入，并保留网页来源。\n\n"
                "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
            )
        return (
            f"## ⚠️ {mode_label(intent)}：当前材料不足\n"
            "知识库没有检索到足够相关的材料。建议把问题改得更具体，例如加入 **健康保险**、"
            "**道德风险**、**保险欺诈**、**K-Means客户分群** 等课程关键词。\n\n"
            "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
        )

    sources = []
    for idx, hit in enumerate(hits[:4], 1):
        page = f"第{hit.chunk.page}页" if hit.chunk.page else "无页码"
        sources.append(
            f"| {idx} | {markdown_cell(clean_source_name(hit.chunk.source))} | {page} | {markdown_cell(hit.highlights[0])} |"
        )

    conclusion = {
        "concept": "这个问题应先回到课程材料中的定义和适用边界，再结合保险业务场景理解。",
        "case": "这个案例需要按“业务问题—数据字段—算法流程—结果解释—风险管理建议”的顺序拆解。",
        "homework": "作业辅导应提供结构、检查项和易错提醒，但不直接代写可提交的完整结论。",
        "teacher": "教师端可以把知识库命中内容转化为预习题、课堂讨论任务和评分维度，但最终仍需教师筛选。",
        "lab": "数据实训应按“业务问题—数据准备—代码实现—结果解释—风险提示”的顺序带学生手动完成。",
        "review": "作业批改应基于评分量表给出诊断性反馈，重点指出证据引用、代码逻辑和业务解释的改进点。",
    }[intent]

    if intent == "case":
        task_block = (
            "## 🔍 案例拆解\n"
            "- **业务问题**：说明课程案例要解决的是风险识别、客户分群、欺诈识别还是健康风险评估。\n"
            "- **数据理解**：列出关键变量，解释其保险业务含义，检查缺失值、异常值和量纲差异。\n"
            "- **方法步骤**：说明为什么选择 K-Means、图神经网络或其他机器学习方法，并写清楚建模流程。\n"
            "- **结果解释**：把模型输出转化为客户画像、欺诈风险线索或核保/理赔建议。\n"
            "- **局限反思**：说明样本、变量、模型假设和伦理合规限制。"
        )
        advice = "学习建议：不要只复述算法公式，要把模型结果翻译成保险风控和教学案例语言。"
    elif intent == "homework":
        task_block = (
            "## 🧩 报告提纲\n"
            "- **研究背景**：说明保险业务问题和课程知识点。\n"
            "- **数据说明**：介绍数据来源、样本、变量和预处理方法。\n"
            "- **方法选择**：说明算法原理、适用理由和关键参数。\n"
            "- **结果解释**：结合图表解释客户类型、欺诈风险或健康风险特征。\n"
            "- **业务启示**：提出核保、理赔、定价、风控或服务建议。\n"
            "- **局限反思**：说明数据质量、模型解释性和伦理合规问题。\n\n"
            "## ✅ 检查清单\n"
            "□ 是否引用课程材料来源\n"
            "□ 是否解释变量业务含义\n"
            "□ 是否区分算法结果和业务判断\n"
            "□ 是否标注 AI 辅助\n"
            "□ 是否避免直接复制 AI 生成段落"
        )
        advice = "学习建议：AI只能帮你搭框架和查漏补缺，正式作业正文请基于自己的理解完成。"
    elif intent == "teacher":
        task_block = (
            "## 🧑‍🏫 可用于课堂的设计\n"
            "| 类型 | 内容 |\n"
            "|---|---|\n"
            "| 预习题1 | 医疗保险欺诈通常可能由哪些主体产生？ |\n"
            "| 预习题2 | 为什么传统理赔调查难以逐一识别保险欺诈？ |\n"
            "| 预习题3 | 大数据和人工智能在反保险欺诈中能补足哪些传统方法的不足？ |\n"
            "| 课堂任务1 | 小组比较 **道德风险、逆向选择、保险欺诈** 的区别，并各举一个保险场景。 |\n"
            "| 课堂任务2 | 给定一组理赔关系数据，讨论哪些节点或关系可能成为图神经网络的特征。 |\n\n"
            "> 评分维度：概念准确性、材料引用规范、业务解释深度、AI伦理与隐私意识。"
        )
        advice = "教学建议：上述题目可直接放进课堂活动单或测试题库，正式使用前建议教师按本班进度删改。"
    elif intent == "lab":
        task_block = (
            "## 🧪 手动操作流程\n"
            "| 步骤 | 学生要做什么 | 产出 |\n"
            "|---|---|---|\n"
            "| 1. 定义问题 | 判断任务是客户分群、风险识别、欺诈识别还是预测 | 一句话业务目标 |\n"
            "| 2. 读取数据 | 用 pandas 导入 CSV/Excel，查看字段、缺失值和样本量 | 数据概览表 |\n"
            "| 3. 清洗变量 | 处理缺失值、异常值、类别变量和标准化 | 可建模数据集 |\n"
            "| 4. 建模分析 | 根据任务选择 K-Means、逻辑回归、随机森林或神经网络 | 模型结果 |\n"
            "| 5. 解释输出 | 把模型指标、聚类中心或特征重要性翻译成保险业务语言 | 风控建议 |\n\n"
            "## 💻 Python代码骨架\n"
            "```python\n"
            "import pandas as pd\n"
            "from sklearn.model_selection import train_test_split\n"
            "from sklearn.preprocessing import StandardScaler\n"
            "from sklearn.cluster import KMeans\n"
            "\n"
            "# 1. 读取数据：把文件名换成课程案例数据\n"
            "df = pd.read_csv('credit_card.csv')\n"
            "print(df.head())\n"
            "print(df.info())\n"
            "\n"
            "# 2. 选择数值变量，并处理缺失值\n"
            "features = df.select_dtypes(include='number').dropna()\n"
            "\n"
            "# 3. 标准化，避免量纲影响距离计算\n"
            "scaler = StandardScaler()\n"
            "X = scaler.fit_transform(features)\n"
            "\n"
            "# 4. 训练K-Means模型；学生可尝试不同K值\n"
            "model = KMeans(n_clusters=3, random_state=42, n_init=10)\n"
            "labels = model.fit_predict(X)\n"
            "\n"
            "# 5. 回写标签并解释各类客户特征\n"
            "df.loc[features.index, 'cluster'] = labels\n"
            "summary = df.groupby('cluster')[features.columns].mean()\n"
            "print(summary)\n"
            "```\n"
            "\n"
            "## 🔎 结果解释模板\n"
            "- 第 `0/1/2` 类客户在什么变量上明显更高或更低？\n"
            "- 这些变量对应什么保险或金融风险含义？\n"
            "- 如果用于真实风控，还需要哪些伦理、隐私和稳健性检查？"
        )
        advice = "学习建议：先让学生照代码跑通，再要求他们修改变量、K值和解释文字，避免只复制答案。"
    elif intent == "review":
        task_block = (
            "## 📊 批改量表\n"
            "| 维度 | 分值 | 批改关注点 |\n"
            "|---|---:|---|\n"
            "| 业务问题定义 | 20 | 是否说清保险风控、客户分群或欺诈识别目标 |\n"
            "| 数据与变量说明 | 20 | 是否解释字段含义、缺失值、异常值和预处理 |\n"
            "| 代码与方法逻辑 | 25 | 是否能复现，算法选择是否合理，参数是否说明 |\n"
            "| 结果解释 | 25 | 是否把模型输出转化为业务洞察，而不是只贴图表 |\n"
            "| 规范与诚信 | 10 | 是否标注来源、AI辅助、局限和核验提醒 |\n\n"
            "## 📝 反馈模板\n"
            "- **优点**：报告已经覆盖了哪些关键环节。\n"
            "- **主要问题**：指出最影响分数的2-3个问题，例如变量含义没解释、代码不可复现、结论脱离业务。\n"
            "- **修改建议**：给出下一版要补充的图表、代码注释、来源引用或结果解释。\n"
            "- **教师复核**：AI批改只做初筛和形成性反馈，最终成绩由教师确认。"
        )
        advice = "批改建议：让学生先匿名粘贴报告片段，智能体按量表给修改意见；不要把AI评分直接作为最终成绩。"
    else:
        task_block = (
            "## 🔍 解释\n"
            "- 先回到课程材料中的 **定义** 和 **适用边界**。\n"
            "- 再结合保险业务场景，判断它对应核保、理赔、定价、风控还是客户服务。\n"
            "- 如果涉及政策、精算、医学或金融风险判断，应以课程资料原文和教师解释为准。"
        )
        advice = "学习建议：先阅读命中的课件页或章节，再用自己的话复述定义、适用条件和易错点。"

    return (
        f"## 🧭 {mode_label(intent)}｜结论\n"
        f"{conclusion}\n\n"
        "## 📚 依据\n"
        "| # | 来源 | 位置 | 怎么支持结论 |\n"
        "|---|---|---|---|\n"
        + "\n".join(sources)
        + "\n\n"
        f"{task_block}\n\n"
        f"{open_extension(question, intent, scope)}\n\n"
        f"## ✅ 学习建议\n- {advice}\n\n"
        f"> 回答边界：{scope_label(scope)}。系统基于课程知识库与 DeepSeek 接口设计运行，回答会结合检索证据生成课程学伴回复。\n\n"
        "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
    )
