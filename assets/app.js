"use strict";
/* 薅羊毛信息站前端：读取 data/deals.json 渲染，纯静态零依赖。
   口径：双轴分类（类目 × 获取方式）；真福利精选只收已核实的
   直接免费/可领取；待核实如实标注；订阅与收藏存 localStorage。 */

const CATEGORIES = [
  ["freebie", "🎁 真福利精选"],
  ["shopping", "🛒 购物好价"],
  ["ai", "🤖 AI额度"],
  ["game", "🎮 游戏限免"],
  ["bank", "🏦 银行话费"],
  ["software", "💿 软件会员"],
  ["vpn", "🔐 VPN"],
  ["daily", "📰 省钱日报"],
  ["coupon", "🎟️ 优惠码"],
];
const CAT_LABEL = Object.fromEntries(CATEGORIES);
const OBTAIN_LABEL = {
  free: "直接免费", conditional: "有条件", lottery: "抽奖",
  trial: "试用", promo: "推广", paid: "付费",
};

const state = {
  data: null,
  tab: "freebie",
  search: "",
  obtain: "",
  onlyVerified: false,
  onlyFav: false,
  watch: load("ym_watch", ""),
  block: load("ym_block", ""),
  priceCap: load("ym_price_cap", ""),
  favs: new Set(load("ym_favs", [])),
};

