from __future__ import annotations

import html
import json
import mimetypes
import os
import re
import ssl
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from llm_client import call_deepseek, deepseek_configured
from rag_core import KnowledgeBase, build_context, classify_question, clean_source_name, local_structured_answer, mode_label, scope_label


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"
INDEX_PATH = DATA_DIR / "knowledge_index.json"


class AgentServer(ThreadingHTTPServer):
    def __init__(self, server_address, RequestHandlerClass):
        super().__init__(server_address, RequestHandlerClass)
        self.kb = KnowledgeBase(INDEX_PATH)
        self.started_at = time.time()


class Handler(SimpleHTTPRequestHandler):
    server: AgentServer

    def log_message(self, format: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.log_date_time_string(), format % args))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            return self.serve_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
        if parsed.path == "/api/status":
            return self.send_json(
                {
                    "ok": True,
                    "uptime_seconds": round(time.time() - self.server.started_at, 1),
                    "deepseek_configured": deepseek_configured(),
                    "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
                    "recommended_remote_model": "deepseek-chat",
                    "kb": self.server.kb.stats(),
                }
            )
        if parsed.path.startswith("/static/"):
            requested = (ROOT / parsed.path.lstrip("/")).resolve()
            if not str(requested).startswith(str(STATIC_DIR.resolve())):
                return self.send_error(HTTPStatus.FORBIDDEN)
            return self.serve_file(requested)
        return self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/chat":
            return self.handle_chat()
        if parsed.path == "/api/search":
            return self.handle_search()
        if parsed.path == "/api/studio":
            return self.handle_studio()
        if parsed.path == "/api/practice":
            return self.handle_practice()
        if parsed.path == "/api/platform":
            return self.handle_platform()
        if parsed.path == "/api/plan":
            return self.handle_plan()
        return self.send_error(HTTPStatus.NOT_FOUND)

    def handle_search(self) -> None:
        data = self.read_json()
        question = str(data.get("question", "")).strip()
        if not question:
            return self.send_json({"ok": False, "error": "question is required"}, status=400)
        hits = self.server.kb.search(question, top_k=int(data.get("top_k", 5)))
        return self.send_json({"ok": True, "hits": serialize_hits(hits)})

    def handle_chat(self) -> None:
        data = self.read_json()
        question = str(data.get("question", "")).strip()
        if not question:
            return self.send_json({"ok": False, "error": "question is required"}, status=400)

        requested_mode = str(data.get("mode", "auto")).strip()
        requested_scope = str(data.get("scope", "balanced")).strip()
        intent = classify_question(question) if requested_mode == "auto" else requested_mode
        hits = self.server.kb.search(question, top_k=7 if requested_scope == "explore" else 5)
        context = build_context(hits, max_chars=4300 if requested_scope == "explore" else 3600)
        web_hits = web_search(question) if requested_scope == "explore" else []
        web_context = build_web_context(web_hits)
        if web_context:
            context = f"{context}\n\n{web_context}" if context else web_context
        result = call_deepseek(question, context, scope=requested_scope) if deepseek_configured() else None
        if result and result.answer:
            answer = result.answer
            provider = result.provider
            model = result.model
            used_remote_model = result.used_remote_model
            error = result.error
        else:
            answer = local_structured_answer(question, hits, intent=intent, scope=requested_scope)
            provider = "local-retrieval"
            model = "knowledge-index"
            used_remote_model = False
            error = result.error if result else None

        return self.send_json(
            {
                "ok": True,
                "answer": answer,
                "provider": provider,
                "model": model,
                "used_remote_model": used_remote_model,
                "intent": intent,
                "intent_label": mode_label(intent),
                "scope": requested_scope,
                "scope_label": scope_label(requested_scope),
                "remote_error": error,
                "hits": serialize_hits(hits),
                "web_hits": web_hits,
            }
        )

    def handle_studio(self) -> None:
        data = self.read_json()
        artifact = str(data.get("artifact", "guide")).strip()
        topic = str(data.get("topic", "")).strip() or "保险科技课程"
        hits = self.server.kb.search(topic, top_k=8)
        context = build_context(hits, max_chars=4300)
        prompt = studio_prompt(artifact, topic)
        result = call_deepseek(prompt, context) if deepseek_configured() else None
        if result and result.answer:
            answer = result.answer
            provider = result.provider
            model = result.model
            used_remote_model = result.used_remote_model
            error = result.error
        else:
            answer = local_studio_artifact(artifact, topic, hits)
            provider = "local-retrieval"
            model = "knowledge-index"
            used_remote_model = False
            error = result.error if result else None

        return self.send_json(
            {
                "ok": True,
                "answer": answer,
                "provider": provider,
                "model": model,
                "used_remote_model": used_remote_model,
                "intent": "studio",
                "intent_label": studio_label(artifact),
                "remote_error": error,
                "hits": serialize_hits(hits),
            }
        )

    def handle_practice(self) -> None:
        data = self.read_json()
        artifact = str(data.get("artifact", "kmeans_lab")).strip()
        topic = str(data.get("topic", "")).strip() or practice_default_topic(artifact)
        hits = self.server.kb.search(topic, top_k=8)
        context = build_context(hits, max_chars=4600)
        prompt = practice_prompt(artifact, topic)
        result = call_deepseek(prompt, context, scope="balanced") if deepseek_configured() else None
        if result and result.answer:
            answer = result.answer
            provider = result.provider
            model = result.model
            used_remote_model = result.used_remote_model
            error = result.error
        else:
            answer = local_practice_artifact(artifact, topic, hits)
            provider = "local-retrieval"
            model = "knowledge-index"
            used_remote_model = False
            error = result.error if result else None

        return self.send_json(
            {
                "ok": True,
                "answer": answer,
                "provider": provider,
                "model": model,
                "used_remote_model": used_remote_model,
                "intent": (
                    "lab"
                    if artifact in {"kmeans_lab", "risk_code"}
                    else "assessment"
                    if artifact in {"homework_questions", "exam_questions", "answer_key", "blueprint"}
                    else "review"
                ),
                "intent_label": practice_label(artifact),
                "scope_label": "教学实操",
                "remote_error": error,
                "hits": serialize_hits(hits),
            }
        )

    def handle_plan(self) -> None:
        data = self.read_json()
        topic = str(data.get("topic", "")).strip() or "保险科技课程"
        plan = [
            {"stage": "课前", "activity": f"围绕“{topic}”生成3个预习问题，并要求学生标注不理解的概念。"},
            {"stage": "课中", "activity": "以小组为单位提问，智能体返回来源后由学生回到课件核验。"},
            {"stage": "案例", "activity": "选择K-Means客户分群或保险欺诈识别案例，按业务背景、变量、算法、结果解释汇报。"},
            {"stage": "课后", "activity": "使用作业辅导模式生成报告检查清单，学生据此修改自己的实验报告。"},
            {"stage": "评价", "activity": "教师汇总高频问题、知识库命中情况和作业改进点，作为下次授课依据。"},
        ]
        return self.send_json({"ok": True, "topic": topic, "plan": plan})

    def handle_platform(self) -> None:
        data = self.read_json()
        platform = str(data.get("platform", "compare")).strip()
        return self.send_json(
            {
                "ok": True,
                "answer": platform_plan(platform),
                "provider": "local-planner",
                "model": "platform-comparison",
                "used_remote_model": False,
                "intent": "platform",
                "intent_label": "平台化部署建议",
                "scope_label": "联网扩展方案",
                "hits": [],
            }
        )

    def read_json(self) -> dict:
        length = int(self.headers.get("content-length", "0"))
        raw = self.rfile.read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_file(self, path: Path, content_type: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            return self.send_error(HTTPStatus.NOT_FOUND)
        mime = content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def clean_web_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_duckduckgo_url(value: str) -> str:
    url = html.unescape(value or "")
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    if "uddg" in params and params["uddg"]:
        return unquote(params["uddg"][0])
    if url.startswith("/link?") or url.startswith("/web?"):
        return "https://www.sogou.com" + url
    if url.startswith("/"):
        return "https://www.sogou.com" + url
    return url



def extract_search_queries(question: str) -> list[str]:
    """Turn an instruction-style classroom question into focused web queries."""

    raw = question.strip()
    quoted = re.findall(r"[“\"']([^”\"']{2,80})[”\"']", raw)
    candidates: list[str] = [q.strip() for q in quoted if q.strip()]

    cleaned = raw
    for token in [
        "请使用开放拓展", "开放拓展", "请联网搜索", "联网搜索", "搜索", "并回答",
        "并总结", "总结", "回答", "列出", "至少", "网页来源", "来源标题", "现在是否已经联网",
        "现在联网了吗", "必须", "请", "一下", "我", "你", "能不能", "帮我",
    ]:
        cleaned = cleaned.replace(token, " ")
    cleaned = re.sub(r"[，。！？；：、,.!?;:|/\\]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned:
        candidates.append(cleaned)

    has_insurance = any(word in raw for word in ["保险", "保科", "InsurTech", "insurtech"])
    has_trend = any(word in raw for word in ["趋势", "发展", "行业", "前景", "2026"])
    if has_insurance and has_trend:
        candidates.extend([
            "2026 保险科技 趋势",
            "保险科技 InsurTech 2026 趋势",
            "2026 InsurTech insurance technology trends",
            "保险科技 发展趋势 生成式AI 风险管理",
        ])
    elif has_insurance:
        candidates.extend(["保险科技 InsurTech", "保险科技 发展趋势"])

    seen: set[str] = set()
    queries: list[str] = []
    for item in candidates:
        item = re.sub(r"\s+", " ", item).strip()
        if len(item) < 2 or item in seen:
            continue
        seen.add(item)
        queries.append(item)
        if len(queries) >= 6:
            break
    return queries or [raw]


def duckduckgo_search(query: str, limit: int = 4) -> list[dict]:
    url = f"https://duckduckgo.com/html/?q={quote_plus(query)}"
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10, context=ssl._create_unverified_context()) as response:
            page = response.read().decode("utf-8", errors="replace")
    except Exception:
        return []

    results: list[dict] = []
    for match in re.finditer(r"<a[^>]+class=\"result__a\"[^>]+href=\"([^\"]+)\"[^>]*>([\s\S]*?)</a>([\s\S]{0,1200})", page):
        title = clean_web_text(match.group(2))
        link = normalize_duckduckgo_url(match.group(1))
        snippet_match = re.search(r"<a[^>]+class=\"result__snippet\"[^>]*>([\s\S]*?)</a>", match.group(3))
        snippet = clean_web_text(snippet_match.group(1) if snippet_match else "")
        if title and link:
            results.append({"title": title, "url": link, "snippet": snippet, "engine": "DuckDuckGo"})
        if len(results) >= limit:
            break
    return results

def sogou_search(query: str, limit: int = 4) -> list[dict]:
    url = f"https://www.sogou.com/web?query={quote_plus(query)}"
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10, context=ssl._create_unverified_context()) as response:
            page = response.read().decode("utf-8", errors="replace")
    except Exception:
        return []

    results: list[dict] = []
    for match in re.finditer(r"<h3 class=\"vr-title[^\"]*\"[\s\S]*?<a[^>]+href=\"([^\"]+)\"[^>]*>([\s\S]*?)</a>", page):
        title = clean_web_text(match.group(2))
        link = html.unescape(match.group(1))
        after = page[match.end(): match.end() + 1600]
        snippet_match = re.search(r"<(?:p|span|div)[^>]+class=\"[^\"]*(?:str_info|text-layout|summary|fz-mid|citeurl)[^\"]*\"[^>]*>([\s\S]*?)</(?:p|span|div)>", after)
        snippet = clean_web_text(snippet_match.group(1) if snippet_match else "")
        if title and link:
            results.append({"title": title, "url": link, "snippet": snippet, "engine": "搜狗搜索"})
        if len(results) >= limit:
            break
    return results


