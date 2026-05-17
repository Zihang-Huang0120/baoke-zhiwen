from __future__ import annotations

import csv
import html
import json
import re
import sys
import zipfile
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag_core import chunk_text, normalize_text  # noqa: E402


# 知识库资料根目录：脚本自动从 保科智问网页版应用 的上两级推断
SOURCE_ROOT = ROOT.parent
DATA_DIR = ROOT / "data"
INDEX_PATH = DATA_DIR / "knowledge_index.json"


def tags_for(path: Path) -> list[str]:
    name = path.name
    lower_name = name.lower()
    tags: list[str] = []
    if "保险科技" in name:
        tags.extend(["保险科技", "课程课件"])
    if "导论" in name or "第一部分" in name:
        tags.extend(["课程导论", "保险原理", "风险管理"])
    if "第二部分" in name or "人工智能" in name:
        tags.extend(["人工智能", "机器学习", "保险科技"])
    if "欺诈" in name:
        tags.extend(["保险欺诈", "道德风险", "图神经网络"])
    if "健康保险" in name or "健康" in name:
        tags.extend(["健康保险", "风险评估", "精算统计"])
    if "医保" in name or "医疗保险" in name or "生育保险" in name:
        tags.extend(["医保政策", "政策法规", "医疗保险"])
    if "大模型" in name or "智能体" in name or "Prompt" in name:
        tags.extend(["AI智能体", "提示词工程", "大模型"])
    if "人工智能导论" in name:
        tags.extend(["人工智能", "算法基础", "教材"])
    if "大数据与人工智能" in name:
        tags.extend(["保险科技", "大数据", "人工智能", "行业案例"])
    if "大模型综述" in name:
        tags.extend(["大模型", "AI智能体", "通识拓展"])
    if "INSURTECH" in name.upper() or "InsurTech" in name:
        tags.extend(["保险科技", "行业案例", "英文资料"])
    if "机器学习" in name or "scikit" in lower_name or "keras" in lower_name or "tensorflow" in lower_name:
        tags.extend(["机器学习", "算法基础", "模型评估"])
    if "深度学习" in name or "pytorch" in lower_name or "tensorflow" in lower_name or "自然语言处理" in name:
        tags.extend(["深度学习", "神经网络", "模型训练"])
    if "信用风险" in name:
        tags.extend(["信用风险", "风险定价", "金融风险"])
    if "金融风险" in name or "风险管理" in name or "FRM" in name.upper() or "风险-收益" in name:
        tags.extend(["风险管理", "金融风险", "保险原理"])
    if "金融机构" in name:
        tags.extend(["金融机构", "市场风险", "信用风险"])
    if "寿险" in name:
        tags.extend(["寿险公司", "资产负债管理", "风险管理"])
    if "精算" in name or "监管" in name:
        tags.extend(["精算统计", "风险监管", "健康保险"])
    if "增强现实" in name or "Augmented Reality" in name or "Green Policies" in name:
        tags.extend(["保险科技", "可持续发展", "增强现实"])
    if not tags:
        tags.append("参考资料")
    return sorted(set(tags))


def page_limit_for(path: Path) -> int | None:
    name = path.name
    if name.startswith("保险科技 ") or "保险科技 第一部分" in name:
        return None
    if "国家基本医疗保险" in name:
        return 160
    if "大模型应用" in name:
        return 120
    if "Agent-Based" in name:
        return 80
    if any(word in name for word in ["机器学习", "深度学习", "TensorFlow", "PyTorch"]):
        return 90
    if any(word in name for word in ["风险管理", "信用风险", "金融风险", "FRM", "寿险"]):
        return 100
    return 80


def pdf_text_chunks(path: Path) -> list[dict]:
    from pypdf import PdfReader

    if path.name.startswith("."):
        return []
    if not path.exists():
        print(f"missing: {path}")
        return []

    reader = PdfReader(str(path))
    limit = page_limit_for(path)
    pages = reader.pages if limit is None else reader.pages[:limit]
    items = []
    for page_index, page in enumerate(pages, start=1):
        text = normalize_text(page.extract_text() or "")
        if len(text) < 80:
            continue
        title = infer_title(text)
        for local_id, part in enumerate(chunk_text(text), start=1):
            items.append(
                {
                    "chunk_id": f"{path.stem}-{page_index}-{local_id}",
                    "source": path.name,
                    "page": page_index,
                    "title": title,
                    "text": part,
                    "tags": tags_for(path),
                }
            )
    return items


def source_catalog_chunk(path: Path, reason: str) -> dict:
    tags = tags_for(path)
    topic_hint = "、".join(tags[:6])
    return {
        "chunk_id": f"{path.stem}-source-catalog",
        "source": path.name,
        "page": None,
        "title": f"{path.stem}（资料级索引）",
        "text": (
            f"资料《{path.stem}》已纳入保科智问课程知识库，主题标签包括：{topic_hint}。"
            f"{reason}"
            "该条目用于提示学习者本资料可作为相关问题的延伸阅读；如果需要逐页引用，"
            "建议后续对扫描版PDF做OCR或补充章节摘录。"
        ),
        "tags": tags,
    }


