const $ = (id) => document.getElementById(id);
let PRODUCTS = [];
let lastQuoteId = null;

const money = (n) => n.toLocaleString("ro-RO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) {
    const t = await res.text();
    throw new Error(t.replace(/^\{"detail":"?|"?\}$/g, "") || res.statusText);
  }
  return res.json();
}

/* ---------- tabs ---------- */
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
    $("tab-quote").hidden = btn.dataset.tab !== "quote";
    $("tab-radar").hidden = btn.dataset.tab !== "radar";
    if (btn.dataset.tab === "radar" && !window.__radarLoaded) {
      window.__radarLoaded = true;
      radarSearch();
    }
  });
});

/* ---------- quote ---------- */
const currentProduct = () => PRODUCTS.find((p) => p.id === $("product").value);

function formBody() {
  const p = currentProduct();
  return {
    product_id: $("product").value,
    qty: parseFloat($("qty").value) || 0,
    colors: parseInt($("colors").value, 10) || 0,
    width_m: p && p.unit === "m2" ? parseFloat($("width").value) || 0 : 0,
    height_m: p && p.unit === "m2" ? parseFloat($("height").value) || 0 : 0,
    rush_pct: parseFloat($("rush").value) || 0,
    shipping: parseFloat($("shipping").value) || 0,
    discount_pct: 0,
    client: $("client").value.trim(),
    notes: $("notes").value.trim(),
  };
}

function toggleArea() {
  const p = currentProduct();
  const isArea = p && p.unit === "m2";
  document.querySelectorAll(".area").forEach((el) => (el.style.display = isArea ? "" : "none"));
  $("qtyHint").textContent = p ? `(${p.unit === "m2" ? "bucăți" : "buc"})` : "";
}

function renderResult(r) {
  if (!r) return;
  $("result").innerHTML = `
    <div class="price">${money(r.price)} <span>RON</span></div>
    <div class="unit">${money(r.unit_price)} RON / unitate · ${r.unit_note}</div>
    <div class="breakdown">
      <div><span>Material</span><b>${money(r.cost.material)}</b></div>
      <div><span>Cerneală</span><b>${money(r.cost.ink)}</b></div>
      <div><span>Manoperă</span><b>${money(r.cost.labor)}</b></div>
      <div><span>Pregătire (site)</span><b>${money(r.cost.setup)}</b></div>
      <div><span>Discount volum</span><b>${r.discount_pct}%</b></div>
      <div><span>Marjă reală</span><b>${r.margin_real_pct}%</b></div>
    </div>`;
}

async function refreshPreview() {
  const body = formBody();
  if (!body.product_id || body.qty <= 0) {
    $("result").innerHTML = '<div class="empty">Completează cantitatea pentru preț.</div>';
    return;
  }
  try {
    renderResult(await api("/api/quote/preview", { method: "POST", body: JSON.stringify(body) }));
  } catch (e) {
    $("result").innerHTML = `<div class="error">${esc(e.message)}</div>`;
  }
}

function renderProducts() {
  $("product").innerHTML = PRODUCTS.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
  $("products").innerHTML = PRODUCTS.map((p) => `
    <div class="product">
      <div class="pname">${esc(p.name)} <span class="tag">${p.unit}</span></div>
      <label>Material<input data-id="${p.id}" data-field="material" type="number" step="0.01" value="${p.material}"></label>
      <label>Cerneală/culoare<input data-id="${p.id}" data-field="ink_per_color" type="number" step="0.01" value="${p.ink_per_color}"></label>
      <label>Pregătire/culoare<input data-id="${p.id}" data-field="setup_per_color" type="number" step="0.01" value="${p.setup_per_color}"></label>
      <label>Minute/unitate<input data-id="${p.id}" data-field="labor_min" type="number" step="0.01" value="${p.labor_min}"></label>
      <label>Tarif orar<input data-id="${p.id}" data-field="labor_rate" type="number" step="1" value="${p.labor_rate}"></label>
      <label>Marjă %<input data-id="${p.id}" data-field="margin_pct" type="number" step="1" value="${p.margin_pct}"></label>
    </div>`).join("");
  document.querySelectorAll("#products input").forEach((inp) => {
    inp.addEventListener("change", async () => {
      await api(`/api/products/${inp.dataset.id}`, {
        method: "PUT",
        body: JSON.stringify({ [inp.dataset.field]: parseFloat(inp.value) }),
      });
      PRODUCTS = await api("/api/products");
      refreshPreview();
    });
  });
  toggleArea();
}

async function refreshQuotes() {
  const rows = await api("/api/quotes");
  $("quotes").innerHTML = rows.length
    ? rows.map((q) => `<div class="qrow">
        <span class="qid">#${q.id}</span>
        <span class="qclient">${esc(q.client) || "—"}</span>
        <span class="qprice">${money(q.price)} RON</span>
        <a href="/quote/${q.id}" target="_blank">deschide</a>
      </div>`).join("")
    : '<div class="empty">Nicio ofertă încă.</div>';
}

$("product").addEventListener("change", () => { toggleArea(); refreshPreview(); });
["qty", "colors", "width", "height", "rush", "shipping"].forEach((id) =>
  $(id).addEventListener("input", refreshPreview));

$("save").addEventListener("click", async () => {
  try {
    const r = await api("/api/quotes", { method: "POST", body: JSON.stringify(formBody()) });
    lastQuoteId = r.id;
    $("print").disabled = false;
    await refreshQuotes();
  } catch (e) {
    alert(e.message);
  }
});

$("print").addEventListener("click", () => {
  if (lastQuoteId) window.open(`/quote/${lastQuoteId}`, "_blank");
});