def bing_rss_search(query: str, limit: int = 4) -> list[dict]:
    search_url = f"https://www.bing.com/search?format=rss&q={quote_plus(query)}"
    request = urllib.request.Request(
        search_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10, context=ssl._create_unverified_context()) as response:
            raw = response.read()
        root = ET.fromstring(raw)
    except Exception:
        return []

    results: list[dict] = []
    for item in root.findall("./channel/item"):
        title = clean_web_text(item.findtext("title") or "")
        link = clean_web_text(item.findtext("link") or "")
        snippet = clean_web_text(item.findtext("description") or "")
        if title and link:
            results.append({"title": title, "url": link, "snippet": snippet, "engine": "Bing RSS"})
        if len(results) >= limit:
            break
    return results




AUTHORITY_DOMAINS = [
    ("deloitte.com", "德勤"),
    ("mckinsey.com", "麦肯锡"),
    ("swissre.com", "Swiss Re"),
    ("iais.org", "国际保险监督官协会 IAIS"),
    ("oecd.org", "OECD"),
    ("genevaassociation.org", "Geneva Association"),
    ("iachina.cn", "中国保险行业协会"),
    ("nfra.gov.cn", "国家金融监督管理总局"),
    ("spglobal.com", "S&P Global"),
    ("iii.org", "Insurance Information Institute"),
    ("weforum.org", "世界经济论坛"),
    ("pwc.com", "普华永道"),
    ("ey.com", "安永"),
    ("kpmg.com", "毕马威"),
]