def markdown_chunks(path: Path) -> list[dict]:
    text = normalize_text(path.read_text(encoding="utf-8", errors="replace"))
    if not text:
        return []
    items = []
    for idx, part in enumerate(chunk_text(text, max_chars=900, overlap=120), start=1):
        items.append(
            {
                "chunk_id": f"{path.stem}-{idx}",
                "source": f"智能体配置方案/{path.name}",
                "page": None,
                "title": path.stem.replace("_", " "),
                "text": part,
                "tags": ["智能体配置", "提示词工程", "工作流", "复现材料"],
            }
        )
    return items


class TextOnlyHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "svg", "math"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "svg", "math"} and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            clean = data.strip()
            if clean:
                self.parts.append(clean)

    def text(self) -> str:
        return normalize_text(html.unescape(" ".join(self.parts)))


def strip_html_markup(raw: str) -> str:
    parser = TextOnlyHTMLParser()
    parser.feed(raw)
    text = parser.text()
    if text:
        return text
    return normalize_text(re.sub(r"<[^>]+>", " ", html.unescape(raw)))


def epub_section_limit_for(path: Path) -> int:
    name = path.name
    if "FRM" in name.upper() or "金融风险管理" in name:
        return 70
    if "诺贝尔" in name:
        return 45
    return 60


def epub_text_chunks(path: Path) -> list[dict]:
    if path.name.startswith("."):
        return []
    items: list[dict] = []
    section_limit = epub_section_limit_for(path)
    with zipfile.ZipFile(path) as archive:
        names = [
            item
            for item in archive.namelist()
            if item.lower().endswith((".html", ".htm", ".xhtml", ".xml"))
            and not Path(item).name.startswith(".")
            and "meta-inf" not in item.lower()
        ]
        for section_index, item in enumerate(sorted(names)[:section_limit], start=1):
            try:
                raw = archive.read(item).decode("utf-8", errors="replace")
            except Exception as exc:
                print(f"skip epub section {path.name}::{item}: {exc}")
                continue
            text = strip_html_markup(raw)
            if len(text) < 120:
                continue
            title = infer_title(text)
            for local_id, part in enumerate(chunk_text(text), start=1):
                items.append(
                    {
                        "chunk_id": f"{path.stem}-epub-{section_index}-{local_id}",
                        "source": path.name,
                        "page": None,
                        "title": title,
                        "text": part,
                        "tags": tags_for(path),
                    }
                )
    return items


def infer_title(text: str) -> str:
    pieces = [part.strip() for part in text.split(" ") if part.strip()]
    if not pieces:
        return "课程材料"
    title = " ".join(pieces[:8])
    return title[:70]


