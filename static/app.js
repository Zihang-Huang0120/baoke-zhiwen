const state = {
  busy: false,
  mode: "auto",
  scope: "balanced",
};

const messages = document.querySelector("#messages");
const form = document.querySelector("#chatForm");
const input = document.querySelector("#questionInput");
const sendButton = document.querySelector("#sendButton");
const template = document.querySelector("#messageTemplate");
const modelDot = document.querySelector("#modelDot");
const modelStatus = document.querySelector("#modelStatus");
const runtimePill = document.querySelector("#runtimePill");
const chunkCount = document.querySelector("#chunkCount");
const sourceCount = document.querySelector("#sourceCount");
const tagCount = document.querySelector("#tagCount");
const sourceList = document.querySelector("#sourceList");
const lessonPlanBtn = document.querySelector("#lessonPlanBtn");
const modeHelp = document.querySelector("#modeHelp");
const promptDock = document.querySelector("#promptDock");
const exampleButtons = document.querySelectorAll(".example-btn");
const studioButtons = document.querySelectorAll(".studio-btn");
const platformButtons = document.querySelectorAll(".platform-btn");
const practiceButtons = document.querySelectorAll(".practice-btn");
const actionButtons = [sendButton, lessonPlanBtn, ...exampleButtons, ...studioButtons, ...platformButtons, ...practiceButtons].filter(Boolean);

