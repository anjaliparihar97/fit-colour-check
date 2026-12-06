// Shared helpers for popup and options pages.
// Everything personal (measurements, skin profile, optional photo) lives ONLY in
// chrome.storage.local on this device. Nothing is synced or stored on a server.

const DEFAULTS = { backendUrl: "http://localhost:8000" };

async function getSettings() {
  const s = await chrome.storage.local.get(["backendUrl", "measurements", "fitPreference", "skin", "photo"]);
  return { ...DEFAULTS, ...s };
}

async function api(path, options = {}) {
  const { backendUrl } = await getSettings();
  let res;
  try {
    res = await fetch(backendUrl.replace(/\/$/, "") + path, options);
  } catch (e) {
    throw new Error(`Backend not reachable at ${backendUrl}. Is it running? (uvicorn app.main:app --port 8000)`);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    let msg = body.detail;
    if (Array.isArray(msg)) msg = msg.map((d) => d.msg).join("; ");
    throw new Error(msg || `Request failed (${res.status})`);
  }
  return body;
}

function dataUrlToBlob(dataUrl) {
  const [head, b64] = dataUrl.split(",");
  const mime = head.match(/data:(.*?);/)[1];
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  return new Blob([arr], { type: mime });
}

// Shrink a photo before storing/sending it (keeps storage small and faster uploads).
function resizeImage(file, maxSide = 768) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * scale);
      c.height = Math.round(img.height * scale);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      resolve(c.toDataURL("image/jpeg", 0.88));
      URL.revokeObjectURL(img.src);
    };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else e.setAttribute(k, v);
  }
  for (const c of children) if (c != null) e.append(c);
  return e;
}
