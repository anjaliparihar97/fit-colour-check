"""FastAPI app: size recommendation, colour analysis, optional try-on, demo shop.

Run:  uvicorn app.main:app --reload --port 8000   (from the backend/ folder)
Docs: http://localhost:8000/docs
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .colour import analyse_garment, analyse_skin, decode_base64_image
from .models import ColourCheckRequest, ColourVerdict, SizeRecommendation, SizeRequest, SkinProfile
from .sizing import recommend
from .tryon import TryOnUnavailable, try_on

MAX_IMAGE_BYTES = 8 * 1024 * 1024
STATIC = Path(__file__).parent / "static"

app = FastAPI(
    title="Fit & Colour Check API",
    version=__version__,
    description="Explainable size advice, colour suitability and optional virtual try-on. "
    "Images are processed in memory and never stored.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(chrome-extension://.*|http://(localhost|127\.0\.0\.1)(:\d+)?)$",
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.mount("/demo", StaticFiles(directory=STATIC / "demo", html=True), name="demo")


# ---------------------------------------------------------------- helpers


def fetch_image(url: str) -> bytes:
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(400, "Image URL must start with http:// or https://")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 FitColourCheck/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read(MAX_IMAGE_BYTES + 1)
    except Exception as exc:
        raise HTTPException(502, f"Could not download the product image: {exc}") from exc
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Product image is larger than 8 MB.")
    return data


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image is larger than 8 MB.")
    if not data:
        raise HTTPException(400, "Empty file.")
    return data


# ---------------------------------------------------------------- routes


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.post("/api/size/recommend", response_model=SizeRecommendation)
def size_recommend(req: SizeRequest) -> SizeRecommendation:
    try:
        return recommend(req)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/colour/skin", response_model=SkinProfile)
async def colour_skin(photo: UploadFile = File(...)) -> SkinProfile:
    data = await read_upload(photo)
    try:
        return analyse_skin(data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(400, f"Could not read the image: {exc}") from exc


@app.post("/api/colour/check", response_model=ColourVerdict)
def colour_check(req: ColourCheckRequest) -> ColourVerdict:
    data = decode_base64_image(req.image_base64) if req.image_base64 else fetch_image(req.image_url or "")
    try:
        return analyse_garment(data, req.season, req.undertone)
    except Exception as exc:
        raise HTTPException(400, f"Could not analyse the product image: {exc}") from exc


@app.post("/api/tryon")
async def tryon(
    photo: UploadFile = File(...),
    garment_url: str = Form(...),
    description: str = Form("a garment"),
) -> dict:
    person = await read_upload(photo)
    garment = fetch_image(garment_url)
    try:
        return {"image": try_on(person, garment, description)}
    except TryOnUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
