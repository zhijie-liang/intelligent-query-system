/* 智能问数系统 - 前端逻辑（原生 JS，无构建步骤） */

const API = {
  ask: "/api/ask",
  health: "/api/health",
};

const EXAMPLES = [
  "2024 年下载量前 10 的文献",
  "统计最近 7 天每天的用户检索次数",
  "按学科统计文献数量和平均下载量",
  "各检索渠道的检索次数占比",
  "本月每个用户的检索次数排名",
  "用户行为类型分布",
  "被引次数最高的 10 篇文献",
  "平均下载量最高的 5 个学科",
];

const ERROR_TITLES = {
  no_llm: "大模型暂不可用",
  unanswerable: "这个问题无法用现有数据回答",
  ambiguous: "问题不够明确",
  sql_invalid: "生成的 SQL 未通过校验",
  db_error: "查询执行失败",
  empty_question: "请输入问题",
  network: "网络请求失败",
};

const state = {
  chart: null,
  currentView: "chart",
  result: null,
  timerId: null,
};

const $ = (id) => document.getElementById(id);

function show(el) { el.classList.remove("hidden"); }
function hide(el) { el.classList.add("hidden"); }

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[ch]);
}

/* ---------------- 健康检查 ---------------- */

async function checkHealth() {
  const dot = $("status-dot");
  const text = $("status-text");
  try {
    const res = await fetch(API.health);
    const data = await res.json();
    if (data.status === "ok") {
      dot.className = "dot ok";
      text.textContent = `就绪 · ${data.model}`;
    } else {
      dot.className = "dot warn";
      const missing = [];
      if (!data.db) missing.push("数据库");
      if (!data.llm) missing.push("大模型");
      text.textContent = `部分不可用：${missing.join("、") || "未知"}`;
    }
  } catch {
    dot.className = "dot err";
    text.textContent = "服务未响应";
  }
}

/* ---------------- 加载态 ---------------- */

function startLoading() {
  show($("loading"));
  hide($("error"));
  hide($("result"));
  $("submit").disabled = true;

  const startedAt = Date.now();
  $("loading-title").textContent = "正在理解问题并生成 SQL…";
  $("loading-elapsed").textContent = "";

  // 模型响应慢时给出停顿感说明，避免用户以为系统卡死
  state.timerId = setInterval(() => {
    const sec = Math.floor((Date.now() - startedAt) / 1000);
    $("loading-elapsed").textContent = `已等待 ${sec} 秒`;
    if (sec >= 5 && sec < 15) {
      $("loading-title").textContent = "模型响应较慢，请稍候…";
    } else if (sec >= 15) {
      $("loading-title").textContent = "仍在等待大模型返回，网络可能不稳定…";
    }
  }, 500);
}

function stopLoading() {
  hide($("loading"));
  $("submit").disabled = false;
  if (state.timerId) {
    clearInterval(state.timerId);
    state.timerId = null;
  }
}

/* ---------------- 渲染：表格 ---------------- */

function isNumericColumn(rows, index) {
  const samples = rows.slice(0, 20)
    .map((r) => r[index])
    .filter((v) => v !== null && v !== undefined);
  if (!samples.length) return false;
  return samples.every(
    (v) => typeof v === "number" || (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v))
  );
}

function formatCell(value, numeric) {
  if (value === null || value === undefined) return "—";
  if (numeric) {
    const n = Number(value);
    if (!Number.isNaN(n)) {
      return Number.isInteger(n)
        ? n.toLocaleString("zh-CN")
        : n.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
    }
  }
  return String(value);
}

function renderTable(result) {
  const { columns, rows } = result;
  const numericFlags = columns.map((_, i) => isNumericColumn(rows, i));

  const thead = `<thead><tr>${columns
    .map((c, i) => `<th class="${numericFlags[i] ? "num" : ""}">${escapeHtml(c)}</th>`)
    .join("")}</tr></thead>`;

  const body = rows
    .map((row) => `<tr>${row
      .map((cell, i) =>
        `<td class="${numericFlags[i] ? "num" : ""}">${escapeHtml(formatCell(cell, numericFlags[i]))}</td>`)
      .join("")}</tr>`)
    .join("");

  $("table").innerHTML = `${thead}<tbody>${body}</tbody>`;
}

/* ---------------- 渲染：图表 ---------------- */

