const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove("hidden");
const setStatus = (msg, kind = "") => {
  const s = $("status");
  s.textContent = msg;
  s.className = `status ${kind}`;
  s.classList.toggle("hidden", !msg);
};

for (const id of ["openOptions", "openOptions2"]) {
  $(id).addEventListener("click", (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); });
}

async function readProduct() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !/^https?:/.test(tab.url || "")) throw new Error("Open a product page on a shop website first.");
  const [res] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["extractor.js"] });
  return res.result;
}

function renderProduct(p) {
  if (p.image) $("productImg").src = p.image; else $("productImg").remove();
  $("productName").textContent = p.name || "Product";
  $("productMeta").textContent = [p.colour, p.garmentType].filter(Boolean).join(" · ");
  show("product");
}

async function runSize(p, settings) {
  show("sizeCard");
  const body = $("sizeBody");
  if (!settings.measurements) {
    body.append(el("p", {}, "Add your measurements in ", el("a", { href: "#", id: "goProfile" }, "your profile"), " to get a size."));
    $("goProfile").onclick = (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); };
    return;
  }
  if (!p.tables.length) {
    body.append(el("p", { class: "muted" }, "No size table found on this page. Tip: open the shop's size guide first (so it is loaded), then click the extension again."));
    return;
  }
  let lastError;
  for (const table of p.tables) {
    try {
      const r = await api("/api/size/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          measurements: settings.measurements,
          fit_preference: settings.fitPreference || "regular",
          garment_type: p.garmentType,
          table,
        }),
      });
      body.append(
        el("div", { class: "big" }, r.recommended, el("span", { class: `conf ${r.confidence}` }, `${r.confidence} confidence`)),
        el("p", {}, r.summary),
      );
      const list = el("ul", { class: "checks" });
      for (const c of r.best.checks) list.append(el("li", { class: c.status }, c.note));
      body.append(list);
      if (r.alternative) body.append(el("p", { class: "muted small" }, `Next best: ${r.alternative.size}`));
      if (r.chart.unit_detected === "in") body.append(el("p", { class: "muted small" }, "Chart was in inches – converted to cm."));
      return;
    } catch (e) {
      lastError = e;
    }
  }
  body.append(el("p", { class: "error" }, lastError.message));
}

async function runColour(p, settings) {
  show("colourCard");
  const body = $("colourBody");
  if (!settings.skin) {
    body.append(el("p", {}, "Upload a daylight photo in ", el("a", { href: "#", id: "goProfile2" }, "your profile"), " to check colours."));
    $("goProfile2").onclick = (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); };
    return;
  }
  if (!p.image) { body.append(el("p", { class: "muted" }, "No product image found.")); return; }
  try {
    const v = await api("/api/colour/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_url: p.image, season: settings.skin.season, undertone: settings.skin.undertone }),
    });
    const sw = (hex, title = "") => el("span", { class: "swatch", style: `background:${hex}`, title: title || hex });
    body.append(
      el("div", { class: "colour-row" }, sw(v.garment_hex, v.garment_colour_name),
        el("strong", {}, v.garment_colour_name), el("span", { class: `verdict ${v.verdict}` }, `${v.verdict} · ${v.score}/100`)),
      el("p", {}, v.reason),
      el("p", { class: "muted small" }, `Your type: ${settings.skin.season} (${settings.skin.undertone} undertone)`),
    );
    if (v.better_alternatives.length) {
      const alts = el("div", { class: "colour-row" }, el("span", { class: "small" }, "Try instead: "));
      v.better_alternatives.forEach((h) => alts.append(sw(h)));
      body.append(alts);
    }
  } catch (e) {
    body.append(el("p", { class: "error" }, e.message));
  }
}

function setupTryOn(p, settings) {
  if (!settings.photo || !p.image) return;
  show("tryonCard");
  $("tryonBtn").onclick = async () => {
    const btn = $("tryonBtn");
    const out = $("tryonBody");
    btn.disabled = true;
    btn.textContent = "Generating… (up to 90 s)";
    out.replaceChildren();
    try {
      const form = new FormData();
      form.append("photo", dataUrlToBlob(settings.photo), "me.jpg");
      form.append("garment_url", p.image);
      form.append("description", p.name || "a garment");
      const r = await api("/api/tryon", { method: "POST", body: form });
      out.append(el("img", { src: r.image, class: "tryon-result", alt: "Try-on preview" }));
    } catch (e) {
      out.append(el("p", { class: "error" }, e.message));
    } finally {
      btn.disabled = false;
      btn.textContent = "Show me wearing it";
    }
  };
}

(async () => {
  try {
    const settings = await getSettings();
    const product = await readProduct();
    setStatus("");
    renderProduct(product);
    await Promise.all([runSize(product, settings), runColour(product, settings)]);
    setupTryOn(product, settings);
  } catch (e) {
    setStatus(e.message, "error");
  }
})();