const modeConfig = {
  auto: {
    help: "自动识别问题类型；适合老师现场随便提问，看系统自动进入问答、案例、实训或批改模式。",
    placeholder: "在这里输入任意问题：系统会自动判断是概念问答、案例研学、数据实训、作业批改还是教师备课。",
    prompts: [
      ["解释道德风险是什么", "concept", "什么是道德风险？它和保险欺诈有什么区别？"],
      ["生成课前预习题", "teacher", "围绕保险欺诈与人工智能，生成课前预习知识点和3道检查题。"],
      ["讲解客户分群案例", "case", "K-Means算法的基本步骤是什么？在信用卡客户分群中怎么用？"],
      ["生成数据实训流程", "lab", "请教学生一步步完成K-Means客户分群数据分析，并给出Python代码骨架。"],
      ["生成课后作业题", "teacher", "围绕保险欺诈与人工智能，生成一组课后作业题，并附评分要点。"],
      ["批改一段实验报告", "review", "请按评分量表批改一段保险科技数据分析实验报告，并给出修改建议。"],
    ],
  },
  concept: {
    help: "课程问答会优先给出概念定义、课程依据、页码来源和通识拓展。",
    placeholder: "课程问答：输入一个概念或机制，例如道德风险、过拟合、信用风险管理。",
    prompts: [
      ["解释道德风险是什么", "concept", "什么是道德风险？它和保险欺诈有什么区别？"],
      ["说明什么是过拟合", "concept", "机器学习中的过拟合是什么？保险风控建模时为什么要关注泛化能力？"],
      ["比较信用风险与保险风险", "concept", "信用风险管理和保险风险管理有哪些共同点和差异？"],
    ],
  },
  case: {
    help: "案例研学会按业务问题、数据字段、算法流程、结果解释、风控启示来拆解案例。",
    placeholder: "案例研学：输入案例名称或图表问题，例如 K-Means 客户分群、信用卡高风险客户识别。",
    prompts: [
      ["解读客户分群图表", "case", "请结合客户分群雷达图和客户类型占比图，讲解K-Means信用卡高风险客户识别案例的结果解释。"],
      ["迁移航空客户分层", "case", "请基于航空公司客户价值分析案例，说明K-Means客户分层如何迁移到保险客户画像。"],
      ["类比保险欺诈预测", "case", "请基于O2O优惠券使用预测案例，讲解决策树、梯度提升和XGBoost在保险欺诈识别中的类比用法。"],
    ],
  },
  homework: {
    help: "作业辅导会生成报告结构、检查清单和易错提醒，不直接代写可提交成品。",
    placeholder: "作业辅导：输入作业主题，例如健康保险风险评估实验报告提纲。",
    prompts: [
      ["生成报告提纲", "homework", "帮我列一个健康保险风险评估实验报告的提纲和检查清单。"],
      ["检查引用规范", "homework", "保险科技实验报告中如何规范引用课程资料和解释模型结果？"],
      ["列出实验报告易错点", "homework", "数据分析实验报告最容易出现哪些问题？请给学生检查清单。"],
    ],
  },
  teacher: {
    help: "教师助手会把资料转成预习题、讨论任务、课堂追问和教学闭环。",
    placeholder: "教师助手：输入授课主题，例如保险欺诈与人工智能、健康保险风险评估。",
    prompts: [
      ["生成课前预习题", "teacher", "围绕保险欺诈与人工智能，生成课前预习知识点和3道检查题。"],
      ["设计课堂讨论任务", "teacher", "生成第三部分保险欺诈与人工智能的5道预习题和2个课堂讨论任务。"],
      ["生成阶段测验题", "teacher", "围绕保险科技中的机器学习与风险管理，生成一套阶段测验题组。"],
      ["设计教学闭环", "teacher", "围绕K-Means客户分群案例，设计课前、课中、案例、课后、评价五环节活动。"],
    ],
  },
  lab: {
    help: "数据实训会输出学生手动操作流程、Python 代码骨架、TODO 和结果解释模板。",
    placeholder: "数据实训：输入一个案例或算法，例如 SVR 财政收入预测、ARIMA 资金流预测、Apriori 关联规则。",
    prompts: [
      ["生成K-Means实训流程", "lab", "请教学生一步步完成K-Means客户分群数据分析，并给出Python代码骨架。"],
      ["设计SVR预测实训", "lab", "请基于支持向量回归的市财政收入分析案例，设计一份适合保险科技课程的数据分析实训流程。"],
      ["设计ARIMA资金流实训", "lab", "请基于ARIMA金融服务机构资金流量预测案例，设计保险公司现金流或偿付能力监测实训。"],
      ["设计Apriori推荐实训", "lab", "请基于Apriori关联规则案例，说明如何做保险产品组合推荐或客户行为模式识别。"],
    ],
  },
  review: {
    help: "作业批改会按评分量表给形成性反馈，指出优点、问题和修改建议，最终评价仍由教师确认。",
    placeholder: "作业批改：粘贴匿名化报告片段，或让系统生成实验报告批改量表。",
    prompts: [
      ["生成批改量表", "review", "请生成保险科技数据分析实验报告的评分量表。"],
      ["模拟批改报告", "review", "请按评分量表批改一段保险科技数据分析实验报告，并给出修改建议。"],
      ["给出报告修改建议", "review", "学生的K-Means客户分群报告只有图表描述，缺少业务解释，请给出修改建议。"],
    ],
  },
};

function formatSourceName(value) {
  const raw = String(value || "");
  const known = {
    "保险科技 第一部分 保险科技导论.pdf": "《保险科技导论》",
    "保险科技 第三部分 保险欺诈与人工智能.pdf": "《保险欺诈与人工智能》",
    "保险科技 第二部分 2.pdf": "《机器学习与人工智能》",
    "保险科技 第二部分.pdf": "《机器学习基础》",
    "保险科技 第四部分 健康保险.part2.pdf": "《健康保险》",
    "保险科技中的大数据与人工智能.pdf": "《保险科技中的大数据与人工智能》",
    "人工智能导论 -- 吴飞编著.pdf": "《人工智能导论》",
    "机器学习 (周志华) .pdf": "《机器学习》",
    "机器学习 (周志华).pdf": "《机器学习》",
    "基于python的金融分析与风险管理-第二版 (斯文) .pdf": "《基于Python的金融分析与风险管理》",
    "风险管理与金融机构(原书第5版) (约翰·赫尔) .pdf": "《风险管理与金融机构》",
  };
  if (known[raw]) return known[raw];
  return raw
    .replace(/\s*\([^)]*(z-library|1lib|z-lib|Pdg2Pic|etc\.)[^)]*\)/gi, "")
    .replace(/\.(pdf|epub|csv|py|md)$/i, "")
    .replace(/\s+part2$/i, "")
    .replace(/\s*\([^)]{1,60}\)\s*$/g, "")
    .replace(/\s*\([^()]*$/g, "")
    .replace(/\s{2,}/g, " ")
    .replace(/\s*\(\s*\)\s*$/g, "")
    .trim();
}