CURATED_AUTHORITY_SOURCES = [
    {
        "title": "中国保险行业协会：《中国保险科技发展报告（2024）》",
        "url": "https://www.iachina.cn/art/2025/8/12/art_22_108572.html",
        "snippet": "中国保险行业协会围绕行业数字金融发展、数字化转型、科技赋能高质量发展开展调研，报告覆盖云计算、数据要素、人工智能、网络与数据安全、物联网、无人机，以及车险、农险、责任险、寿险、养老险、健康险、巨灾险等应用场景。",
        "engine": "权威机构｜中国保险行业协会",
        "authority_score": 99,
    },
    {
        "title": "IAIS：Digital innovation（保险监管与数字创新）",
        "url": "https://www.iais.org/activities-topics/digital-innovation/",
        "snippet": "国际保险监督官协会将数字创新作为保险监管的重要议题，关注人工智能、数据分析、监管科技与保险消费者保护等问题。",
        "engine": "权威机构｜IAIS",
        "authority_score": 98,
    },
    {
        "title": "OECD：Technology and innovation in the insurance sector",
        "url": "https://www.oecd.org/en/publications/technology-and-innovation-in-the-insurance-sector_ddf9df41-en.html",
        "snippet": "OECD 报告梳理保险业技术创新和 InsurTech 融资、保险公司与科技创业企业互动等问题，可作为保险科技研究的国际组织参考。",
        "engine": "权威机构｜OECD",
        "authority_score": 97,
    },
    {
        "title": "Deloitte：Insurer of the future",
        "url": "https://www.deloitte.com/global/en/industries/financial-services/perspectives/insurer-of-the-future.html",
        "snippet": "德勤指出，RPA、人工智能、高级分析、物联网和替代数据正在改变核保、定价、客户服务和风险评估，说明保险科技已进入保险价值链核心环节。",
        "engine": "权威机构｜Deloitte",
        "authority_score": 96,
    },
    {
        "title": "McKinsey：Insurance insights",
        "url": "https://www.mckinsey.com/industries/financial-services/our-insights/insurance",
        "snippet": "麦肯锡保险专题持续关注保险业增长、数字化转型、生成式人工智能、客户经营和运营效率提升，可用于观察保险科技对行业战略和组织能力的影响。",
        "engine": "权威机构｜McKinsey",
        "authority_score": 95,
    },
    {
        "title": "IAIS：FinTech Developments in the Insurance Industry",
        "url": "https://www.iais.org/uploads/2022/01/Report_on_FinTech_Developments_in_the_Insurance_Industry.pdf",
        "snippet": "IAIS 关于保险业 FinTech 发展的报告讨论 InsurTech 创新驱动因素、保险业影响和监管关注，是理解保险科技制度环境和风险边界的重要资料。",
        "engine": "权威机构｜IAIS 报告",
        "authority_score": 94,
    },
    {
        "title": "OECD：Artificial intelligence policy and governance",
        "url": "https://www.oecd.org/en/topics/artificial-intelligence",
        "snippet": "OECD 关于人工智能治理的专题强调可信、安全、负责任的 AI 政策框架，对保险科技中的算法治理、隐私保护和公平性研究具有参考价值。",
        "engine": "权威机构｜OECD AI",
        "authority_score": 93,
    },
    {
        "title": "Swiss Re Institute：Insurance research and risk knowledge",
        "url": "https://www.swissre.com/institute/",
        "snippet": "Swiss Re Institute 发布保险风险、宏观趋势、韧性、自然灾害和新兴风险研究，可为保险科技中的风险识别、定价和行业趋势判断提供再保险机构视角。",
        "engine": "权威机构｜Swiss Re Institute",
        "authority_score": 92,
    },
    {
        "title": "国家金融监督管理总局：保险监管与数字金融政策信息",
        "url": "https://www.nfra.gov.cn/",
        "snippet": "国家金融监督管理总局发布金融监管、保险监管和数字金融相关政策信息，可用于核验保险科技应用的监管边界和合规要求。",
        "engine": "权威机构｜国家金融监督管理总局",
        "authority_score": 91,
    },
]