/* ---------- radar ---------- */
// Ce poate produce firma: textile (18/19), tipărituri (22), servicii de tipar (79).
const RADAR_DEFAULTS = { open: "1", cpv: "", kw: "tricou,îmbrăcăminte,uniformă,hanorac,bluză,șapcă,tipar,tipărire,broșură,flyer,pliant,cataloage,manuale școlare,afiș,banner,mesh,autocolant,roll-up,etichetă,serigrafie,personalizat,ambalaj,pungă,agendă,calendar,ștampilă", q: "", min: "0", max: "0", deadline: "0", source: "da,adv" };

function applyRadarDefaults() {
  $("rCpv").value = RADAR_DEFAULTS.cpv;
  $("rKw").value = RADAR_DEFAULTS.kw;
  $("rQ").value = RADAR_DEFAULTS.q;
  $("rMin").value = RADAR_DEFAULTS.min;
  $("rMax").value = RADAR_DEFAULTS.max;
  $("rDeadline").value = RADAR_DEFAULTS.deadline;
  $("rSource").value = RADAR_DEFAULTS.source;
  $("rOpen").value = RADAR_DEFAULTS.open;
}
function guessProduct(title, prefix) {
  const t = (title || "").toLowerCase();
  if (/tricou|textil|îmbrăcăminte|imbracaminte|hanorac|uniform/.test(t)) return "tricou";
  if (/banner|autocolant|mesh|roll-?up|afiș|afis/.test(t)) return "banner_pvc";
  if (/manual|broșur|brosur|flyer|pliant|catalog|tipar|tipări/.test(t)) return "flyer_a5";
  const map = { "18": "tricou", "19": "tricou", "22": "flyer_a5", "39": "rollup", "30": "rollup" };
  return map[prefix] || "tricou";
}

function prefillQuote(cpv, title, authority) {
  $("product").value = guessProduct(title, cpv);
  toggleArea();
  $("client").value = (authority || "").replace(/^\d+\s*-?\s*/, "");
  $("notes").value = title || "";
  document.querySelector('.tab[data-tab="quote"]').click();
  refreshPreview();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderTenders(data) {
  if (!data.items.length) {
    $("rResults").innerHTML = '<div class="empty">Nicio potrivire. Schimbă filtrele sau sincronizează din nou.</div>';
    return;
  }
  $("rResults").innerHTML = `
    <div class="rhead">${data.count} rezultate (afișate după valoare)</div>
    <table class="rtable">
      <thead><tr><th>Anunț</th><th>Obiect</th><th>CPV</th><th>Valoare</th><th>Termen</th><th></th></tr></thead>
      <tbody>${data.items.map((t) => `
        <tr class="rrow" data-cpv="${esc(t.cpv_prefix)}" data-title="${esc(t.title)}" data-auth="${esc(t.authority)}" data-url="${esc(t.url)}">
          <td class="rno"><span class="src ${t.source}">${t.source}</span> ${esc(t.notice_no)}</td>
          <td class="rtitle">${esc(t.title)}<div class="rauth">${esc(t.authority)}</div></td>
          <td class="rcpv">${esc((t.cpv || "").slice(0, 8))}</td>
          <td class="rval">${t.value ? money(t.value) : "—"}</td>
          <td class="rdate">${esc(t.deadline || "—")}${t.deadline && t.deadline < new Date().toISOString().slice(0,10) ? ' <span class="exp">expirat</span>' : ""}</td>
          <td><button class="mini" data-cpv="${esc(t.cpv_prefix)}" data-title="${esc(t.title)}" data-auth="${esc(t.authority)}">ofertă</button></td>
        </tr>`).join("")}
      </tbody>
    </table>`;
  const go = (el) => prefillQuote(el.dataset.cpv, el.dataset.title, el.dataset.auth);
  $("rResults").querySelectorAll("tr.rrow").forEach((row) => {
    row.addEventListener("click", () => {
      const url = row.dataset.url;
      if (url) window.open(url, "_blank", "noopener");
      else go(row);
    });
  });
  $("rResults").querySelectorAll("button.mini").forEach((b) => {
    b.addEventListener("click", (ev) => { ev.stopPropagation(); go(b.closest("tr")); });
  });
}

async function radarSearch() {
  const params = new URLSearchParams({
    cpv: $("rCpv").value.trim(),
    keywords: $("rKw").value.trim(),
    q: $("rQ").value.trim(),
    min_value: $("rMin").value || "0",
    max_value: $("rMax").value || "0",
    deadline_days: $("rDeadline").value || "0",
    sources: $("rSource").value,
    open_only: $("rOpen").value,
  });
  $("rStatus").textContent = "caut…";
  try {
    const data = await api(`/api/radar?${params}`);
    renderTenders(data);
    $("rStatus").textContent = `${data.count} potriviri`;
  } catch (e) {
    $("rStatus").textContent = e.message;
  }
}

$("rSearch").addEventListener("click", radarSearch);
$("rReset").addEventListener("click", () => { applyRadarDefaults(); radarSearch(); });
$("rSync").addEventListener("click", async () => {
  $("rStatus").textContent = "sincronizez SEAP…";
  try {
    const r = await api("/api/radar/sync", { method: "POST" });
    const parts = [`licitații ${r.cn}`, `achiziții directe ${r.da}`, `intenție ${r.adv}`];
    $("rStatus").textContent = `${parts.join(" · ")} — total ${r.stored} în bază`;
    await radarSearch();
  } catch (e) {
    $("rStatus").textContent = e.message;
  }
});

(async function init() {
  PRODUCTS = await api("/api/products");
  renderProducts();
  await refreshQuotes();
  refreshPreview();
})();
