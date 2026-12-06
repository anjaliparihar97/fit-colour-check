# 👕 Fit & Colour Check

**A privacy-first Chrome extension that tells you which size fits you and whether a colour suits you – on any fashion shop.**

Wrong sizes are the main reason for fashion returns, and Germany has some of the highest return rates in Europe. Big shops build try-on tools that only work inside their own site and mostly show *how it looks*, not *whether it fits*. Fit & Colour Check works on any product page and explains its advice:

| Feature | What you get |
|---|---|
| 📏 **Explainable size advice** | Reads the shop's size table (English or German, rows or columns, cm or inches), compares it with your measurements and explains every point: *"Waist 86 cm is 2 cm above the 81–86 range – may feel tight."* |
| 🎨 **Colour suitability** | Estimates your skin undertone (warm / cool / neutral) from one daylight photo, then rates the product's main colour against your seasonal palette and suggests better alternatives. |
| 🪞 **Try-on preview (beta)** | Optional: shows you wearing the garment using the open-source IDM-VTON model on Hugging Face. |
| 🔒 **Privacy by design** | Measurements, colour profile and photo stay in your browser (`chrome.storage.local`). The backend processes images in memory and stores nothing. One click deletes all data. |

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Chrome extension (Manifest V3)"]
        P[Popup] -->|inject| X[extractor.js<br/>reads product, image, size tables]
        O[Options page<br/>measurements, photo] --> S[(chrome.storage.local)]
        P --> S
    end
    P -->|JSON| API
    O -->|photo| API
    subgraph Backend["FastAPI backend"]
        API[/REST API/] --> SZ[sizing.py<br/>parse table + score sizes]
        API --> C[colour.py<br/>skin undertone + garment colour]
        API --> T[tryon.py<br/>optional]
    end
    T -->|gradio_client| HF[(IDM-VTON on<br/>Hugging Face)]
```

**How the size advice works**
1. `extractor.js` collects every `<table>` on the page that mentions size words (*size, Größe, chest, Bundweite …*).
2. `sizing.parse_table` detects the layout (sizes as rows **or** columns), maps headers to standard names (*Brustumfang → chest*), parses ranges (`96-100`, `96 bis 100`, `98`) and converts inches to cm.
3. For each size it scores how far your measurements fall outside the range, weighted by garment type (chest matters most for tops, waist and hips for trousers). Tight is penalised more than loose; your fit preference (slim / regular / loose) shifts the target.
4. It returns the best size, a confidence level, the next-best size and a plain-language note for each measurement.

**How the colour advice works**
1. Skin pixels are found with a YCrCb skin rule, converted to CIE L\*a\*b\*, and the median hue angle gives the undertone (more yellow = warm, more pink = cool). Lightness gives depth.
2. Undertone + depth map to a season (spring, summer, autumn, winter), each with a palette.
3. The product's main colour is found by removing the white studio background and clustering pixels (k-means). Its distance (ΔE) to your palette gives a 0–100 score: *great / okay / avoid*. Neutrals (navy, grey, beige…) are never marked "avoid".

> ⚠️ Colour analysis is a transparent heuristic, not a perfect classifier. Lighting and filters change the result, so the UI asks for a daylight photo and presents the result as guidance.

## Quick start

### 1. Run the backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -r requirements-tryon.txt   # optional, only for the try-on preview
uvicorn app.main:app --reload --port 8000
```

* API docs: http://localhost:8000/docs
* Demo shop for testing: http://localhost:8000/demo/

Or with Docker:

```bash
cd backend
docker build -t fit-colour-check .
docker run -p 8000:8000 fit-colour-check
```

### 2. Load the extension

1. Open `chrome://extensions` in Chrome.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and select the `extension/` folder.
4. Pin the extension (puzzle icon → pin).

### 3. Try it

1. Click the extension → **⚙ Profile**. Enter your measurements and upload a daylight photo → **Analyse my colours**.
2. Open http://localhost:8000/demo/ (T-shirt) or http://localhost:8000/demo/jeans.html (German size table).
3. Click the extension icon. You'll see the recommended size, why, and the colour verdict.
4. On real shops: open the shop's **size guide** first so the table is loaded on the page, then click the extension.

### Run the tests

```bash
cd backend
pytest -q
```

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/size/recommend` | Body: measurements, fit preference, garment type, raw `table` (or structured `chart`). Returns size, confidence and explanations |
| `POST` | `/api/colour/skin` | Multipart `photo`. Returns undertone, depth, season and palette |
| `POST` | `/api/colour/check` | `image_url` or `image_base64` + season. Returns colour verdict, score and alternatives |
| `POST` | `/api/tryon` | Multipart `photo` + `garment_url`. Returns a try-on image (optional, uses Hugging Face) |

Example:

```bash
curl -X POST http://localhost:8000/api/size/recommend -H "Content-Type: application/json" -d '{
  "measurements": {"chest": 97, "waist": 84},
  "fit_preference": "regular",
  "garment_type": "top",
  "table": [["Size","Chest","Waist"],["M","93-98","81-86"],["L","99-104","87-92"]]
}'
```

## Try-on configuration (optional)

| Env variable | Default | Meaning |
|---|---|---|
| `HF_TOKEN` | – | Hugging Face token (free) for higher quota |
| `TRYON_SPACE` | `yisol/IDM-VTON` | Use your own duplicated Space if the public one is busy |

Public demo Spaces can be slow or change their API. If try-on fails, size and colour advice still work.

## Project structure

```
backend/
  app/
    main.py        FastAPI routes, CORS, demo shop
    models.py      Pydantic request/response models
    sizing.py      size table parsing + explainable recommendation
    colour.py      skin undertone, garment colour, palette scoring
    tryon.py       optional try-on via gradio_client
    static/demo/   two demo product pages for testing
  tests/           pytest: sizing, colour, API
extension/
  manifest.json    Manifest V3
  extractor.js     reads product data from the shop page
  popup/           results UI
  options/         profile: measurements, photo, privacy
```

## Limitations and next steps

- Size charts loaded only after clicking (modals, iframes) must be opened first.
- Body-measurement charts are supported; garment flat-lay measurements (e.g. "pit to pit") are not yet.
- Planned: learn from your past purchases ("M at brand X fit well"), LLM fallback for unusual tables, Firefox support.

## License

MIT