def curated_authority_sources(question: str) -> list[dict]:
    if not any(word in question for word in ["保险", "保科", "InsurTech", "insurtech", "insurance"]):
        return []
    return [dict(item) for item in CURATED_AUTHORITY_SOURCES]


def authority_score(item: dict) -> int:
    url = (item.get("url") or "").lower()
    title = (item.get("title") or "").lower()
    for idx, (domain, label) in enumerate(AUTHORITY_DOMAINS):
        if domain in url or label.lower() in title:
            return 100 - idx
    return 0


def authoritative_queries(question: str) -> list[str]:
    raw = question.lower()
    if not any(word in question for word in ["保险", "保科", "InsurTech", "insurtech", "insurance"]):
        return []
    queries = [
        "site:deloitte.com insurance industry outlook 2026 AI insurance",
        "site:mckinsey.com insurance technology AI trends insurance",
        "site:swissre.com insurance technology AI insurance trends",
        "site:iais.org fintech insurtech insurance supervision",
        "site:oecd.org insurance artificial intelligence technology",
        "site:genevaassociation.org digital insurance artificial intelligence",
        "site:iachina.cn 保险科技 发展报告",
        "site:nfra.gov.cn 保险 科技 监管",
        "site:spglobal.com insurance technology AI trends",
        "site:iii.org insurance technology trends",
    ]
    if "2026" in raw:
        queries.insert(0, "site:deloitte.com 2026 insurance industry outlook")
        queries.insert(1, "site:swissre.com insurance outlook 2026")
    return queries

def web_result_relevant(item: dict, query: str) -> bool:
    text = f"{item.get('title', '')} {item.get('snippet', '')} {item.get('url', '')}".lower()
    blocked = ["dictionary", "wikipedia", "microsoft support", "answers.microsoft", "farmers.com"]
    if any(word in text for word in blocked):
        return False
    if any(word in query for word in ["保险", "保科", "insurtech", "InsurTech"]):
        return any(word in text for word in ["保险", "insur", "insurance", "insurtech", "风险", "理赔", "核保"])
    return True

def web_search(query: str, limit: int = 8) -> list[dict]:
    """Search authoritative sources first, then pass results to DeepSeek as context."""

    query = query.strip()
    if not query:
        return []
    candidate_queries = authoritative_queries(query) + extract_search_queries(query)

    seen: set[str] = set()
    collected: list[dict] = []
    for item in curated_authority_sources(query):
        key = item.get("url", "")
        if key and key not in seen:
            seen.add(key)
            collected.append(item)
    if len(collected) >= limit:
        return collected[:limit]

    for candidate in candidate_queries:
        for searcher in (duckduckgo_search, sogou_search, bing_rss_search):
            for item in searcher(candidate, limit=4):
                key = item.get("url", "")
                if not key or key in seen or not web_result_relevant(item, candidate):
                    continue
                item["authority_score"] = authority_score(item)
                if item["authority_score"] > 0:
                    item["engine"] = f"权威来源｜{item.get('engine', '网页搜索')}"
                seen.add(key)
                collected.append(item)
        if len(collected) >= limit + 4:
            break

    collected.sort(key=lambda x: (x.get("authority_score", 0), len(x.get("snippet", ""))), reverse=True)

    diversified: list[dict] = []
    used_hosts: set[str] = set()
    for item in collected:
        host = urlparse(item.get("url", "")).netloc.lower().replace("www.", "")
        if host in used_hosts and len(diversified) >= 4:
            continue
        used_hosts.add(host)
        diversified.append(item)
        if len(diversified) >= limit:
            break
    return diversified