function appendInline(parent, value) {
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let cursor = 0;
  let match = pattern.exec(value);
  while (match) {
    if (match.index > cursor) {
      parent.appendChild(document.createTextNode(value.slice(cursor, match.index)));
    }
    const token = match[0];
    if (token.startsWith("**")) {
      const strong = document.createElement("strong");
      strong.textContent = token.slice(2, -2);
      parent.appendChild(strong);
    } else {
      const code = document.createElement("code");
      code.textContent = token.slice(1, -1);
      parent.appendChild(code);
    }
    cursor = match.index + token.length;
    match = pattern.exec(value);
  }
  if (cursor < value.length) {
    parent.appendChild(document.createTextNode(value.slice(cursor)));
  }
}

function normalizeDetailsBlocks(content) {
  return String(content || "")
    .replace(/\r\n/g, "\n")
    .replace(
      /<details(?:\s+[^>]*)?>\s*<summary>([\s\S]*?)<\/summary>\s*([\s\S]*?)<\/details>/gi,
      (_, summary, body) => {
        const cleanSummary = String(summary || "")
          .replace(/<[^>]+>/g, "")
          .replace(/\s+/g, " ")
          .trim() || "查看详情";
        return `\n:::details ${cleanSummary}\n${String(body || "").trim()}\n:::\n`;
      }
    );
}

