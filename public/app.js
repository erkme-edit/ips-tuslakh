// IPS туслах — үндсэн хуудасны логик (энгийн JS, framework-гүй)
"use strict";

const $ = (id) => document.getElementById(id);

// Брэнд бүкийн хөрөнгийн ангиллын өнгө
const ASSET_COLORS = {
  "Төгрөгийн хадгаламж": "#1B2A4A",
  "Долларын хадгаламж": "#475569",
  "Засгийн газрын бонд": "#0F766E",
  "Компанийн бонд": "#5EEAD4",
  "МХБ ТОП-20": "#2563EB",
  "Алт": "#CA8A04",
};

// Загвар багц (жишээ)
const PORTFOLIOS = {
  "Хамгаалалттай": { "Төгрөгийн хадгаламж": 50, "Засгийн газрын бонд": 30, "Долларын хадгаламж": 10, "МХБ ТОП-20": 5, "Алт": 5 },
  "Тэнцвэртэй":    { "Төгрөгийн хадгаламж": 25, "Засгийн газрын бонд": 25, "Компанийн бонд": 10, "Долларын хадгаламж": 10, "МХБ ТОП-20": 25, "Алт": 5 },
  "Өсөлтийн":      { "Төгрөгийн хадгаламж": 10, "Засгийн газрын бонд": 15, "Компанийн бонд": 10, "Долларын хадгаламж": 10, "МХБ ТОП-20": 45, "Алт": 10 },
};

let examples = [];
let exampleIdx = 0;
let chart = null;

// ---------- Туслах ----------
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "style") node.setAttribute("style", v);
    else node.setAttribute(k, v);
  }
  for (const c of children) if (c != null) node.append(c); // текстийг textContent-оор — XSS-ээс хамгаална
  return node;
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? "Оруулсан утгаа шалгана уу." : `Алдаа (${res.status})`);
  }
  return data;
}

const num = (id) => {
  const v = $(id).value.trim();
  return v === "" ? null : Number(v);
};
const fmtPct = (p) => `${Math.round(p * 100)}%`;

function setBusy(btn, busy, label) {
  btn.disabled = busy;
  if (busy) { btn.dataset.label = btn.textContent; btn.textContent = label; }
  else if (btn.dataset.label) btn.textContent = btn.dataset.label;
}

// ---------- Эхлэх ----------
async function init() {
  $("start-btn").addEventListener("click", () => {
    $("input-section").scrollIntoView({ behavior: "smooth" });
    setTimeout(() => $("goal-text").focus({ preventScroll: true }), 400);
  });
  $("example-btn").addEventListener("click", fillExample);
  $("reset-btn").addEventListener("click", resetForm);
  $("ips-form").addEventListener("submit", onSubmit);
  $("chat-form").addEventListener("submit", onAsk);
  $("goal-text").addEventListener("input", updateCount);

  try {
    const [health, ex] = await Promise.all([
      fetch("/api/health").then((r) => r.json()),
      fetch("/api/examples").then((r) => r.json()),
    ]);
    examples = Array.isArray(ex) ? ex : [];
    $("demo-pill").hidden = !health.demo_mode;
  } catch { /* сервергүй үед ч хуудас харагдана */ }
  if (!examples.length) $("example-btn").hidden = true;
}

const MAX_CHARS = 2000;
function updateCount() {
  const n = $("goal-text").value.length;
  const c = $("goal-count");
  c.textContent = `${n}/${MAX_CHARS}`;
  c.classList.toggle("near", n > MAX_CHARS * 0.9);
}

function fillExample() {
  const ex = examples[exampleIdx % examples.length];
  exampleIdx += 1;
  $("goal-text").value = ex.текст;
  const t = ex.тоо || {};
  $("f-age").value = t.нас ?? "";
  $("f-income").value = t.сарын_орлого ?? "";
  $("f-debt").value = t.нийт_өр ?? "";
  $("f-savings").value = t.хадгаламж ?? "";
  $("f-kids").value = t.хүүхдийн_тоо ?? "";
  $("f-home").checked = !!t.байртай;
  $("f-married").checked = !!t.гэрлэсэн;
  if (t.боловсрол) $("f-edu").value = t.боловсрол;
  $("optional").open = true;
  updateCount();
  $("example-btn").textContent = `Жишээгээр бөглөх (${(exampleIdx - 1) % examples.length + 1}/${examples.length})`;
}

function resetForm() {
  $("ips-form").reset();
  updateCount();
  $("result-section").hidden = true;
  $("form-error").hidden = true;
  exampleIdx = 0;
  $("example-btn").textContent = "Жишээгээр бөглөх";
  $("goal-text").focus();
}