def build_web_context(web_hits: list[dict]) -> str:
    if not web_hits:
        return ""
    lines = ["联网搜索摘要（系统已优先检索权威机构与公开网页；开放拓展回答必须结合以下网页标题、链接和摘要，引用前需人工核验网页来源和发布日期）："]
    for idx, item in enumerate(web_hits, 1):
        lines.append(f"{idx}. 来源类型：{item.get('engine', '网页搜索')}")
        lines.append(f"   标题：{item.get('title', '')}")
        lines.append(f"   链接：{item.get('url', '')}")
        if item.get("snippet"):
            lines.append(f"   摘要：{item.get('snippet')}")
    return "\n".join(lines)


def serialize_hits(hits) -> list[dict]:
    return [
        {
            "chunk_id": hit.chunk.chunk_id,
            "source": clean_source_name(hit.chunk.source),
            "page": hit.chunk.page,
            "title": hit.chunk.title,
            "score": hit.score,
            "tags": hit.chunk.tags,
            "snippet": hit.highlights[0] if hit.highlights else hit.chunk.text[:160],
            "text": hit.chunk.text,
        }
        for hit in hits
    ]


def studio_label(artifact: str) -> str:
    return {
        "guide": "资料转化｜学习指南",
        "brief": "资料转化｜资料速览",
        "discussion": "资料转化｜课堂讨论",
    }.get(artifact, "资料转化")


def studio_prompt(artifact: str, topic: str) -> str:
    label = studio_label(artifact)
    tasks = {
        "guide": (
            "请基于课程资料生成一份面向学生的 Markdown 学习指南。"
            "必须包含：核心概念表、三步学习路径、易错点、课后自测题。"
        ),
        "brief": (
            "请基于课程资料生成一份 Markdown 资料速览。"
            "必须包含：资料主题、关键事实、课程相关性、可追溯来源表。"
        ),
        "discussion": (
            "请生成课堂讨论工作单。必须包含：导入问题、小组任务、教师追问、评价维度。"
        ),
    }
    return (
        f"主题：{topic}\n"
        f"产物类型：{label}\n"
        f"{tasks.get(artifact, tasks['guide'])}\n"
        "请使用清晰 Markdown，适度使用表情符号，所有事实必须基于上下文资料。"
    )


def local_studio_artifact(artifact: str, topic: str, hits) -> str:
    rows = []
    for idx, hit in enumerate(hits[:5], 1):
        page = f"第{hit.chunk.page}页" if hit.chunk.page else "无页码"
        snippet = (hit.highlights[0] if hit.highlights else hit.chunk.text[:120]).replace("|", "｜")
        rows.append(f"| {idx} | {clean_source_name(hit.chunk.source).replace('|', '｜')} | {page} | {snippet} |")
    source_table = (
        "| # | 来源 | 位置 | 命中内容 |\n"
        "|---|---|---|---|\n"
        + ("\n".join(rows) if rows else "| 1 | 当前知识库 | 无 | 未命中足够片段 |")
    )
    if artifact == "brief":
        return (
            f"## 📌 资料速览：{topic}\n"
            "- **主题定位**：围绕课程资料快速提炼知识入口。\n"
            "- **适用场景**：课前预习、教师备课、案例材料定位。\n"
            "- **核验方式**：优先回到下表来源页或资料原文。\n\n"
            "## 📚 来源\n"
            f"{source_table}\n\n"
            "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
        )
    if artifact == "discussion":
        return (
            f"## 🧑‍🏫 课堂讨论：{topic}\n"
            "| 环节 | 任务 |\n"
            "|---|---|\n"
            "| 导入问题 | 这个主题对应保险业务中的哪类风险或决策？ |\n"
            "| 小组任务 | 从资料中找出一个概念、一个业务场景和一个模型方法。 |\n"
            "| 教师追问 | 模型输出能否直接转化为核保、理赔或定价决策？为什么？ |\n"
            "| 评价维度 | 概念准确性、来源引用、业务解释、伦理合规意识。 |\n\n"
            "## 📚 来源\n"
            f"{source_table}\n\n"
            "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
        )
    return (
        f"## 📘 学习指南：{topic}\n"
        "| 模块 | 学习任务 |\n"
        "|---|---|\n"
        "| 核心概念 | 找出定义、边界和易混概念。 |\n"
        "| 业务场景 | 说明它对应核保、理赔、定价、风控还是监管。 |\n"
        "| 方法连接 | 思考能否用机器学习、深度学习或规则模型辅助判断。 |\n"
        "| 自测问题 | 用自己的话解释，并指出至少一个课程来源。 |\n\n"
        "## 📚 来源\n"
        f"{source_table}\n\n"
        "> AI生成，仅供学习参考，重要结论请核验课程资料原文。"
    )