function splitTableRow(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function isTableSeparator(line) {
  return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
}

function startsBlock(line) {
  return (
    /^#{1,4}\s+/.test(line) ||
    /^>\s?/.test(line) ||
    /^```/.test(line) ||
    /^:::details\b/.test(line) ||
    /^[-*+]\s+/.test(line) ||
    /^(\d+[.)]|（\d+）)\s+/.test(line) ||
    /^□\s*/.test(line) ||
    (line.includes("|") && isTableSeparator(line))
  );
}

function renderMarkdown(content) {
  const root = document.createElement("div");
  root.className = "markdown-body";
  const lines = normalizeDetailsBlocks(content).split("\n");
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i += 1;
      continue;
    }

    if (line.startsWith("```")) {
      const code = document.createElement("code");
      const pre = document.createElement("pre");
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      code.textContent = codeLines.join("\n");
      pre.appendChild(code);
      root.appendChild(pre);
      continue;
    }

    if (line.startsWith(":::details")) {
      const details = document.createElement("details");
      details.className = "answer-details";
      const summary = document.createElement("summary");
      appendInline(summary, line.replace(/^:::details\s*/, "") || "查看详情");
      details.appendChild(summary);
      const detailLines = [];
      i += 1;
      while (i < lines.length && lines[i].trim() !== ":::") {
        detailLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      details.appendChild(renderMarkdown(detailLines.join("\n")));
      root.appendChild(details);
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      const level = Math.min(heading[1].length + 1, 4);
      const node = document.createElement(`h${level}`);
      appendInline(node, heading[2]);
      root.appendChild(node);
      i += 1;
      continue;
    }

    if (line.startsWith(">")) {
      const quote = document.createElement("blockquote");
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        const p = document.createElement("p");
        appendInline(p, lines[i].trim().replace(/^>\s?/, ""));
        quote.appendChild(p);
        i += 1;
      }
      root.appendChild(quote);
      continue;
    }

    if (line.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const table = document.createElement("table");
      const thead = document.createElement("thead");
      const tbody = document.createElement("tbody");
      const headerRow = document.createElement("tr");
      splitTableRow(line).forEach((cell) => {
        const th = document.createElement("th");
        appendInline(th, cell);
        headerRow.appendChild(th);
      });
      thead.appendChild(headerRow);
      i += 2;
      while (i < lines.length && lines[i].trim().includes("|")) {
        const bodyRow = document.createElement("tr");
        splitTableRow(lines[i]).forEach((cell) => {
          const td = document.createElement("td");
          appendInline(td, cell);
          bodyRow.appendChild(td);
        });
        tbody.appendChild(bodyRow);
        i += 1;
      }
      table.appendChild(thead);
      table.appendChild(tbody);
      root.appendChild(table);
      continue;
    }

    if (/^[-*+]\s+/.test(line) || /^□\s*/.test(line)) {
      const ul = document.createElement("ul");
      if (/^□\s*/.test(line)) ul.className = "check-list";
      while (i < lines.length && (/^[-*+]\s+/.test(lines[i].trim()) || /^□\s*/.test(lines[i].trim()))) {
        const li = document.createElement("li");
        const text = lines[i].trim().replace(/^[-*+]\s+/, "").replace(/^□\s*/, "");
        appendInline(li, text);
        ul.appendChild(li);
        i += 1;
      }
      root.appendChild(ul);
      continue;
    }

    if (/^(\d+[.)]|（\d+）)\s+/.test(line)) {
      const ol = document.createElement("ol");
      while (i < lines.length && /^(\d+[.)]|（\d+）)\s+/.test(lines[i].trim())) {
        const li = document.createElement("li");
        appendInline(li, lines[i].trim().replace(/^(\d+[.)]|（\d+）)\s+/, ""));
        ol.appendChild(li);
        i += 1;
      }
      root.appendChild(ol);
      continue;
    }

    const paragraphLines = [line];
    i += 1;
    while (i < lines.length && lines[i].trim() && !startsBlock(lines[i].trim())) {
      paragraphLines.push(lines[i].trim());
      i += 1;
    }
    const p = document.createElement("p");
    appendInline(p, paragraphLines.join(" "));
    root.appendChild(p);
  }

  return root;
}

function addMessage(role, content, hits = [], meta = {}) {
  const node = template.content.firstElementChild.cloneNode(true);
  node.classList.add(role);
  const avatar = node.querySelector(".avatar");
  const bubble = node.querySelector(".bubble");
  avatar.textContent = role === "user" ? "你" : "AI";

  if (meta.intent_label) {
    const chip = document.createElement("span");
    chip.className = "intent-chip";
    chip.textContent = meta.intent_label;
    bubble.appendChild(chip);
  }
  if (meta.scope_label) {
    const chip = document.createElement("span");
    chip.className = "intent-chip scope-chip";
    chip.textContent = meta.scope_label;
    bubble.appendChild(chip);
  }

  bubble.appendChild(renderMarkdown(content));

  const webHits = Array.isArray(meta.web_hits) ? meta.web_hits : [];
  if (role === "assistant" && (hits.length || webHits.length || meta.remote_error)) {
    const sourceBox = document.createElement("div");
    sourceBox.className = "source-box";
    const label = document.createElement("div");
    label.className = "panel-label";
    label.textContent = "引用依据";
    sourceBox.appendChild(label);
    hits.slice(0, 5).forEach((hit) => {
      const item = document.createElement("div");
      item.className = "source-item";
      const title = document.createElement("b");
      const relevance = hit.score >= 0.15 ? "高度相关" : hit.score >= 0.08 ? "相关" : "参考";
      title.textContent = `${formatSourceName(hit.source)}${hit.page ? `｜第${hit.page}页` : ""}｜${relevance}`;
      const snippet = document.createElement("span");
      snippet.textContent = hit.snippet || hit.title;
      item.appendChild(title);
      item.appendChild(snippet);
      sourceBox.appendChild(item);
    });
    if (webHits.length) {
      const webLabel = document.createElement("div");
      webLabel.className = "panel-label";
      webLabel.textContent = "联网拓展来源";
      sourceBox.appendChild(webLabel);
      webHits.slice(0, 7).forEach((hit) => {
        const item = document.createElement("div");
        item.className = "source-item";
        const title = document.createElement("b");
        title.textContent = `${hit.engine || "网页搜索"}｜${hit.title || "网页资料"}`;
        const snippet = document.createElement("span");
        snippet.textContent = `${hit.snippet || "请打开网页核验原文"}${hit.url ? ` ${hit.url}` : ""}`;
        item.appendChild(title);
        item.appendChild(snippet);
        sourceBox.appendChild(item);
      });
    }
    if (meta.remote_error) {
      const error = document.createElement("div");
      error.className = "error-text";
      error.textContent = `远程模型调用失败，已回退到本地检索：${meta.remote_error}`;
      sourceBox.appendChild(error);
    }
    bubble.appendChild(sourceBox);
  }

  messages.appendChild(node);
  messages.scrollTop = messages.scrollHeight;
  return node;
}