// ---------- IPS гаргах ----------
async function onSubmit(e) {
  e.preventDefault();
  const text = $("goal-text").value.trim();
  const err = $("form-error");
  err.hidden = true;
  if (!text || text.length > MAX_CHARS) {
    err.textContent = !text ? "Зорилго, нөхцөлөө бичнэ үү."
      : `Текст хэт урт байна. ${MAX_CHARS} тэмдэгтээс хэтрэхгүй бичнэ үү.`;
    err.hidden = false;
    $("goal-text").focus();
    return;
  }

  const btn = $("submit-btn");
  setBusy(btn, true, "Боловсруулж байна…");
  const riskBody = buildRiskBody();
  try {
    const [an, risk] = await Promise.all([
      postJSON("/analyze", { text }),
      riskBody ? postJSON("/risk-score", riskBody).catch((x) => ({ _error: x.message })) : Promise.resolve(null),
    ]);
    renderResult(an, risk);
    $("result-section").hidden = false;
    $("result-section").scrollIntoView({ behavior: "smooth" });
  } catch (x) {
    err.textContent = x.message || "Алдаа гарлаа. Дахин оролдоно уу.";
    err.hidden = false;
  } finally {
    setBusy(btn, false);
  }
}

function buildRiskBody() {
  const age = num("f-age"), income = num("f-income");
  if (age == null || income == null) return null;  // нас, орлогогүй бол ML оноо гаргахгүй
  const debt = num("f-debt") ?? 0, savings = num("f-savings") ?? 0;
  return {
    нас: age, сарын_орлого: income, нийт_өр: debt, нөөц_мөнгө: savings,
    цэвэр_хөрөнгө: savings - debt,
    байртай: $("f-home").checked, хүүхдийн_тоо: num("f-kids") ?? 0,
    гэрлэсэн: $("f-married").checked, боловсрол: $("f-edu").value,
  };
}

function reviewFrequency(r) {
  const y = r.хугацаа_жил;
  let base = y != null && y <= 3 ? "6 сар тутам" : "Жилд нэг удаа";
  if (r.зөрчил) base = "3 сарын дараа (зөрчлийг шийдсэний дараа) дахин, цаашид " + base.toLowerCase();
  return base + ". Ажил, гэр бүл, орлогод томоохон өөрчлөлт гарвал даруй.";
}

function renderResult(an, risk) {
  const r = an.үр_дүн;
  const profile = r.профайл;

  // Demo тэмдэглэгээ
  const note = $("analyze-demo");
  note.hidden = !an.demo;
  if (an.demo) note.textContent = `${an.demo_тэмдэглэл} · ${an.demo_эх}`;

  // Профайлын карт
  const card = $("profile-card");
  card.className = `card p-${profile}`;
  const badge = $("profile-badge");
  badge.className = `badge badge-${profile}`;
  badge.textContent = profile;
  $("lvl-ability").textContent = r.чадвар;
  $("lvl-willing").textContent = r.хүсэл;

  // Анхааруулгууд
  const warns = $("warnings");
  warns.replaceChildren();
  const list = [];
  if (r.зөрчил) list.push(r.зөрчлийн_тайлбар || "Эрсдэл даах чадвар, хүсэл хоёр зөрж байна.");
  if (r.чадвар !== r.хүсэл && !r.зөрчил)
    list.push(`Чадвар (${r.чадвар}) ба хүсэл (${r.хүсэл}) ялгаатай тул профайлыг бага талаар нь сонгосон.`);
  if (r.хугацаа_жил != null && r.хугацаа_жил <= 3 && profile !== "Хамгаалалттай")
    list.push(`Таны хугацаа ${r.хугацаа_жил} жил тул хувьцааны их хэмжээний эрсдэл таны зорилгод аюултай байж болно.`);
  for (const w of list) warns.append(el("div", { class: "warning" }, el("strong", {}, "Анхаар: "), w));

  // IPS баримт бичиг
  const rows = [
    ["Зорилго", r.зорилго],
    ["Хугацаа", r.хугацаа_жил != null ? `${r.хугацаа_жил} жил` : "Тодорхойгүй"],
    ["Хөрвөх чадвар", `${r.хөрвөх_чадвар} (мөнгөө хэр хурдан бэлэн болгох хэрэгцээ)`],
    ["Эрсдэл", `Чадвар: ${r.чадвар} · Хүсэл: ${r.хүсэл} → ${profile}`],
    ["Хязгаарлалт", r.тусгай_хязгаарлалт || "Тусгай хязгаарлалт дурдаагүй"],
    ["Хянах давтамж", reviewFrequency(r)],
  ];
  $("ips-doc").replaceChildren(...rows.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v))));

  renderChart(profile);
  renderML(risk);
}