def practice_label(artifact: str) -> str:
    return {
        "kmeans_lab": "数据实训｜K-Means流程",
        "risk_code": "数据实训｜风险识别代码",
        "rubric": "作业批改｜评分量表",
        "review_demo": "作业批改｜模拟反馈",
        "homework_questions": "命题生成｜课后作业题",
        "exam_questions": "命题生成｜考试题组",
        "answer_key": "命题生成｜答案要点",
        "blueprint": "命题生成｜命题蓝图",
    }.get(artifact, "数据实训")


def practice_default_topic(artifact: str) -> str:
    return {
        "kmeans_lab": "K-Means客户分群数据分析实操",
        "risk_code": "机器学习与深度学习风险识别代码流程",
        "rubric": "保险科技数据分析作业批改量表",
        "review_demo": "K-Means客户分群实验报告批改反馈",
        "homework_questions": "保险科技课后作业题生成",
        "exam_questions": "保险科技阶段测验与考试题生成",
        "answer_key": "保险科技作业与考试答案要点",
        "blueprint": "保险科技课程命题蓝图",
    }.get(artifact, "保险科技数据分析实训")


def practice_prompt(artifact: str, topic: str) -> str:
    tasks = {
        "kmeans_lab": (
            "请生成面向学生的K-Means数据分析实训指导。必须包含：业务问题、手动操作步骤、"
            "Python代码骨架、每步输出怎么看、学生需要自己修改的TODO。"
        ),
        "risk_code": (
            "请生成风险识别建模的教学代码流程。必须包含：数据读取、标签定义、训练测试划分、"
            "基准模型、评估指标、可解释性提醒。代码只给骨架，不替学生完成全部作业。"
        ),
        "rubric": (
            "请生成数据分析作业批改量表。必须包含：评分维度、分值、优秀表现、常见问题、教师复核提醒。"
        ),
        "review_demo": (
            "请生成一份模拟作业批改反馈。必须包含：优点、主要问题、逐条修改建议、下一版提交清单。"
        ),
        "homework_questions": (
            "请生成一组面向课后练习的作业题。必须包含：题目目标、题型组合、基础题、案例分析题、"
            "数据实训题、提交要求、学术诚信提醒。题目应引导学生自己分析，不能直接给完整作业成品。"
        ),
        "exam_questions": (
            "请生成一套阶段测验或考试题组。必须包含：单选题、判断/辨析题、简答题、案例分析题、"
            "数据分析应用题，并标注考查知识点、难度和建议分值。"
        ),
        "answer_key": (
            "请为作业或考试题生成参考答案要点。必须包含：答案要点、评分细则、常见失分点、"
            "教师复核提醒。不要写成学生可直接提交的完整长文。"
        ),
        "blueprint": (
            "请生成课程命题蓝图。必须包含：知识模块、能力目标、题型、难度分布、分值建议、"
            "对应课程材料来源和命题注意事项。"
        ),
    }
    return (
        f"主题：{topic}\n"
        f"产物类型：{practice_label(artifact)}\n"
        f"{tasks.get(artifact, tasks['kmeans_lab'])}\n"
        "请使用漂亮 Markdown。代码必须放在 Python 代码块中，并保留教学注释和 TODO。"
        "不要输出可直接提交的完整作业，只输出教学脚手架、批改意见和操作引导。"
    )


def local_practice_artifact(artifact: str, topic: str, hits) -> str:
    if artifact in {"homework_questions", "exam_questions", "answer_key", "blueprint"}:
        return local_assessment_artifact(artifact, topic, hits)
    intent = "lab" if artifact in {"kmeans_lab", "risk_code"} else "review"
    question = {
        "kmeans_lab": f"生成{topic}的手动操作流程和Python代码骨架",
        "risk_code": f"生成{topic}的风险识别建模代码流程",
        "rubric": f"生成{topic}",
        "review_demo": f"批改{topic}",
    }.get(artifact, topic)
    return local_structured_answer(question, hits, intent=intent, scope="balanced")


