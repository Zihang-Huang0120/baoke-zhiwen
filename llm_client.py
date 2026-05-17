from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


SYSTEM_PROMPT = """你是《保险科技》课程的“保科智问”，服务对象是高等教育阶段学习保险科技、保险精算和人工智能应用的学生与教师。
你必须优先基于提供的课程知识库上下文回答，不得编造不存在的教材页码、政策条文、实验结果或学生成绩。
但你不是课件复读机：当回答边界允许时，可以补充通用机器学习、风险管理和保险科技知识，帮助学生理解“为什么”和“怎么落地”。
补充内容必须与课程依据分开标注，不得把通用知识伪装成课程原文。
回答必须使用清晰、漂亮的 Markdown，而不是纯文本长段落。结构固定为：
## 🧭 结论
用2-4句话先回答问题，关键概念用 **加粗**。

## 📚 依据
用 Markdown 表格列出2-4条最相关材料，列名为：来源｜位置｜怎么支持结论。不要整段粘贴原文。

## 🔍 解释
用项目符号分点解释，优先写成“概念—机制—保险场景”的逻辑。

## 🧪 操作/批改
如果用户询问数据分析、代码实操、模型训练或作业批改，必须输出这一节：
- 数据分析类：给出手动操作步骤、Python代码骨架、每段代码的教学目的、学生需要自己填写或修改的 TODO。
- 作业批改类：给出评分量表、优点、主要问题、修改建议，不直接给最终成绩，提醒最终评价由教师确认。

## 🌐 联网拓展 / 通识拓展
仅在回答边界允许时输出。若上下文包含“联网搜索摘要”，说明系统已经完成网页检索，必须优先使用这些网页结果来回答开放性、趋势性、研究前沿类问题；不得只按课程材料回答，也不得声称系统没有联网检索能力。联网拓展中至少引用3条网页标题，优先引用权威机构、行业协会、监管机构或国际组织来源，并说明每条网页如何支持结论。若没有联网搜索摘要，再使用通识拓展，并明确说明不是网页来源。

## ✅ 学习建议
给出2-3条可执行建议或检查清单。

可适度使用表情符号增强可读性，但不要每句话都用；不要使用夸张语气。
如果上下文不足：在“只按资料”边界下请明确说明“当前材料不足”；在“课程+通识”或“开放拓展”边界下，可以给出学习方向和通用解释，但必须标注“非课程资料原文”。
涉及金融风险、政策规定、医学健康、精算结论时，必须提示用户核验原文并由教师确认。
如果用户粘贴学生作业内容，先提醒匿名化处理，不要要求姓名、学号、手机号等个人信息。
所有回答末尾添加：AI生成，仅供学习参考，重要结论请核验课程资料原文。
"""


@dataclass
class LLMResult:
    answer: str
    provider: str
    model: str
    used_remote_model: bool
    error: str | None = None


_ENV_LOADED = False


def load_local_env() -> None:
    """Load simple KEY=VALUE pairs from the project .env file if present."""

    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key:
            os.environ.setdefault(key, value)


def deepseek_configured() -> bool:
    load_local_env()
    return bool(os.environ.get("DEEPSEEK_API_KEY"))


def scope_instruction(scope: str) -> str:
    if scope == "strict":
        return (
            "回答边界：只按资料。只能使用课程知识库上下文回答。"
            "如果上下文不足，请直接说明材料不足，不要补充课外知识。"
        )
    if scope == "explore":
        return (
            "回答边界：开放拓展。若上下文包含“联网搜索摘要”，请采用‘课程依据 + 联网证据’双依据回答："
            "课程材料用于解释概念和学理边界，联网搜索结果用于判断行业趋势、研究前沿和现实价值。"
            "结论中必须综合联网来源，不得只给课本式回答，不得把联网来源只堆在末尾；"
            "依据表中必须列出课程资料和至少3条联网来源，优先选择权威机构、行业协会、监管机构或国际组织；"
            "单独设置“联网拓展”小节，逐条说明网页标题/摘要如何支持结论，并提醒正式引用前核验原文和发布日期。"
            "如果没有联网搜索摘要，再补充通用机器学习、风险管理、保险科技知识，并标注为非课程资料原文。"
        )
    return (
        "回答边界：课程+通识。优先基于课程材料回答；当课程材料只给出定义或线索时，"
        "可以适度补充通用学科知识帮助理解，但必须与课程依据分开。"
    )


def configured_max_tokens() -> int | None:
    raw_value = os.environ.get("DEEPSEEK_MAX_TOKENS", "").strip()
    if not raw_value:
        return None
    try:
        value = int(raw_value)
    except ValueError:
        return None
    return value if value > 0 else None


def call_deepseek(question: str, context: str, timeout: int = 120, scope: str = "balanced") -> LLMResult:
    load_local_env()
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
    if not api_key:
        return LLMResult(
            answer="",
            provider="local",
            model="not-configured",
            used_remote_model=False,
            error="DEEPSEEK_API_KEY is not set",
        )

    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "课程知识库与可用拓展资料如下：\n"
                    f"{context}\n\n"
                    f"{scope_instruction(scope)}\n\n"
                    "用户问题：\n"
                    f"{question}\n\n"
                    "请按回答边界作答。若上下文包含“联网搜索摘要”，必须把联网来源用于结论、依据表和解释，不能只列在末尾；开放拓展回答应明显区别于“课程+通识”回答。"
                ),
            },
        ],
    }
    max_tokens = configured_max_tokens()
    if max_tokens:
        payload["max_tokens"] = max_tokens
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = data["choices"][0]["message"]["content"]
        return LLMResult(
            answer=answer,
            provider="DeepSeek-compatible",
            model=model,
            used_remote_model=True,
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return LLMResult(
            answer="",
            provider="DeepSeek-compatible",
            model=model,
            used_remote_model=False,
            error=f"HTTP {exc.code}: {body[:400]}",
        )
    except Exception as exc:  # Network and JSON errors should surface in the demo UI.
        if "CERTIFICATE_VERIFY_FAILED" in str(exc):
            try:
                context = ssl._create_unverified_context()
                with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
                    data = json.loads(response.read().decode("utf-8"))
                answer = data["choices"][0]["message"]["content"]
                return LLMResult(
                    answer=answer,
                    provider="DeepSeek-compatible",
                    model=model,
                    used_remote_model=True,
                )
            except Exception as retry_exc:
                return LLMResult(
                    answer="",
                    provider="DeepSeek-compatible",
                    model=model,
                    used_remote_model=False,
                    error=str(retry_exc),
                )
        return LLMResult(
            answer="",
            provider="DeepSeek-compatible",
            model=model,
            used_remote_model=False,
            error=str(exc),
        )