function findProportionCol(columns) {
  return columns.findIndex((c, i) =>
    i > 0 && /占比|比例|百分比|percent|ratio|pct/i.test(String(c))
  );
}

function isIdColumn(name) {
  const text = String(name).trim();
  return /(^id$|_id$|id$)/i.test(text) || /编号|主键/.test(text);
}

function isYearColumn(name) {
  return /年份|年度|publish_year|\byear\b/i.test(String(name));
}

function pickLabelIndex(columns, rows) {
  const textIndexes = columns
    .map((_, i) => i)
    .filter((i) => !isNumericColumn(rows, i) && !isIdColumn(columns[i]));
  const preferred = textIndexes.find((i) =>
    /标题|名称|学科|用户|姓名|关键词|渠道|类型|机构|日期|时间/.test(String(columns[i]))
  );
  if (preferred !== undefined) return preferred;
  if (textIndexes.length) return textIndexes[0];
  return 0;
}

function renderChart(result) {
  const emptyHint = $("chart-empty");

  if (state.chart) {
    state.chart.destroy();
    state.chart = null;
  }

  let { chart_type, columns, rows } = result;
  if (chart_type === "table" || rows.length === 0) {
    show(emptyHint);
    return;
  }

  const labelIndex = pickLabelIndex(columns, rows);
  let numericIndexes = columns
    .map((_, i) => i)
    .filter((i) =>
      i !== labelIndex &&
      isNumericColumn(rows, i) &&
      !isIdColumn(columns[i]) &&
      !isYearColumn(columns[i])
    );
  if (!numericIndexes.length) {
    numericIndexes = columns
      .map((_, i) => i)
      .filter((i) => i !== labelIndex && isNumericColumn(rows, i) && !isIdColumn(columns[i]));
  }

  if (!numericIndexes.length) {
    show(emptyHint);
    return;
  }
  hide(emptyHint);

  const labels = rows.map((r) => String(r[labelIndex] ?? ""));
  const palette = ["#2f6df6", "#16a34a", "#d97706", "#9333ea", "#dc2626", "#0891b2"];
  const propIdx = findProportionCol(columns);

  // 占比类：用饼图画占比，避免与「次数」共轴导致看不见
  if (chart_type === "pie" || propIdx >= 0) {
    const valueIdx = propIdx >= 0 ? propIdx : numericIndexes[0];
    const data = rows.map((r) => Number(r[valueIdx]));
    state.chart = new Chart($("chart").getContext("2d"), {
      type: "pie",
      data: {
        labels,
        datasets: [{
          label: columns[valueIdx],
          data,
          backgroundColor: labels.map((_, i) => palette[i % palette.length]),
          borderWidth: 1,
          borderColor: "#fff",
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: true, position: "right" },
          tooltip: {
            callbacks: {
              label(ctx) {
                const v = ctx.raw;
                const pct = typeof v === "number" && v <= 1
                  ? `${(v * 100).toFixed(1)}%`
                  : String(v);
                return `${ctx.label}: ${pct}`;
              },
            },
          },
        },
      },
    });
    return;
  }

  const isLine = chart_type === "line";

  // 柱状/折线：若同时有「大数次数」和「0~1 占比」，只画非占比数值列
  let plotIndexes = numericIndexes;
  if (propIdx >= 0 && numericIndexes.length > 1) {
    plotIndexes = numericIndexes.filter((i) => i !== propIdx);
  }

  const colMax = (idx) => Math.max(...rows.map((r) => Math.abs(Number(r[idx]) || 0)), 0);
  // 两列量级差大（如数量 vs 平均下载量）→ 双 Y 轴，避免小数列看不见
  const useDualAxis =
    !isLine &&
    plotIndexes.length === 2 &&
    (() => {
      const a = colMax(plotIndexes[0]);
      const b = colMax(plotIndexes[1]);
      const hi = Math.max(a, b);
      const lo = Math.min(a, b);
      return lo > 0 && hi / lo >= 8;
    })();

  const datasets = plotIndexes.map((colIndex, k) => ({
    label: columns[colIndex],
    data: rows.map((r) => Number(r[colIndex])),
    backgroundColor: isLine ? "rgba(47,109,246,.12)" : palette[k % palette.length],
    borderColor: palette[k % palette.length],
    borderWidth: isLine ? 2.5 : 0,
    borderRadius: isLine ? 0 : 4,
    fill: isLine && plotIndexes.length === 1,
    tension: 0.3,
    pointRadius: isLine ? 3 : 0,
    pointHoverRadius: 5,
    yAxisID: useDualAxis ? (k === 0 ? "y" : "y1") : "y",
  }));

  const scales = {
    x: {
      grid: { display: false },
      ticks: {
        maxRotation: 40,
        autoSkip: false,
        callback(value) {
          const label = this.getLabelForValue(value);
          return label.length > 10 ? `${label.slice(0, 10)}…` : label;
        },
      },
    },
    y: {
      beginAtZero: true,
      grid: { color: "#eef0f6" },
      position: "left",
      title: useDualAxis ? { display: true, text: columns[plotIndexes[0]] } : undefined,
    },
  };
  if (useDualAxis) {
    scales.y1 = {
      beginAtZero: true,
      position: "right",
      grid: { drawOnChartArea: false },
      title: { display: true, text: columns[plotIndexes[1]] },
    };
  }

  state.chart = new Chart($("chart").getContext("2d"), {
    type: isLine ? "line" : "bar",
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: datasets.length > 1, position: "top" },
      },
      scales,
    },
  });
}