def local_assessment_artifact(artifact: str, topic: str, hits) -> str:
    rows = []
    for idx, hit in enumerate(hits[:4], 1):
        page = f"第{hit.chunk.page}页" if hit.chunk.page else "无页码"
        rows.append(
            f"| {idx} | {clean_source_name(hit.chunk.source).replace('|', '｜')} | {page} | "
            f"{(hit.highlights[0] if hit.highlights else hit.chunk.text[:90]).replace('|', '｜')} |"
        )
    source_table = (
        "| # | 来源 | 位置 | 支持内容 |\n"
        "|---|---|---|---|\n"
        + ("\n".join(rows) if rows else "| 1 | 当前知识库 | 无 | 未命中足够片段 |")
    )
    if artifact == "exam_questions":
        return (
            f"## 🧾 考试题组：{topic}\n\n"
            "| 题型 | 题目 | 考查点 | 分值 |\n"
            "|---|---|---|---|\n"
            "| 单选 | 下列哪项最能体现保险科技中的模型风险？ | 概念辨析 | 5 |\n"
            "| 辨析 | “机器学习模型准确率越高，保险风控效果一定越好。”请判断并说明理由。 | 泛化能力与业务约束 | 10 |\n"
            "| 简答 | 说明道德风险、逆向选择与保险欺诈识别之间的关系。 | 保险风险理论 | 15 |\n"
            "| 案例分析 | 给定客户分群结果，解释各类客户的风险特征和管理策略。 | K-Means与客户画像 | 25 |\n"
            "| 数据应用 | 设计一个保险风险识别建模流程，写出变量、模型、评估指标和伦理注意事项。 | 数据分析综合应用 | 45 |\n\n"
            "## 📚 命题依据\n"
            f"{source_table}\n\n"
            "> AI生成，供教师命题参考，正式试题请教师复核。"
        )
    if artifact == "answer_key":
        return (
            f"## ✅ 答案要点：{topic}\n\n"
            "| 题目类型 | 答案要点 | 评分细则 | 常见失分点 |\n"
            "|---|---|---|---|\n"
            "| 概念辨析 | 说清定义、边界、保险业务含义 | 概念准确4分，业务联系4分，表达2分 | 只背定义，不联系场景 |\n"
            "| 案例分析 | 解释业务背景、变量、模型结果和风控启示 | 逻辑链条完整，结论可核验 | 把图表描述当作业务解释 |\n"
            "| 数据应用 | 写出数据处理、建模、评估、解释和合规步骤 | 方法合理，指标清楚，注意隐私和偏差 | 只有代码，没有模型评价 |\n\n"
            "## 📚 参考依据\n"
            f"{source_table}\n\n"
            "> AI生成，不能替代教师最终判分。"
        )
    if artifact == "blueprint":
        return (
            f"## 📐 命题蓝图：{topic}\n\n"
            "| 模块 | 能力目标 | 题型 | 难度 | 建议分值 |\n"
            "|---|---|---|---|---|\n"
            "| 保险科技基础 | 解释基本概念和应用场景 | 单选/简答 | 低 | 20 |\n"
            "| 风险管理与欺诈识别 | 分析道德风险、逆向选择和欺诈识别 | 辨析/案例 | 中 | 25 |\n"
            "| 机器学习方法 | 说明分类、聚类、预测模型的适用边界 | 简答/应用 | 中 | 25 |\n"
            "| 数据分析实训 | 设计建模流程并解释结果 | 综合题 | 高 | 30 |\n\n"
            "## 📚 对应资料\n"
            f"{source_table}\n\n"
            "> AI生成，建议教师根据授课进度调整题量和分值。"
        )
    return (
        f"## ✍️ 课后作业题：{topic}\n\n"
        "1. **概念题**：用自己的话解释道德风险、逆向选择和保险欺诈的区别，并各举一个保险科技场景。\n"
        "2. **案例题**：选择一个客户分群或风险识别案例，说明业务问题、关键变量、算法步骤和结果解释。\n"
        "3. **数据实训题**：基于给定数据，完成缺失值检查、特征标准化、模型训练和结果可视化，提交代码截图与解释。\n"
        "4. **反思题**：说明AI模型用于保险风控时可能带来的隐私、偏差和责任问题。\n\n"
        "## 提交要求\n"
        "- 报告需包含课程依据、方法步骤、结果解释和个人反思。\n"
        "- 不得直接复制AI回答，AI生成内容需要标注并二次核验。\n\n"
        "## 📚 作业依据\n"
        f"{source_table}"
    )