function setBusy(isBusy, label = "发送") {
  state.busy = isBusy;
  actionButtons.forEach((button) => {
    button.disabled = isBusy;
  });
  sendButton.textContent = isBusy ? label : "发送";
}

function loadingText() {
  if (state.scope === "explore") {
    return "正在检索课程资料与联网拓展来源，并组织回答，请稍等。";
  }
  if (state.scope === "strict") {
    return "正在检索课程资料并组织回答，请稍等。";
  }
  return "正在检索课程资料并补充通识解释，请稍等。";
}

function addLoadingMessage(label = "正在生成", text = loadingText()) {
  const node = addMessage("assistant", `## ${label}

${text}`, [], {
    intent_label: "处理中",
  });
  node.classList.add("loading-message");
  return node;
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!data.ok) throw new Error(data.error || "请求失败");
  return data;
}

async function loadStatus() {
  const response = await fetch("/api/status");
  const data = await response.json();
  const displayModel = data.model || data.recommended_remote_model || "deepseek-chat";
  modelDot.classList.add("ready");
  modelStatus.textContent = `DeepSeek API 已接入：${displayModel}`;
  runtimePill.textContent = `DeepSeek · ${displayModel}`;
  chunkCount.textContent = data.kb.chunk_count;
  sourceCount.textContent = data.kb.source_count;
  tagCount.textContent = data.kb.tags.length;
  sourceList.innerHTML = "";
  data.kb.sources.slice(0, 12).forEach((source) => {
    const li = document.createElement("li");
    li.textContent = formatSourceName(source);
    sourceList.appendChild(li);
  });
}

function setMode(mode) {
  state.mode = mode;
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.mode === mode);
  });
  const config = modeConfig[mode] || modeConfig.auto;
  if (modeHelp) modeHelp.textContent = config.help;
  input.placeholder = `${config.placeholder} Ctrl/⌘ + Enter 发送`;
  renderPromptDock(config.prompts);
}

function renderPromptDock(prompts) {
  if (!promptDock) return;
  promptDock.innerHTML = "<span>推荐示例</span>";
  prompts.forEach(([label, mode, question]) => {
    const button = document.createElement("button");
    button.className = "example-btn";
    button.dataset.mode = mode;
    button.dataset.question = question;
    button.textContent = label;
    promptDock.appendChild(button);
  });
}

function setScope(scope) {
  state.scope = scope;
  document.querySelectorAll(".scope-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.scope === scope);
  });
}