/* ---------------- 视图切换 ---------------- */

function switchView(view) {
  state.currentView = view;
  document.querySelectorAll(".toggle").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  ["chart", "table", "sql"].forEach((name) => {
    const el = $(`view-${name}`);
    if (name === view) show(el); else hide(el);
  });
  // Chart.js 在隐藏容器里尺寸会算成 0，切回来必须重建
  if (view === "chart" && state.result) renderChart(state.result);
}

/* ---------------- 渲染：结果与错误 ---------------- */

function renderResult(result) {
  state.result = result;
  show($("result"));

  const parts = [`共 ${result.row_count} 行 · ${result.columns.length} 列`];
  if (result.chart_type === "line") parts.push("折线图");
  if (result.chart_type === "bar") parts.push("柱状图");
  if (result.chart_type === "pie") parts.push("饼图");
  parts.push(`${result.elapsed_ms} ms`);
  $("meta").textContent = parts.join("  ·  ");

  if (result.message) {
    $("message").textContent = result.message;
    show($("message"));
  } else {
    hide($("message"));
  }

  $("sql").textContent = result.sql || "（无）";
  renderTable(result);

  const defaultView = (result.row_count === 0 || result.chart_type === "table") ? "table" : "chart";
  switchView(defaultView);
}

function renderError(result) {
  hide($("result"));
  const title = ERROR_TITLES[result.error_type] || "查询失败";
  let html = `<strong>${escapeHtml(title)}</strong>${escapeHtml(result.message || "未知错误")}`;
  if (result.sql) {
    html += `<pre>${escapeHtml(result.sql)}</pre>`;
  }
  $("error").innerHTML = html;
  show($("error"));
}

/* ---------------- 主流程 ---------------- */

async function askQuestion(question) {
  question = (question || "").trim();
  if (!question) return;

  startLoading();
  const startedAt = performance.now();

  try {
    const res = await fetch(API.ask, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);

    const data = await res.json();
    stopLoading();

    if (data.success) renderResult(data);
    else renderError(data);
  } catch (err) {
    stopLoading();
    renderError({
      error_type: "network",
      message: `请求失败：${err.message}（耗时 ${Math.round(performance.now() - startedAt)} ms）`,
    });
  }
}

/* ---------------- 初始化 ---------------- */

function initExampleChips() {
  EXAMPLES.forEach((q) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = q;
    chip.addEventListener("click", () => {
      $("question").value = q;
      askQuestion(q);
    });
    $("examples").appendChild(chip);
  });
}

function init() {
  initExampleChips();
  checkHealth();
  setInterval(checkHealth, 30000);

  $("ask-form").addEventListener("submit", (e) => {
    e.preventDefault();
    askQuestion($("question").value);
  });

  document.querySelectorAll(".toggle").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  $("copy-sql").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("sql").textContent);
      $("copy-sql").textContent = "已复制";
      setTimeout(() => { $("copy-sql").textContent = "复制 SQL"; }, 1500);
    } catch {
      $("copy-sql").textContent = "复制失败";
    }
  });
}

document.addEventListener("DOMContentLoaded", init);
