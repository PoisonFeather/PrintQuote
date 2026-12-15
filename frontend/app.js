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
const RADAR_DEFAULTS = { open: "1", cpv: "", kw: "tricou,îmbrăcăminte,uniformă,hanorac,bluză,șapcă,tipar,tipărire,imprimare,broșură,flyer,pliant,cataloage,manuale școlare,afiș,banner,mesh,autocolant,roll-up,etichetă,serigrafie,personalizat,ambalaje personalizate,cutii personalizate,pungă,agendă,calendare,calendar perete,calendar birou,ștampilă,litere volumetrice,casetă luminoasă,totem,panou,placare,gravare,plexiglas,alucobond,forex,dibond,decupaj,printare 3d,machetă,trofeu,ecuson,lanyard,pix,cană",  q: "", min: "0", max: "0", deadline: "0", source: "da,adv",
  ex: "web, website, www, online, social media, facebook, instagram, newsletter, hosting, domeniu, spot publicitar, radio, televiziune, postare" };

function applyRadarDefaults() {
  $("rCpv").value = RADAR_DEFAULTS.cpv;
  $("rKw").value = RADAR_DEFAULTS.kw;
  $("rQ").value = RADAR_DEFAULTS.q;
  $("rMin").value = RADAR_DEFAULTS.min;
  $("rMax").value = RADAR_DEFAULTS.max;
  $("rDeadline").value = RADAR_DEFAULTS.deadline;
  $("rSource").value = RADAR_DEFAULTS.source;
  $("rOpen").value = RADAR_DEFAULTS.open;
  $("rEx").value = RADAR_DEFAULTS.ex;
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

function selection() {
  return { set: window.__rSel || (window.__rSel = new Set()) };
}

function updateSelBar(visibleCount) {
  const { set } = selection();
  const n = set.size;
  const btn = $("rPdf");
  btn.disabled = n === 0;
  btn.textContent = n ? `Export PDF (${n})` : "Export PDF";
  $("rSel").textContent = n
    ? `${n} ${n === 1 ? "anunț selectat" : "anunțuri selectate"}${visibleCount ? ` din ${visibleCount}` : ""}`
    : "niciun anunț selectat";
  const all = $("rAll");
  if (all && visibleCount) {
    all.checked = set.size > 0 && set.size === visibleCount;
    all.indeterminate = set.size > 0 && set.size < visibleCount;
  }
}

function renderTenders(data) {
  const { set } = selection();
  if (!data.items.length) {
    $("rResults").innerHTML = '<div class="empty">Nicio potrivire. Schimbă filtrele sau sincronizează din nou.</div>';
    updateSelBar(0);
    return;
  }
  $("rResults").innerHTML = `
    <div class="rhead">${data.count} rezultate · sortate după câte cuvinte-cheie se potrivesc · bifează ce vrei în PDF</div>
    <table class="rtable">
      <thead><tr>
        <th class="rchk"><input type="checkbox" id="rAll" title="Selectează tot"></th>
        <th>Anunț</th><th>Obiect</th><th>CPV</th><th>Valoare</th><th>Termen</th><th></th>
      </tr></thead>
      <tbody>${data.items.map((t) => `
        <tr class="rrow${set.has(t.id) ? " sel" : ""}" data-id="${esc(t.id)}" data-cpv="${esc(t.cpv_prefix)}" data-title="${esc(t.title)}" data-auth="${esc(t.authority)}" data-url="${esc(t.url)}">
          <td class="rchk"><input type="checkbox" class="rpick" value="${esc(t.id)}" ${set.has(t.id) ? "checked" : ""}></td>
          <td class="rno"><span class="src ${t.source}">${t.source}</span> ${esc(t.notice_no)}</td>
          <td class="rtitle">${esc(t.title)}<div class="rauth">${esc(t.authority)}</div>${(t.matches || []).length ? `<div class="rmatch">${t.matches.map((m) => `<span>${esc(m)}</span>`).join("")}</div>` : ""}</td>
          <td class="rcpv">${esc((t.cpv || "").slice(0, 8))}</td>
          <td class="rval">${t.value ? money(t.value) : "—"}</td>
          <td class="rdate">${esc(t.deadline || "—")}${t.deadline && t.deadline < new Date().toISOString().slice(0,10) ? ' <span class="exp">expirat</span>' : ""}</td>
          <td><button class="mini" data-cpv="${esc(t.cpv_prefix)}" data-title="${esc(t.title)}" data-auth="${esc(t.authority)}">ofertă</button></td>
        </tr>`).join("")}
      </tbody>
    </table>`;
  const go = (el) => prefillQuote(el.dataset.cpv, el.dataset.title, el.dataset.auth);
  $("rResults").querySelectorAll("tr.rrow").forEach((row) => {
    row.addEventListener("click", (ev) => {
      if (ev.target.closest("input,button,label")) return; // bifarea nu deschide anunțul
      const url = row.dataset.url;
      if (url) window.open(url, "_blank", "noopener");
      else go(row);
    });
  });
  $("rResults").querySelectorAll("button.mini").forEach((b) => {
    b.addEventListener("click", (ev) => { ev.stopPropagation(); go(b.closest("tr")); });
  });
  $("rResults").querySelectorAll("input.rpick").forEach((cb) => {
    cb.addEventListener("change", (ev) => {
      ev.stopPropagation();
      const id = cb.value;
      const row = cb.closest("tr");
      if (cb.checked) set.add(id); else set.delete(id);
      row.classList.toggle("sel", cb.checked);
      updateSelBar(data.items.length);
    });
  });
  const all = $("rAll");
  if (all) {
    all.addEventListener("change", () => {
      const on = all.checked;
      $("rResults").querySelectorAll("input.rpick").forEach((cb) => {
        cb.checked = on;
        cb.closest("tr").classList.toggle("sel", on);
        if (on) set.add(cb.value); else set.delete(cb.value);
      });
      updateSelBar(data.items.length);
    });
  }
  updateSelBar(data.items.length);
}

async function exportPdf() {
  const { set } = selection();
  const ids = [...set];
  if (!ids.length) return;
  const btn = $("rPdf");
  btn.disabled = true;
  btn.textContent = "generez PDF…";
  try {
    const res = await fetch("/api/radar/export.pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids, keywords: $("rKw").value.split(",").map((k) => k.trim()).filter(Boolean) }),
    });
    if (!res.ok) throw new Error((await res.text()).slice(0, 200) || res.statusText);
    const blob = await res.blob();
    const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1]
      || `radar-seap-${new Date().toISOString().slice(0, 10)}.pdf`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    $("rStatus").textContent = `${ids.length} ${ids.length === 1 ? "anunț" : "anunțuri"} → PDF`;
  } catch (e) {
    alert(`Export eșuat: ${e.message}`);
    $("rStatus").textContent = "export eșuat";
  } finally {
    updateSelBar([]);
  }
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
    exclude: $("rEx").value.trim(),
  });
  $("rStatus").textContent = "caut…";
  try {
    const data = await api(`/api/radar?${params}`);
    // selections that fell out of this result set would be invisible — drop them
    const visible = new Set(data.items.map((t) => t.id));
    const { set } = selection();
    [...set].forEach((id) => { if (!visible.has(id)) set.delete(id); });
    renderTenders(data);
    $("rStatus").textContent = `${data.count} potriviri` + (data.blocked ? ` · ${data.blocked} ascunse (publicitate online)` : "");
  } catch (e) {
    $("rStatus").textContent = e.message;
  }
}

$("rSearch").addEventListener("click", radarSearch);
$("rPdf").addEventListener("click", exportPdf);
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
