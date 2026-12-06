const $ = (id) => document.getElementById(id);
const flash = (id, msg, ok = true) => {
  $(id).textContent = msg;
  $(id).className = `small ${ok ? "ok" : "error"}`;
};

function renderSkin(skin) {
  const box = $("skinResult");
  box.replaceChildren();
  if (!skin) return;
  const pal = el("div", { class: "colour-row" });
  skin.palette.forEach((h) => pal.append(el("span", { class: "swatch", style: `background:${h}`, title: h })));
  box.append(
    el("p", {}, el("span", { class: "swatch", style: `background:${skin.skin_hex}` }),
      ` Undertone: `, el("strong", {}, skin.undertone), ` · Depth: `, el("strong", {}, skin.depth),
      ` · Season: `, el("strong", {}, skin.season)),
    el("p", { class: "small" }, "Your best colours:"),
    pal,
    el("p", { class: "muted small" }, skin.note),
  );
}

async function load() {
  const s = await getSettings();
  $("backendUrl").value = s.backendUrl;
  const form = $("measureForm");
  for (const [k, v] of Object.entries(s.measurements || {})) if (form.elements[k]) form.elements[k].value = v;
  form.elements.fitPreference.value = s.fitPreference || "regular";
  $("keepPhoto").checked = Boolean(s.photo);
  renderSkin(s.skin);
}

$("measureForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const m = {};
  for (const k of ["chest", "waist", "hips", "shoulder", "length", "sleeve", "inseam"]) {
    const v = parseFloat(form.elements[k].value);
    if (!Number.isNaN(v)) m[k] = v;
  }
  if (!Object.keys(m).length) return flash("measureMsg", "Enter at least one measurement.", false);
  await chrome.storage.local.set({ measurements: m, fitPreference: form.elements.fitPreference.value });
  flash("measureMsg", "Saved ✓");
});

$("analyseBtn").addEventListener("click", async () => {
  const file = $("photoInput").files[0];
  if (!file) return flash("skinMsg", "Choose a photo first.", false);
  flash("skinMsg", "Analysing…");
  try {
    const dataUrl = await resizeImage(file, 768);
    const form = new FormData();
    form.append("photo", dataUrlToBlob(dataUrl), "photo.jpg");
    const skin = await api("/api/colour/skin", { method: "POST", body: form });
    await chrome.storage.local.set({ skin });
    if ($("keepPhoto").checked) await chrome.storage.local.set({ photo: dataUrl });
    else await chrome.storage.local.remove("photo");
    renderSkin(skin);
    flash("skinMsg", "Done ✓");
  } catch (err) {
    flash("skinMsg", err.message, false);
  }
});

$("keepPhoto").addEventListener("change", async (e) => {
  if (!e.target.checked) {
    await chrome.storage.local.remove("photo");
    flash("skinMsg", "Photo removed from this device.");
  }
});

$("saveBackend").addEventListener("click", async () => {
  await chrome.storage.local.set({ backendUrl: $("backendUrl").value.trim() || DEFAULTS.backendUrl });
  flash("settingsMsg", "Saved ✓");
});

$("deleteAll").addEventListener("click", async () => {
  await chrome.storage.local.clear();
  await load();
  $("measureForm").reset();
  flash("settingsMsg", "All your data was deleted from this device.");
});

load();