function load(key, fallback) {
  try {
    const v = localStorage.getItem(key);
    return v === null ? fallback : JSON.parse(v);
  } catch { return fallback; }
}
function save(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
}
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function fmtTime(iso) {
  if (!iso) return "未知";
  const d = new Date(iso);
  if (isNaN(d)) return "未知";
  return d.toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
function words(str) {
  return String(str || "").split(/[,，、\s]+/).map(w => w.trim().toLowerCase()).filter(Boolean);
}
function isUpcoming(item) {
  return item.starts_at && new Date(item.starts_at) > new Date();
}
function isFreebie(item) {
  // 真福利精选：官方源已核实 + 直接免费/可领取 + 已开领
  return item.verification === "verified"
    && (item.obtain === "free" || item.obtain === "conditional")
    && !isUpcoming(item);
}

function applyFilters(items) {
  const q = state.search.trim().toLowerCase();
  const block = words(state.block);
  const cap = state.priceCap === "" ? null : Number(state.priceCap);
  return items.filter(item => {
    const hay = `${item.title} ${item.source} ${(item.tags || []).join(" ")}`.toLowerCase();
    if (q && !hay.includes(q)) return false;
    if (block.some(w => hay.includes(w))) return false;
    if (state.obtain && item.obtain !== state.obtain) return false;
    if (state.onlyVerified && item.verification !== "verified") return false;
    if (state.onlyFav && !state.favs.has(item.id)) return false;
    if (cap !== null && !isNaN(cap) && item.currency === "CNY"
        && item.price_value !== null && item.price_value > cap) return false;
    return true;
  });
}
function sortItems(items) {
  const watch = words(state.watch);
  const hit = item => watch.some(w =>
    `${item.title} ${item.source}`.toLowerCase().includes(w)) ? 1 : 0;
  return [...items].sort((a, b) =>
    hit(b) - hit(a)
    || (b.verification === "verified") - (a.verification === "verified")
    || (b.quality || 0) - (a.quality || 0));
}

function badges(item) {
  const watch = words(state.watch).some(w =>
    `${item.title} ${item.source}`.toLowerCase().includes(w));
  const parts = [
    `<span class="badge">${esc(CAT_LABEL[item.category] || item.category)}</span>`,
    `<span class="badge ${item.obtain === "free" ? "free" : ""}">${esc(OBTAIN_LABEL[item.obtain] || item.obtain)}</span>`,
    item.verification === "verified"
      ? `<span class="badge verified">已核实</span>`
      : `<span class="badge unverified">待核实</span>`,
  ];
  if (isUpcoming(item)) parts.push(`<span class="badge risk">即将开领 ${esc(fmtTime(item.starts_at))}</span>`);
  if (watch) parts.push(`<span class="badge watch">★ 关注命中</span>`);
  return `<div class="badges">${parts.join("")}</div>`;
}

function conditionText(c) {
  if (!c) return "未知";
  const bits = [];
  if (c.need_bundle === true) bits.push("需凑单");
  if (c.need_bundle === false) bits.push("无需凑单");
  if (c.need_membership === true) bits.push("需会员/新用户");
  if (c.need_membership === false) bits.push("无需会员");
  if (c.need_payment) bits.push(`指定支付：${c.need_payment}`);
  if (c.note) bits.push(c.note);
  return bits.length ? bits.join("；") : "未知，见原文";
}

function couponCard(item) {
  const c = item.coupon;
  if (!c) return "";
  const dims = [
    ["过期时间", c.expiry], ["最低消费", c.min_spend],
    ["排除商品", c.exclusions], ["地区限制", c.region],
  ];
  const known = dims.filter(([, v]) => v).length;
  const rows = dims.map(([k, v]) =>
    `<div class="kv"><b>${k}</b>：${esc(v || "未公布")}</div>`).join("");
  return `<div class="verify">
    <div class="kv"><b>优惠码</b>：${esc(c.code || "无公开码，走官方优惠路径")}
      <span class="badge ${known >= 3 ? "verified" : "unverified"}">${known >= 3 ? "核验四项中 " + known + " 项有据" : "核验信息不足，待核实"}</span></div>
    ${rows}
    <div class="kv">正规路径优先：商家官方活动页 → 首单/会员价 → 学生优惠 → 银行支付立减 → 返利渠道。一次只用一个码，返利在付款前激活。</div>
  </div>`;
}

function card(item, reason) {
  const fav = state.favs.has(item.id);
  const sources = (item.sources || []).map(s =>
    `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)}</a>`).join("、");
  return `<article class="card">
    ${item.image ? `<img class="cover" src="${esc(item.image)}" alt="" loading="lazy" onerror="this.remove()">` : ""}
    <div class="card-body">
      ${badges(item)}
      <h3><a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">${esc(item.title)}</a></h3>
      <div class="price">${esc(item.price_text || "未知")}${item.original_price_text ? `<span class="orig">${esc(item.original_price_text)}</span>` : ""}</div>
      <div class="kv"><b>比较基准</b>：${esc(item.baseline || "待核实")}</div>
      <div class="kv"><b>条件</b>：${esc(conditionText(item.conditions))}</div>
      <div class="kv"><b>截止</b>：${esc(item.expires_at ? fmtTime(item.expires_at) : "未知")} · <b>发布</b>：${esc(fmtTime(item.published_at))} · <b>收录</b>：${esc(fmtTime(item.collected_at))}</div>
      <div class="kv"><b>来源</b>：${sources || esc(item.source)}</div>
      ${reason ? `<div class="reason">入选理由：${esc(reason)}</div>` : ""}
      ${couponCard(item)}
      <div class="verify">${esc(item.verification_note || "")}</div>
      <div class="card-foot">
        <a class="btn" href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">打开原文</a>
        <button class="fav ${fav ? "on" : ""}" data-fav="${esc(item.id)}" aria-pressed="${fav}">${fav ? "★ 已收藏" : "☆ 收藏"}</button>
      </div>
    </div>
  </article>`;
}

function entryCard(cardData) {
  return `<article class="card"><div class="card-body">
    <div class="badges">
      <span class="badge">${esc(CAT_LABEL[cardData.category] || cardData.category)}</span>
      <span class="badge">来源入口</span>
      <span class="badge ${cardData.verification === "verified" ? "verified" : "unverified"}">${cardData.verification === "verified" ? "官方入口" : "待核实"}</span>
    </div>
    <h3><a href="${esc(cardData.url)}" target="_blank" rel="noopener noreferrer">${esc(cardData.title)}</a></h3>
    <p class="entry-note">${esc(cardData.note || "")}</p>
    <div class="kv"><b>来源</b>：${esc(cardData.source)}</div>
    <div class="card-foot"><a class="btn ghost" href="${esc(cardData.url)}" target="_blank" rel="noopener noreferrer">去看看</a></div>
  </div></article>`;
}

function emptyBox(text) {
  return `<div class="empty">${esc(text)}</div>`;
}

function renderOverview() {
  const items = state.data.items || [];
  const freebies = items.filter(isFreebie).length;
  const soon = items.filter(i => i.expires_at
    && new Date(i.expires_at) - new Date() < 48 * 3600e3
    && new Date(i.expires_at) > new Date()).length;
  const failed = (state.data.sources || []).filter(s => !s.ok).length;
  document.getElementById("overview").innerHTML = [
    [items.length, "在架条目（去重后）"],
    [freebies, "真福利精选"],
    [(state.data.picks || []).length, "今日精选（过五道闸）"],
    [soon, "48 小时内截止"],
    [failed ? `${failed} 个源异常` : "全部正常", "信息源状态"],
  ].map(([n, label]) => `<div class="stat"><b>${esc(n)}</b><span>${esc(label)}</span></div>`).join("");
  document.getElementById("meta").textContent =
    `数据更新：${fmtTime(state.data.generated_at)}（北京时间）· 每天早上 8 点（北京时间）自动刷新`;
}

function renderPicks() {
  const byId = Object.fromEntries((state.data.items || []).map(i => [i.id, i]));
  const picks = (state.data.picks || []).filter(p => byId[p.id]);
  document.getElementById("picks").innerHTML = picks.length
    ? picks.map(p => card(byId[p.id], p.reason)).join("")
    : emptyBox("今日暂无过五道闸的精选：没有 12 小时内新开领的已核实福利。宁缺毋滥，不拿旧条目凑数，下面的频道里仍有在架福利可领。");
}

function tabCount(key) {
  const items = state.data.items || [];
  if (key === "freebie") return items.filter(isFreebie).length;
  if (key === "daily") return (state.data.picks || []).length;
  if (key === "coupon") return items.filter(i => i.coupon).length;
  return items.filter(i => i.category === key).length;
}
function renderTabs() {
  document.getElementById("tabs").innerHTML = CATEGORIES.map(([key, label]) =>
    `<button class="tab ${state.tab === key ? "active" : ""}" data-tab="${key}">${label}<span class="n">${tabCount(key)}</span></button>`
  ).join("");
}

function renderContent() {
  const box = document.getElementById("content");
  const items = state.data.items || [];
  const entries = state.data.entry_cards || [];

  if (state.tab === "daily") {
    const byId = Object.fromEntries(items.map(i => [i.id, i]));
    const picks = (state.data.picks || []).filter(p => byId[p.id]);
    if (!picks.length) {
      box.innerHTML = `<h2 class="group-title">📰 省钱日报</h2>`
        + emptyBox("今日无过闸羊毛：没有条目同时满足已核实、直接免费/可领取、12 小时内新鲜这三条。不凑数，明天再看，或去各频道捡在架福利。");
      return;
    }
    const groups = {};
    for (const p of picks) (groups[byId[p.id].category] ||= []).push(p);
    box.innerHTML = `<h2 class="group-title">📰 省钱日报（${esc(fmtTime(state.data.generated_at))} 生成）</h2>`
      + Object.entries(groups).map(([cat, ps]) =>
        `<h3 class="group-title">${esc(CAT_LABEL[cat] || cat)}</h3>
         <div class="cards">${ps.map(p => card(byId[p.id], p.reason)).join("")}</div>`).join("");
    return;
  }

  if (state.tab === "coupon") {
    const withCoupon = sortItems(applyFilters(items.filter(i => i.coupon)));
    const paths = entries.filter(e => ["shopping", "software", "bank", "vpn"].includes(e.category));
    box.innerHTML = `<h2 class="group-title">🎟️ 优惠码区</h2>
      <div class="panel"><div class="kv">本站不编造优惠码。带码条目必须逐项核对<b>过期时间、最低消费、排除商品、地区限制</b>，四项至少三项有据才标已核验，未公布就写未公布。要求填个人信息才解锁的码、无来源无日期的码，直接当风险处理。</div></div>`
      + (withCoupon.length
        ? `<div class="cards">${withCoupon.map(i => card(i)).join("")}</div>`
        : emptyBox("当前没有带公开优惠码的条目。下面是正规优惠路径入口，先走官方活动页、首单/会员价、学生优惠和银行支付立减。"))
      + `<h3 class="group-title">正规优惠路径入口</h3><div class="cards">${paths.map(entryCard).join("")}</div>`;
    return;
  }

  let list = state.tab === "freebie" ? items.filter(isFreebie)
    : items.filter(i => i.category === state.tab);
  list = sortItems(applyFilters(list));
  const catEntries = entries.filter(e =>
    state.tab === "freebie" ? e.verification === "verified" : e.category === state.tab);
  const emptyText = state.tab === "freebie"
    ? "当前没有已核实且已开领的真福利。抽奖、试用、推广和待核实条目不会混进这里，去游戏限免等频道看看。"
    : "这个频道当前没有符合筛选的条目。可以清掉搜索/屏蔽词再看，或用下面的来源入口自己去捡。";
  box.innerHTML =
    (list.length ? `<div class="cards">${list.map(i => card(i)).join("")}</div>` : emptyBox(emptyText))
    + (catEntries.length
      ? `<h3 class="group-title">来源入口（无可靠公开接口的源，点开自己核对）</h3>
         <div class="cards">${catEntries.map(entryCard).join("")}</div>` : "");
}

function renderSources() {
  const rows = (state.data.sources || []).map(s => `<tr>
    <td><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)}</a></td>
    <td class="${s.ok ? "ok" : "bad"}">${s.ok ? "✅ 正常" : (s.blocked ? "⛔ 被拦/限流" : "⚠️ 失败")}</td>
    <td>${esc(s.cadence || "")}</td>
    <td>${s.ok ? `${s.count} 条` : "—"}</td>
    <td>${esc(fmtTime(s.last_success_at))}</td>
    <td>${esc(s.message || "")}</td>
  </tr>`).join("");
  document.getElementById("sources").innerHTML =
    `<table class="sources"><thead><tr><th>信息源</th><th>状态</th><th>节奏</th><th>本轮</th><th>上次成功</th><th>说明</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function render() {
  renderOverview(); renderPicks(); renderTabs(); renderContent(); renderSources();
}

/* 横向拖拽滚动：鼠标拖拽 + 滚轮横滚；触摸走原生滑动。
   拖动超过阈值后松手，吞掉随之而来的 click，避免误点页签。 */
function makeDraggable(el) {
  if (!el) return;
  let down = false, startX = 0, startScroll = 0, dragged = false;
  el.addEventListener("pointerdown", e => {
    if (e.pointerType === "touch" || e.button !== 0) return;
    down = true; dragged = false;
    startX = e.clientX; startScroll = el.scrollLeft;
  });
  el.addEventListener("pointermove", e => {
    if (!down) return;
    const dx = e.clientX - startX;
    if (!dragged && Math.abs(dx) > 5) {
      dragged = true;
      el.classList.add("dragging");
      try { el.setPointerCapture(e.pointerId); } catch {}
    }
    if (dragged) el.scrollLeft = startScroll - dx;
  });
  const end = () => {
    if (!down) return;
    down = false;
    el.classList.remove("dragging");
    // dragged 保持到 click 事件处理完再清，见下方捕获阶段监听
    setTimeout(() => { dragged = false; }, 0);
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("click", e => {
    if (dragged) { e.preventDefault(); e.stopPropagation(); dragged = false; }
  }, true);
  el.addEventListener("wheel", e => {
    if (el.scrollWidth <= el.clientWidth) return;
    const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    if (!delta) return;
    const before = el.scrollLeft;
    el.scrollLeft += delta;
    if (el.scrollLeft !== before) e.preventDefault();
  }, { passive: false });
  el.addEventListener("dragstart", e => e.preventDefault());
}

function bind() {
  makeDraggable(document.getElementById("tabs"));
  document.getElementById("tabs").addEventListener("click", e => {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    state.tab = btn.dataset.tab;
    renderTabs(); renderContent();
  });
  document.body.addEventListener("click", e => {
    const btn = e.target.closest("[data-fav]");
    if (!btn) return;
    const id = btn.dataset.fav;
    state.favs.has(id) ? state.favs.delete(id) : state.favs.add(id);
    save("ym_favs", [...state.favs]);
    renderPicks(); renderContent();
  });
  const search = document.getElementById("search");
  search.addEventListener("input", () => { state.search = search.value; renderContent(); });
  const obtain = document.getElementById("obtainFilter");
  obtain.addEventListener("change", () => { state.obtain = obtain.value; renderContent(); });
  const onlyVerified = document.getElementById("onlyVerified");
  onlyVerified.addEventListener("change", () => { state.onlyVerified = onlyVerified.checked; renderContent(); });
  const onlyFav = document.getElementById("onlyFav");
  onlyFav.addEventListener("change", () => { state.onlyFav = onlyFav.checked; renderContent(); });

  const watch = document.getElementById("watchWords");
  const block = document.getElementById("blockWords");
  const cap = document.getElementById("priceCap");
  watch.value = state.watch; block.value = state.block; cap.value = state.priceCap;
  watch.addEventListener("input", () => { state.watch = watch.value; save("ym_watch", state.watch); renderPicks(); renderContent(); });
  block.addEventListener("input", () => { state.block = block.value; save("ym_block", state.block); renderContent(); });
  cap.addEventListener("input", () => { state.priceCap = cap.value; save("ym_price_cap", state.priceCap); renderContent(); });
}

async function init() {
  bind();
  try {
    const resp = await fetch(`data/deals.json?t=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.data = await resp.json();
    render();
  } catch (err) {
    document.getElementById("meta").textContent = "数据加载失败";
    document.getElementById("content").innerHTML =
      emptyBox(`数据文件 data/deals.json 加载失败（${err.message}）。这不等于今天没有好价，请稍后刷新；本地预览请用静态服务器打开，不要直接双击 index.html。`);
  }
}
init();