def kmeans_case_chunks() -> list[dict]:
    case_dir = SOURCE_ROOT / "ML-DM_cases-main-04基于K-Means算法的信用卡高风险客户识别"
    chunks: list[dict] = [
        {
            "chunk_id": "kmeans-case-overview",
            "source": "基于K-Means算法的信用卡高风险客户识别",
            "page": None,
            "title": "K-Means客户分群案例概述",
            "text": (
                "该案例围绕信用卡客户数据开展无监督聚类分析，通过K-Means算法识别不同客户群体，"
                "并使用客户分群雷达图、不同客户类型客户数量占比饼图解释各类客户在风险暴露、消费行为、年龄、职业、账务记录等变量上的差异。"
                "教学中可用于说明聚类不是监督分类，结果解释需要回到保险和金融风险业务场景。"
            ),
            "tags": ["K-Means", "客户分群", "风险识别", "案例研学"],
        },
        {
            "chunk_id": "kmeans-case-report-guide",
            "source": "基于K-Means算法的信用卡高风险客户识别",
            "page": None,
            "title": "实验报告写作建议",
            "text": (
                "实验报告建议按业务背景、数据说明、变量处理、算法选择、聚类结果、客户画像、风险管理建议和局限反思展开。"
                "解释聚类结果时，不应只描述图形颜色和比例，还应把客户群体特征转化为授信、风控、保险定价或客户服务建议。"
            ),
            "tags": ["实验报告", "K-Means", "客户画像", "作业辅导"],
        },
    ]

    code_path = case_dir / "code" / "color.py"
    if code_path.exists():
        chunks.append(
            {
                "chunk_id": "kmeans-code-color",
                "source": "color.py",
                "page": None,
                "title": "K-Means案例可视化辅助代码",
                "text": (
                    "color.py包含HLS颜色生成和RGB/HEX颜色转换函数，用于为聚类结果图表生成区分度较高的颜色。"
                    "课堂中可用于说明数据挖掘报告不仅需要模型结果，也需要可解释、可阅读的可视化呈现。"
                ),
                "tags": ["代码解释", "K-Means", "可视化"],
            }
        )

    csv_path = case_dir / "data" / "credit_card.csv"
    if csv_path.exists():
        with csv_path.open("r", encoding="gbk", errors="replace", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
            sample_count = sum(1 for _ in reader)
        chunks.append(
            {
                "chunk_id": "kmeans-data-fields",
                "source": csv_path.name,
                "page": None,
                "title": "信用卡客户数据字段示例",
                "text": (
                    f"信用卡客户数据约包含{sample_count}条记录，字段包括："
                    + "、".join(header[:28])
                    + "。建模前应检查字段编码含义、缺失值、异常值、量纲差异和是否需要标准化。"
                ),
                "tags": ["数据字段", "K-Means", "客户分群"],
            }
        )
    return chunks


DATA_MINING_CASES = [
    {
        "folder": "ML-DM_cases-main-01基于支持向量回归的市财政收入分析",
        "title": "基于支持向量回归的市财政收入分析",
        "method": "SVR 支持向量回归、灰色预测、相关性分析",
        "scene": "财政收入预测可迁移到保险保费收入、赔付支出、风险因子预测等任务。",
        "tags": ["数据分析案例", "支持向量回归", "预测建模", "金融风险"],
    },
    {
        "folder": "ML-DM_cases-main-02基于K-Means算法的航空公司客户价值分析",
        "title": "基于K-Means算法的航空公司客户价值分析",
        "method": "K-Means 聚类、客户价值分层、雷达图画像",
        "scene": "客户价值分析可迁移到保险客户分层、续保经营、差异化服务和风险识别。",
        "tags": ["数据分析案例", "K-Means", "客户分群", "客户画像"],
    },
    {
        "folder": "ML-DM_cases-main-04基于K-Means算法的信用卡高风险客户识别",
        "title": "基于K-Means算法的信用卡高风险客户识别",
        "method": "K-Means 聚类、风险客户识别、分群可视化",
        "scene": "信用卡高风险客户识别与保险反欺诈、道德风险识别、风险定价具有相似的数据分析逻辑。",
        "tags": ["数据分析案例", "K-Means", "风险识别", "保险欺诈"],
    },
    {
        "folder": "ML-DM_cases-main-05基于决策树、梯度提升和XGBoost分类算法的O2O优惠券使用预测",
        "title": "基于决策树、梯度提升和XGBoost分类算法的O2O优惠券使用预测",
        "method": "决策树、梯度提升、XGBoost、特征工程、二分类预测",
        "scene": "二分类预测流程可迁移到保险欺诈识别、理赔风险预警和客户响应预测。",
        "tags": ["数据分析案例", "XGBoost", "分类预测", "特征工程"],
    },
    {
        "folder": "ML-DM_cases-main-06基于Apriori算法的餐饮企业菜品关联分析",
        "title": "基于Apriori算法的餐饮企业菜品关联分析",
        "method": "Apriori 关联规则、支持度、置信度、提升度",
        "scene": "关联规则可用于保险产品组合推荐、交叉销售和客户行为模式识别。",
        "tags": ["数据分析案例", "Apriori", "关联规则", "客户行为"],
    },
    {
        "folder": "ML-DM_cases-main-07基于ARIMA模型的金融服务机构资金流量预测",
        "title": "基于ARIMA模型的金融服务机构资金流量预测",
        "method": "ARIMA 时间序列、平稳性检验、资金流预测",
        "scene": "资金流量预测可连接保险公司现金流管理、资产负债管理和偿付能力监测。",
        "tags": ["数据分析案例", "ARIMA", "时间序列", "资产负债管理"],
    },
    {
        "folder": "ML-DM_cases-main-08基于Apriori算法的商品零售购物篮分析",
        "title": "基于Apriori算法的商品零售购物篮分析",
        "method": "购物篮分析、关联规则、热销品类识别",
        "scene": "购物篮分析可作为保险产品组合、附加险推荐和客户触达策略的类比案例。",
        "tags": ["数据分析案例", "Apriori", "推荐分析", "客户经营"],
    },
    {
        "folder": "ML-DM_cases-main-14基于随机森林分类器的汽车公司客户细分预测",
        "title": "基于随机森林分类器的汽车公司客户细分预测",
        "method": "随机森林分类、客户细分预测、模型评估",
        "scene": "客户细分预测可迁移到车险客户画像、续保预测和差异化风控。",
        "tags": ["数据分析案例", "随机森林", "客户细分", "车险风控"],
    },
]


def nested_case_dir(base_dir: Path) -> Path:
    children = [item for item in base_dir.iterdir() if item.is_dir()] if base_dir.exists() else []
    for child in children:
        if child.name[:2].isdigit() or "基于" in child.name:
            return child
    return base_dir


def count_rows(path: Path) -> int | None:
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
            reader = csv.reader(handle)
            next(reader, None)
            return sum(1 for _ in reader)
    except Exception:
        return None


def data_mining_case_chunks() -> list[dict]:
    chunks: list[dict] = []
    for case in DATA_MINING_CASES:
        base_dir = SOURCE_ROOT / case["folder"]
        if not base_dir.exists():
            continue
        case_dir = nested_case_dir(base_dir)
        csv_files = sorted(case_dir.glob("**/*.csv"))[:5]
        code_files = sorted(list(case_dir.glob("**/*.ipynb")) + list(case_dir.glob("**/*.py")))[:4]
        image_files = sorted(
            [
                path
                for pattern in ("**/*.jpg", "**/*.jpeg", "**/*.png")
                for path in case_dir.glob(pattern)
            ]
        )[:4]
        data_notes = []
        for csv_path in csv_files:
            rows = count_rows(csv_path)
            if rows is None:
                data_notes.append(csv_path.name)
            else:
                data_notes.append(f"{csv_path.name}（约{rows}条记录）")
        chunks.append(
            {
                "chunk_id": f"{case['folder']}-overview",
                "source": case["title"],
                "page": None,
                "title": f"{case['title']}（数据分析案例）",
                "text": (
                    f"数据分析案例《{case['title']}》已纳入课程案例库。主要方法：{case['method']}。"
                    f"保险科技迁移场景：{case['scene']}"
                    f"可用数据文件：{'、'.join(data_notes) if data_notes else '未检测到CSV文件'}。"
                    f"可用代码文件：{'、'.join(path.name for path in code_files) if code_files else '未检测到代码文件'}。"
                    f"可用图表文件：{'、'.join(path.name for path in image_files) if image_files else '未检测到图表文件'}。"
                    "教学使用时应要求学生说明业务问题、变量含义、数据清洗、模型选择、结果解释和风险管理启示。"
                ),
                "tags": sorted(set(case["tags"] + ["数据实训", "实验报告", "代码骨架"])),
            }
        )
    return chunks


def collect_sources() -> tuple[list[Path], list[Path], list[Path]]:
    pdfs: list[Path] = []
    epubs: list[Path] = []
    folders = [
        SOURCE_ROOT / "保险科技-2023级",
        SOURCE_ROOT / "AI智能",
        SOURCE_ROOT / "AI智能体",
    ]
    for folder in folders:
        if folder.exists():
            pdfs.extend(sorted(folder.glob("*.pdf")))
            epubs.extend(sorted(folder.glob("*.epub")))
    md_folder = SOURCE_ROOT / "智能体配置方案"
    markdowns = sorted(md_folder.glob("*.md")) if md_folder.exists() else []
    return pdfs, epubs, markdowns


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    chunks: list[dict] = []
    pdfs, epubs, markdowns = collect_sources()

    for path in pdfs:
        try:
            print(f"indexing pdf: {path.name}")
            path_chunks = pdf_text_chunks(path)
            if not path_chunks:
                path_chunks.append(source_catalog_chunk(path, "当前构建器没有从该PDF中抽取到足够正文，可能是扫描版、图片版或页面文字层较弱。"))
            chunks.extend(path_chunks)
        except Exception as exc:
            print(f"skip {path.name}: {exc}")
            chunks.append(source_catalog_chunk(path, f"解析该PDF时出现异常：{exc}。"))

    for path in epubs:
        try:
            print(f"indexing epub: {path.name}")
            path_chunks = epub_text_chunks(path)
            if not path_chunks:
                path_chunks.append(source_catalog_chunk(path, "当前构建器没有从该EPUB中抽取到足够正文，可能是目录结构特殊或章节文本较少。"))
            chunks.extend(path_chunks)
        except Exception as exc:
            print(f"skip {path.name}: {exc}")
            chunks.append(source_catalog_chunk(path, f"解析该EPUB时出现异常：{exc}。"))

    for path in markdowns:
        print(f"indexing md: {path.name}")
        chunks.extend(markdown_chunks(path))

    chunks.extend(kmeans_case_chunks())
    chunks.extend(data_mining_case_chunks())
    index = {
        "meta": {
            "name": "保科智问课程知识库索引",
            "built_at": datetime.now().isoformat(timespec="seconds"),
            "pdf_count": len(pdfs),
            "epub_count": len(epubs),
            "markdown_count": len(markdowns),
            "runtime_llm": "DeepSeek-compatible API（配置 DEEPSEEK_API_KEY 后启用）",
        },
        "chunks": chunks,
    }
    INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {INDEX_PATH}")
    print(f"chunks: {len(chunks)}")


if __name__ == "__main__":
    main()