function renderChart(profile) {
  const mix = PORTFOLIOS[profile];
  const labels = Object.keys(mix);
  const values = Object.values(mix);
  const colors = labels.map((l) => ASSET_COLORS[l]);

  $("alloc-legend").replaceChildren(...labels.map((l, i) =>
    el("li", {}, el("span", { class: "sw", style: `background:${colors[i]}` }), l, el("span", { class: "pct" }, `${values[i]}%`))));

  if (typeof Chart === "undefined") return; // CDN ачаалагдаагүй бол зөвхөн жагсаалт харагдана
  if (chart) chart.destroy();
  chart = new Chart($("alloc-chart"), {
    type: "doughnut",
    data: { labels, datasets: [{ data: values, backgroundColor: colors, borderColor: "#fff", borderWidth: 2 }] },
    options: {
      cutout: "62%",
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => ` ${c.label}: ${c.parsed}%` } },
      },
    },
  });
}

function renderML(risk) {
  const body = $("ml-body");
  body.replaceChildren();
  body.classList.remove("ml-gray");
  if (!risk) {
    body.append(el("p", { class: "muted" }, "Нас, сарын орлогоо «Нэмэлт мэдээлэл» хэсэгт бөглөвөл ML загварын оноо гарна."));
    return;
  }
  if (risk._error) {
    body.append(el("p", { class: "muted" }, `ML оноо гаргаж чадсангүй: ${risk._error}`));
    return;
  }
  const gray = !!risk.out_of_range;
  body.classList.toggle("ml-gray", gray);
  if (gray) {
    // Найдваргүй үед оноог саарал харуулж, текстэн дэх (LLM) профайлыг гол болгоно
    body.append(el("div", { class: "warning" }, el("strong", {}, "Анхаар: "),
      `${risk.тайлбар}. Дээрх «Таны IPS» профайлыг гол болгоно уу.`));
  }
  body.append(el("div", { class: "ml-row" },
    el("span", { class: "ml-class" }, risk.ангилал),
    el("span", { class: "muted" }, `магадлал ${fmtPct(risk.магадлал)}${gray ? " · найдваргүй" : ""}`)));
  for (const [k, p] of Object.entries(risk.бүх_магадлал)) {
    body.append(el("div", { class: "prob" }, el("span", {}, k),
      el("div", { class: "bar" }, el("span", { style: `width:${(p * 100).toFixed(1)}%` })),
      el("span", { class: "num" }, fmtPct(p))));
  }
  body.append(el("p", { class: "hint" },
    "Америкийн өрхийн судалгаагаар сургасан загвар. Текстэн дэх IPS-ийг гол болгоно уу."));
}

// ---------- Чат ----------
async function onAsk(e) {
  e.preventDefault();
  const input = $("chat-input");
  const q = input.value.trim();
  if (!q) return;
  const log = $("chat-log");
  log.append(el("div", { class: "msg msg-user" }, q));
  const pending = el("div", { class: "msg msg-bot loading" }, "Эх сурвалжаас хайж байна…");
  log.append(pending);
  log.scrollTop = log.scrollHeight;
  input.value = "";
  const btn = $("chat-btn");
  setBusy(btn, true, "…");

  try {
    const res = await postJSON("/ask", { question: q });
    // Эх сурвалжийн мөрийг текстээс салгаж, доор нь тусад нь харуулна
    const answer = res.хариулт.split("\n\nЭх сурвалж:")[0];
    const msg = el("div", { class: "msg msg-bot" }, answer);
    if (res.эх_сурвалж && res.эх_сурвалж.length) {
      const ul = el("ul");
      for (const s of res.эх_сурвалж) {
        const [where, title] = s.split(" — ");
        const [file, ...page] = where.split(", ");
        ul.append(el("li", {}, el("span", { class: "file" }, file), page.length ? `, ${page.join(", ")}` : "",
          title ? el("span", { class: "muted" }, ` — ${title}`) : null));
      }
      msg.append(el("div", { class: "sources" }, el("b", {}, "Эх сурвалж:"), ul));
    }
    if (res.demo) msg.append(el("div", { class: "hint" }, res.demo_тэмдэглэл));
    pending.replaceWith(msg);
  } catch (x) {
    pending.classList.remove("loading");
    pending.textContent = x.message || "Алдаа гарлаа.";
  } finally {
    setBusy(btn, false);
    log.scrollTop = log.scrollHeight;
    input.focus();
  }
}

document.addEventListener("DOMContentLoaded", init);
