// Injected into the shop page when the popup opens (via chrome.scripting).
// It only READS the page: product name, colour, main image and size tables.
// The value of the last expression is returned to the popup.
(() => {
  const abs = (url) => {
    try { return new URL(url, location.href).href; } catch { return null; }
  };

  // 1) Structured data (schema.org Product) – most big shops include it.
  let product = {};
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const data = JSON.parse(s.textContent);
      const items = Array.isArray(data) ? data : data["@graph"] || [data];
      const p = items.find((x) => x && (x["@type"] === "Product" || (Array.isArray(x["@type"]) && x["@type"].includes("Product"))));
      if (p) { product = p; break; }
    } catch { /* ignore broken JSON-LD */ }
  }

  const meta = (prop) =>
    document.querySelector(`meta[property="${prop}"], meta[name="${prop}"]`)?.content || null;

  let image = product.image;
  if (Array.isArray(image)) image = image[0];
  if (image && typeof image === "object") image = image.url || image.contentUrl;
  image = image || meta("og:image");
  if (!image) {
    // Fallback: the largest visible image on the page.
    const imgs = [...document.images].filter((i) => i.naturalWidth > 200);
    imgs.sort((a, b) => b.naturalWidth * b.naturalHeight - a.naturalWidth * a.naturalHeight);
    image = imgs[0]?.currentSrc || imgs[0]?.src || null;
  }

  // 2) Size tables: any <table> whose text mentions size/measurement words.
  const SIZE_WORDS = /(size|größe|groesse|chest|bust|brust|waist|taille|bund|hip|hüft|inseam|innenbein|länge|length)/i;
  const tables = [];
  for (const t of document.querySelectorAll("table")) {
    if (!SIZE_WORDS.test(t.textContent)) continue;
    const rows = [...t.rows].map((r) => [...r.cells].map((c) => c.textContent.replace(/\s+/g, " ").trim()));
    if (rows.length >= 2 && rows[0].length >= 2) tables.push(rows);
  }

  const name = product.name || meta("og:title") || document.title;
  const text = `${name} ${product.category || ""} ${location.pathname}`.toLowerCase();
  const garmentType =
    /(jeans|hose|trouser|pant|chino|shorts|rock|skirt|legging)/.test(text) ? "bottom" :
    /(kleid|dress|jumpsuit)/.test(text) ? "dress" :
    /(jacke|jacket|mantel|coat|parka|blazer)/.test(text) ? "outerwear" : "top";

  return {
    url: location.href,
    name,
    colour: product.color || null,
    image: image ? abs(image) : null,
    garmentType,
    tables,
  };
})();
