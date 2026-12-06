"""Skin undertone detection and garment colour suitability.

Pure NumPy + Pillow so it installs easily. This is a transparent heuristic
(based on seasonal colour analysis), not a medical or perfect classifier:
lighting and camera white balance change the result, so the UI tells the user
to use a daylight photo without filters.
"""

from __future__ import annotations

import base64
import io
import math
from typing import Optional

import numpy as np
from PIL import Image, ImageOps

from .models import ColourVerdict, SkinProfile

# ---------------------------------------------------------------- colour maths


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb) -> str:
    r, g, b = (int(round(max(0, min(255, float(x))))) for x in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0-255, shape (...,3)) -> CIE L*a*b* (D65)."""
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array(
        [[0.4124564, 0.3575761, 0.1804375],
         [0.2126729, 0.7151522, 0.0721750],
         [0.0193339, 0.1191920, 0.9503041]]
    )
    xyz = c @ m.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def delta_e(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """CIE76 colour difference. ~2 = barely visible, >20 = clearly different."""
    return np.linalg.norm(np.asarray(lab1) - np.asarray(lab2), axis=-1)


# ---------------------------------------------------------------- palettes

PALETTES: dict[str, list[str]] = {
    # warm + light
    "spring": ["#ffb07c", "#ff7f50", "#f4c430", "#98c379", "#40e0d0",
               "#f5deb3", "#fa8072", "#c2b280", "#7fb3d5", "#ffd700"],
    # cool + light / soft
    "summer": ["#b0c4de", "#9fa8da", "#c8a2c8", "#e6a8b8", "#87a96b",
               "#708090", "#6a9fb5", "#d8bfd8", "#a3c1ad", "#f4c2c2"],
    # warm + deep / muted
    "autumn": ["#6b8e23", "#808000", "#cc7722", "#a0522d", "#b7410e",
               "#d2b48c", "#8b4513", "#556b2f", "#e1a95f", "#008080"],
    # cool + deep / clear
    "winter": ["#000000", "#ffffff", "#000080", "#dc143c", "#50c878",
               "#4b0082", "#c0c0c0", "#8b008b", "#0047ab", "#ff1493"],
}
OPPOSITE = {"spring": "summer", "summer": "autumn", "autumn": "winter", "winter": "autumn"}

COLOUR_NAMES: dict[str, str] = {
    "black": "#000000", "white": "#ffffff", "grey": "#808080", "charcoal": "#36454f",
    "navy": "#000080", "dark blue": "#293f6f", "blue": "#1f4fbf", "light blue": "#9ec9ee", "teal": "#008080",
    "turquoise": "#40e0d0", "green": "#2e8b57", "olive": "#6b8e23", "khaki": "#c3b091",
    "beige": "#e8d8b8", "camel": "#c19a6b", "brown": "#7b4a2a", "rust": "#b7410e",
    "orange": "#ff8c00", "coral": "#ff7f50", "mustard": "#e1ad01", "yellow": "#f5e050",
    "red": "#d0202a", "burgundy": "#800020", "pink": "#f4a6c0", "hot pink": "#ff1493",
    "lavender": "#c8a2c8", "purple": "#6a2c91", "cream": "#fffdd0",
}


NEUTRALS = {"black", "white", "grey", "charcoal", "navy", "dark blue", "beige", "cream", "camel", "khaki"}


def colour_name(hex_code: str) -> str:
    lab = rgb_to_lab(np.array(hex_to_rgb(hex_code)))
    names = list(COLOUR_NAMES)
    labs = rgb_to_lab(np.array([hex_to_rgb(COLOUR_NAMES[n]) for n in names]))
    return names[int(np.argmin(delta_e(labs, lab)))]


# ---------------------------------------------------------------- image helpers


def load_image(data: bytes, max_side: int = 512) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((max_side, max_side))
    return img


def decode_base64_image(b64: str) -> bytes:
    if "," in b64 and b64.strip().startswith("data:"):
        b64 = b64.split(",", 1)[1]
    return base64.b64decode(b64)


def skin_mask(rgb: np.ndarray) -> np.ndarray:
    """Classic YCrCb skin-colour rule; works across skin tones in reasonable light."""
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cr = (r - y) * 0.713 + 128
    cb = (b - y) * 0.564 + 128
    return (cr >= 135) & (cr <= 180) & (cb >= 80) & (cb <= 135) & (y > 35) & (y < 245)


# ---------------------------------------------------------------- skin analysis


def analyse_skin(data: bytes) -> SkinProfile:
    rgb = np.asarray(load_image(data))
    mask = skin_mask(rgb)
    share = float(mask.mean())
    if share < 0.02:
        raise ValueError(
            "Could not find enough skin in the photo. Use a clear, front-facing photo "
            "in daylight, without filters."
        )
    lab = rgb_to_lab(rgb[mask])
    L, a, b = (float(np.median(lab[:, i])) for i in range(3))
    hue = math.degrees(math.atan2(b, a))  # higher = more yellow (warm), lower = more pink (cool)

    if hue >= 58:
        undertone = "warm"
    elif hue <= 48:
        undertone = "cool"
    else:
        undertone = "neutral"
    depth = "light" if L >= 65 else "medium" if L >= 45 else "deep"

    if undertone == "warm":
        season = "spring" if depth == "light" else "autumn"
    elif undertone == "cool":
        season = "summer" if depth == "light" else "winter"
    else:  # neutral: lean on depth
        season = "summer" if depth == "light" else "autumn" if depth == "medium" else "winter"

    skin_rgb = np.median(rgb[mask], axis=0)
    return SkinProfile(
        undertone=undertone,
        depth=depth,
        season=season,
        skin_hex=rgb_to_hex(skin_rgb),
        hue_angle=round(hue, 1),
        skin_pixel_share=round(share, 3),
        palette=PALETTES[season],
        note=(
            "Estimated from your photo's skin pixels. Lighting changes the result – "
            "a daylight photo without filters works best. Treat this as a guide, not a rule."
        ),
    )


# ---------------------------------------------------------------- garment colour


def _kmeans(points: np.ndarray, k: int = 3, iters: int = 15) -> tuple[np.ndarray, np.ndarray]:
    # Deterministic init: spread over brightness order.
    order = np.argsort(points[:, 0])
    centers = points[order[np.linspace(0, len(points) - 1, k).astype(int)]].copy()
    for _ in range(iters):
        labels = np.argmin(((points[:, None, :] - centers[None]) ** 2).sum(-1), axis=1)
        for j in range(k):
            if np.any(labels == j):
                centers[j] = points[labels == j].mean(axis=0)
    return centers, labels


def dominant_colour(data: bytes) -> str:
    """Main garment colour: ignore the white/grey studio background, then cluster."""
    img = load_image(data, max_side=96)
    w, h = img.size
    # Focus on the centre where the product usually is.
    img = img.crop((int(w * 0.15), int(h * 0.1), int(w * 0.85), int(h * 0.9)))
    rgb = np.asarray(img).reshape(-1, 3).astype(np.float64)
    lab = rgb_to_lab(rgb)
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    background = (lab[:, 0] > 90) & (chroma < 8)
    keep = rgb[~background] if (~background).sum() > 50 else rgb
    centers, labels = _kmeans(keep, k=3)
    counts = np.bincount(labels, minlength=len(centers))
    return rgb_to_hex(centers[int(np.argmax(counts))])


def check_colour(garment_hex: str, season: str, undertone: str = "neutral") -> ColourVerdict:
    g_lab = rgb_to_lab(np.array(hex_to_rgb(garment_hex)))
    palette = PALETTES[season]
    p_labs = rgb_to_lab(np.array([hex_to_rgb(c) for c in palette]))
    dists = delta_e(p_labs, g_lab)
    best_i = int(np.argmin(dists))
    d_own = float(dists[best_i])

    o_labs = rgb_to_lab(np.array([hex_to_rgb(c) for c in PALETTES[OPPOSITE[season]]]))
    d_opp = float(delta_e(o_labs, g_lab).min())

    # Score: close to your palette is good; closer to the opposite palette is a warning.
    score = 100 - d_own * 1.4
    if d_opp + 5 < d_own:
        score -= 15
    name = colour_name(garment_hex)
    chroma = float(np.hypot(g_lab[1], g_lab[2]))
    is_neutral = name in NEUTRALS or chroma < 12
    if is_neutral:
        score = max(score, 45)  # wardrobe neutrals are rarely a bad buy
    score = int(max(0, min(100, round(score))))
    verdict = "great" if score >= 65 else "okay" if score >= 40 else "avoid"

    if is_neutral and verdict == "okay":
        reason = (f"{name.capitalize()} is a neutral – easy to combine, but not your most flattering shade. "
                  "Pair it with a colour from your palette near the face.")
    elif verdict == "great":
        reason = f"{name.capitalize()} is close to your {season} palette and should flatter your {undertone} undertone."
    elif verdict == "okay":
        reason = f"{name.capitalize()} is wearable for a {season} type; it works best away from your face or with an accessory in your palette."
    else:
        reason = f"{name.capitalize()} is far from your {season} palette and may make your skin look tired near the face."

    # Alternatives: palette colours closest in hue family to the garment, excluding the match itself.
    alt_order = [palette[i] for i in np.argsort(dists) if i != best_i][:3]
    return ColourVerdict(
        garment_hex=garment_hex,
        garment_colour_name=name,
        verdict=verdict,
        score=score,
        reason=reason,
        closest_palette_hex=palette[best_i],
        better_alternatives=alt_order if verdict != "great" else [],
    )


def analyse_garment(data: bytes, season: str, undertone: str = "neutral",
                    garment_hex: Optional[str] = None) -> ColourVerdict:
    return check_colour(garment_hex or dominant_colour(data), season, undertone)
