const $ = (id) => document.getElementById(id);
let PRODUCTS = [];
let lastQuoteId = null;

const money = (n) => n.toLocaleString("ro-RO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    const t = await res.text();
    throw new Error(t.replace(/^\{"detail":"?|"?\}$/g, "") || res.statusText);
  }
  return res.json();
}

function currentProduct() {
  return PRODUCTS.find((p) => p.id === $("product").value);
}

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
    $("result").innerHTML = `<div class="error">${e.message}</div>`;
  }
}

function renderProducts() {
  $("product").innerHTML = PRODUCTS.map((p) => `<option value="${p.id}">${p.name}</option>`).join("");
  $("products").innerHTML = PRODUCTS.map((p) => `
    <div class="product">
      <div class="pname">${p.name} <span class="tag">${p.unit}</span></div>
      <label>Material<input data-id="${p.id}" data-field="material" type="number" step="0.01" value="${p.material}"></label>
      <label>Cerneală/culoare<input data-id="${p.id}" data-field="ink_per_color" type="number" step="0.01" value="${p.ink_per_color}"></label>
      <label>Pregătire/culoare<input data-id="${p.id}" data-field="setup_per_color" type="number" step="0.01" value="${p.setup_per_color}"></label>
      <label>Minute/unitate<input data-id="${p.id}" data-field="labor_min" type="number" step="0.01" value="${p.labor_min}"></label>
      <label>Tarif orar<input data-id="${p.id}" data-field="labor_rate" type="number" step="1" value="${p.labor_rate}"></label>
      <label>Marjă %<input data-id="${p.id}" data-field="margin_pct" type="number" step="1" value="${p.margin_pct}"></label>
    </div>`).join("");
  document.querySelectorAll("#products input").forEach((inp) => {
    inp.addEventListener("change", async () => {
      const id = inp.dataset.id;
      await api(`/api/products/${id}`, {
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
        <span class="qclient">${q.client || "—"}</span>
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

(async function init() {
  PRODUCTS = await api("/api/products");
  renderProducts();
  await refreshQuotes();
  refreshPreview();
})();