async function ask(question, mode = state.mode) {
  if (state.busy || !question.trim()) return;
  setBusy(true, "生成中");
  addMessage("user", question);
  const loading = addLoadingMessage("正在生成回答");

  try {
    const data = await postJson("/api/chat", { question, mode, scope: state.scope });
    loading.remove();
    addMessage("assistant", data.answer, data.hits, data);
  } catch (error) {
    loading.remove();
    addMessage("assistant", `## ⚠️ 请求失败\n\n${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function createPlatformPlan(platform, label) {
  if (state.busy) return;
  setBusy(true, "生成中");
  addMessage("user", `生成平台化部署建议：${label}`);
  const loading = addLoadingMessage("正在生成部署建议", "正在整理平台化部署与联网接入方案，请稍等。");

  try {
    const data = await postJson("/api/platform", { platform });
    loading.remove();
    addMessage("assistant", data.answer, data.hits, data);
  } catch (error) {
    loading.remove();
    addMessage("assistant", `## ⚠️ 生成失败\n${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function createStudioArtifact(artifact, label) {
  if (state.busy) return;
  const topic = input.value.trim() || "保险科技课程";
  setBusy(true, "生成中");
  addMessage("user", `生成 ${label}：${topic}`);
  const loading = addLoadingMessage("正在生成资料工件", "正在检索课程资料并转化为教学材料，请稍等。");

  try {
    const data = await postJson("/api/studio", { artifact, topic });
    loading.remove();
    addMessage("assistant", data.answer, data.hits, data);
  } catch (error) {
    loading.remove();
    addMessage("assistant", `## ⚠️ 生成失败\n${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function createPracticeArtifact(artifact, label) {
  if (state.busy) return;
  const topic = input.value.trim() || label;
  setBusy(true, "生成中");
  addMessage("user", `生成 ${label}：${topic}`);
  const loading = addLoadingMessage("正在生成教学材料", "正在检索课程资料并生成实训或评价材料，请稍等。");

  try {
    const data = await postJson("/api/practice", { artifact, topic });
    loading.remove();
    addMessage("assistant", data.answer, data.hits, data);
  } catch (error) {
    loading.remove();
    addMessage("assistant", `## ⚠️ 生成失败\n${error.message}`);
  } finally {
    setBusy(false);
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  input.value = "";
  ask(question);
});

document.querySelectorAll(".mode-btn").forEach((button) => {
  button.addEventListener("click", () => setMode(button.dataset.mode));
});

document.querySelectorAll(".scope-btn").forEach((button) => {
  button.addEventListener("click", () => setScope(button.dataset.scope));
});

document.addEventListener("click", (event) => {
  const button = event.target.closest(".example-btn");
  if (!button) return;
  const mode = button.dataset.mode || "auto";
  setMode(mode);
  input.value = button.dataset.question;
  input.focus();
  ask(button.dataset.question, mode);
});

studioButtons.forEach((button) => {
  button.addEventListener("click", () => createStudioArtifact(button.dataset.artifact, button.textContent.trim()));
});

platformButtons.forEach((button) => {
  button.addEventListener("click", () => createPlatformPlan(button.dataset.platform, button.textContent.trim()));
});

practiceButtons.forEach((button) => {
  button.addEventListener("click", () => createPracticeArtifact(button.dataset.artifact, button.textContent.trim()));
});

lessonPlanBtn.addEventListener("click", async () => {
  if (state.busy) return;
  const topic = input.value.trim() || "保险欺诈与人工智能";
  setBusy(true, "生成中");
  const loading = addLoadingMessage("正在生成教学闭环", "正在生成课前、课中、案例、课后与评价环节，请稍等。");
  try {
    const response = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic }),
    });
    const data = await response.json();
    const lines = data.plan.map((item) => `**${item.stage}**：${item.activity}`);
    loading.remove();
    addMessage("assistant", `## 教学闭环设计：${data.topic}\n\n` + lines.join("\n\n"), [], { intent_label: "教学闭环" });
  } catch (error) {
    loading.remove();
    addMessage("assistant", `生成教学闭环失败：${error.message}`);
  } finally {
    setBusy(false);
  }
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
    event.preventDefault();
    form.requestSubmit();
  }
});

loadStatus().catch(() => {
  modelStatus.textContent = "服务状态读取失败";
});
setMode(state.mode);