def platform_plan(platform: str) -> str:
    if platform == "connect":
        return (
            "## 🔌 联网搜索怎么接入\n"
            "有三条路线，按省事程度排序：\n\n"
            "| 路线 | 怎么接 | 适合情况 |\n"
            "|---|---|---|\n"
            "| Coze/扣子 | 创建智能体 → 上传课程知识库 → 添加网页搜索/URL读取/HTTP类插件 → 在提示词里要求区分课程依据和联网拓展 | 最快做出可分享链接 |\n"
            "| Dify | 创建 Chatflow/Workflow → 知识库检索节点 → Tool 或 HTTP Request 节点调用搜索API → LLM节点综合回答 | 最适合写清楚技术路线 |\n"
            "| 直接改本网页 | 在 `app.py` 新增 `/api/web_search` → 调搜索API → 把网页摘要和本地RAG一起传给DeepSeek | 最可控，但要另买/配置搜索API |\n\n"
            "## 🧩 Dify推荐工作流\n"
            "```text\n"
            "Start(user_query)\n"
            "  → Knowledge Retrieval(课程知识库)\n"
            "  → Tool/HTTP Request(网页搜索，query=user_query)\n"
            "  → LLM(DeepSeek，输出：课程依据/联网拓展/待核验)\n"
            "  → Answer\n"
            "```\n\n"
            "LLM节点提示词可写：\n"
            "> 请先基于课程知识库回答；网页搜索结果只放入“联网拓展”，不得把网页内容写成课程原文。涉及政策、医学、金融风险和精算结论时，标注“待教师核验”。\n\n"
            "## 🚀 Coze/扣子接入步骤\n"
            "1. 创建一个“保科智问”智能体。\n"
            "2. 上传课程 PDF/EPUB、案例说明和系统提示词到知识库。\n"
            "3. 在插件/工具里添加网页搜索、URL读取或HTTP请求能力。\n"
            "4. 在工作流中设置：用户问题 → 知识库检索 → 搜索插件 → 大模型综合回答。\n"
            "5. 发布为网页链接或课堂使用链接。\n\n"
            "## 🧠 实施路线\n"
            "当前版本已在“开放拓展”中接入可达的公开搜索结果，并将网页标题、链接和摘要交给 DeepSeek 生成联网拓展回答；外部资料会单独标注为“联网拓展”，正式引用前仍需教师核验。"
        )
    if platform == "coze":
        return (
            "## 🚀 Coze/扣子快速部署方案\n"
            "| 模块 | 配置建议 |\n"
            "|---|---|\n"
            "| 知识库 | 上传课程 PDF/EPUB、案例说明和使用手册，开启语义检索 |\n"
            "| 模型 | 优先选择国产模型或可接入 DeepSeek 的模型服务 |\n"
            "| 插件 | 如需实时资料，可接入网页搜索、URL读取或HTTP请求插件 |\n"
            "| 工作流 | 按“问题分类→知识库检索→回答生成→引用核验→学习建议”配置 |\n"
            "| 发布 | 适合生成可分享链接、嵌入网页或课堂快速演示 |\n\n"
            "## ✅ 适用判断\n"
            "- **优点**：搭建快、使用方便，插件和发布能力较强，适合后续课堂试用或平台化分享。\n"
            "- **限制**：平台规则和计费更受厂商影响，深度定制、源码展示和可复现实验不如自建网页灵活。\n\n"
            "> 适用定位：Coze 可作为后续课堂分享版本；当前保科智问网页版应用用于展示课程知识库、教学任务和本地可复现能力。"
        )
    if platform == "dify":
        return (
            "## 🧩 Dify可控部署方案\n"
            "| 模块 | 配置建议 |\n"
            "|---|---|\n"
            "| App类型 | Chatbot 或 Workflow；若要严格流程，选 Workflow |\n"
            "| 知识库 | 建立《保险科技课程知识库》，设置 Top-K 与相似度阈值 |\n"
            "| 模型 | 接入 DeepSeek 等国产大模型接口，便于切换和成本控制 |\n"
            "| 联网 | 用 HTTP Request 或 Web Search 工具接入外部网页资料，并要求标注“联网拓展” |\n"
            "| 观测 | 查看命中率、调用量、失败率，便于写应用效果分析 |\n\n"
            "## ✅ 适用判断\n"
            "- **优点**：工作流清楚、可控性强、适合写开发报告，后续私有部署空间更大。\n"
            "- **限制**：初次配置比 Coze 稍复杂，页面展示不如自建网页贴合本案例审美。\n\n"
            "> 适用定位：Dify 更适合后续进行工作流管理、模型切换和私有化部署。"
        )
    return (
        "## 🧭 平台选择结论\n"
        "| 方案 | 更适合什么 | 不适合什么 |\n"
        "|---|---|---|\n"
        "| 自建网页 + DeepSeek | 本地复现、源码展示、界面设计、可控RAG、成本说明 | 需要大规模公开发布、接入大量平台插件 |\n"
        "| Coze/扣子 | 快速做可分享智能体、接插件、课堂使用、低代码搭建 | 深度定制、源码可复现、长期平台独立性 |\n"
        "| Dify | 可控工作流、知识库/RAG、模型切换、私有化或二开 | 最快演示和最精细前端审美 |\n\n"
        "## ✅ 路线选择\n"
        "当前版本采用 **保科智问网页版应用 + DeepSeek 国产模型 + 本地知识库检索**，便于在普通电脑上复现和课堂试用。"
        "如后续面向更多学生长期开放，可进一步部署到 Coze、Dify 或学校自有平台，"
        "并按需要接入网页搜索插件实现实时互联网拓展。\n\n"
        "## 🌐 联网知识边界\n"
        "- 当前网页默认不直接抓取互联网，避免课程场景中引入来源不稳定的网页内容。\n"
        "- **课程+通识/开放拓展** 模式允许模型补充通用机器学习、风险管理知识，但会把它和课程依据分开。\n"
        "- 本网页应用的“开放拓展”已支持先检索公开网页结果，再交给 DeepSeek 组织回答；如迁移到 Coze/Dify，也可继续使用网页搜索或 URL 读取插件。"
    )


def main() -> None:
    if not INDEX_PATH.exists():
        raise SystemExit(
            f"Missing index: {INDEX_PATH}\n"
            "Run: python scripts/build_index.py"
        )
    port = int(os.environ.get("PORT", "8768"))
    host = os.environ.get("HOST", "127.0.0.1")
    httpd = AgentServer((host, port), Handler)
    print(f"保科智问已启动：http://{host}:{port}")
    print("DeepSeek API 接入:", "已读取配置" if deepseek_configured() else "等待读取配置")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在退出...")


if __name__ == "__main__":
    main()
