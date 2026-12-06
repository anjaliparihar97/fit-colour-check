"""Size chart parsing and explainable size recommendation.

Most shop size charts list *body* measurements per size (e.g. "M: chest 96-100 cm").
We compare the shopper's body measurements with each size's range, score how far
outside the range they are, and explain every measurement in plain words.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

from .models import (
    MeasurementCheck,
    SizeChart,
    SizeOption,
    SizeRecommendation,
    SizeRequest,
    SizeRow,
)

INCH = 2.54

# Header synonyms (English + German + a few common shop spellings) -> canonical key
SYNONYMS: dict[str, tuple[str, ...]] = {
    "chest": ("chest", "bust", "brust", "brustumfang", "oberweite", "poitrine"),
    "waist": ("waist", "taille", "bund", "bundweite", "taillenumfang"),
    "hips": ("hip", "hips", "hüfte", "huefte", "hüftumfang", "gesäß", "seat"),
    "shoulder": ("shoulder", "schulter", "schulterbreite"),
    "sleeve": ("sleeve", "arm", "ärmel", "aermel", "armlänge", "ärmellänge"),
    "inseam": ("inseam", "innenbein", "innenbeinlänge", "schrittlänge", "leg"),
    "length": ("length", "länge", "laenge", "körpergröße", "height", "größe in cm"),
}

SIZE_TOKEN = re.compile(
    r"^(xxs|xs|s|m|l|xl|xxl|xxxl|[2-6]xl|\d{2,3}|\d{1,2}/\d{1,2}|w\d{2}(\s*l\d{2})?|one size)$",
    re.IGNORECASE,
)
NUMBER = r"(\d+(?:[.,]\d+)?)"
RANGE = re.compile(NUMBER + r"\s*(?:-|–|—|bis|to)\s*" + NUMBER, re.IGNORECASE)
SINGLE = re.compile(NUMBER)

# How much each measurement matters, by garment type.
WEIGHTS: dict[str, dict[str, float]] = {
    "top": {"chest": 1.0, "shoulder": 0.8, "waist": 0.5, "length": 0.4, "sleeve": 0.4},
    "outerwear": {"chest": 1.0, "shoulder": 1.0, "sleeve": 0.6, "length": 0.4, "waist": 0.3},
    "bottom": {"waist": 1.0, "hips": 1.0, "inseam": 0.7, "length": 0.4},
    "dress": {"chest": 1.0, "waist": 1.0, "hips": 0.8, "length": 0.5},
}

CIRCUMFERENCES = {"chest", "waist", "hips"}
# Fit preference shifts where we want you inside the range (cm, circumferences only).
PREFERENCE_SHIFT = {"slim": -2.0, "regular": 0.0, "loose": 3.0}


def canonical_measurement(header: str) -> Optional[str]:
    h = header.strip().lower()
    h = re.sub(r"\(.*?\)|\bin\b|\bcm\b|inch(es)?|[:*]", " ", h).strip()
    for key, words in SYNONYMS.items():
        if any(w in h for w in words):
            return key
    return None


def detect_unit(cells: Iterable[str]) -> str:
    text = " ".join(cells).lower()
    if re.search(r"\binch|\bin\b|\"|zoll", text) and "cm" not in text:
        return "in"
    return "cm"


def parse_range(value: str, unit: str = "cm") -> Optional[tuple[float, float]]:
    """'96-100' -> (96, 100); '98' -> (97, 99) i.e. ±1 cm; inches converted to cm."""
    v = value.strip()
    if not v:
        return None
    factor = INCH if unit == "in" else 1.0
    m = RANGE.search(v)
    if m:
        lo, hi = (float(x.replace(",", ".")) * factor for x in m.groups())
        return (min(lo, hi), max(lo, hi))
    m = SINGLE.search(v)
    if m:
        x = float(m.group(1).replace(",", ".")) * factor
        return (x - 1.0, x + 1.0)
    return None


def _looks_like_size(cell: str) -> bool:
    return bool(SIZE_TOKEN.match(cell.strip()))


def parse_table(table: list[list[str]]) -> SizeChart:
    """Turn raw table cells from a shop page into a structured size chart.

    Handles both layouts:
      rows = sizes      | Size | Chest | Waist |      (header row of measurements)
      columns = sizes   | Size | S | M | L |          (header row of sizes)
    """
    rows = [[c.strip() for c in r] for r in table if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("Table is too small to be a size chart.")

    unit = detect_unit(c for r in rows for c in r)
    header = rows[0]
    header_measures = [canonical_measurement(h) for h in header[1:]]
    first_col_sizes = sum(_looks_like_size(r[0]) for r in rows[1:])
    first_col_measures = [canonical_measurement(r[0]) for r in rows[1:]]

    size_rows: list[SizeRow] = []
    if any(header_measures) and first_col_sizes >= max(1, (len(rows) - 1) // 2):
        # Layout A: one row per size
        for r in rows[1:]:
            ranges = {}
            for key, cell in zip(header_measures, r[1:]):
                if key and key not in ranges:
                    rng = parse_range(cell, unit)
                    if rng:
                        ranges[key] = rng
            if ranges:
                size_rows.append(SizeRow(size=r[0].upper(), ranges=ranges))
    elif any(first_col_measures):
        # Layout B: one column per size
        sizes = header[1:]
        for i, size in enumerate(sizes, start=1):
            ranges = {}
            for key, r in zip(first_col_measures, rows[1:]):
                if key and key not in ranges and i < len(r):
                    rng = parse_range(r[i], unit)
                    if rng:
                        ranges[key] = rng
            if ranges and size.strip():
                size_rows.append(SizeRow(size=size.strip().upper(), ranges=ranges))
    else:
        raise ValueError("Could not recognise measurement names (chest, waist, hips...) in the table.")

    if not size_rows:
        raise ValueError("No usable size rows found in the table.")
    return SizeChart(rows=size_rows, unit_detected=unit, source="table")


def _check(name: str, yours: float, rng: tuple[float, float], shift: float) -> MeasurementCheck:
    lo, hi = rng
    target = yours + (shift if name in CIRCUMFERENCES else 0.0)
    if lo <= target <= hi:
        diff, status = 0.0, "fits"
        note = f"Your {name} ({yours:.0f} cm) is within {lo:.0f}–{hi:.0f} cm."
    elif target > hi:
        diff = round(target - hi, 1)
        status = "tight" if name in CIRCUMFERENCES or name == "shoulder" else "short"
        word = "may feel tight" if status == "tight" else "may be short"
        note = f"Your {name} ({yours:.0f} cm) is {diff:.0f} cm above the {lo:.0f}–{hi:.0f} cm range – {word}."
    else:
        diff = round(lo - target, 1)
        status = "loose" if name in CIRCUMFERENCES or name == "shoulder" else "long"
        word = "may feel loose" if status == "loose" else "may be long"
        note = f"Your {name} ({yours:.0f} cm) is {diff:.0f} cm below the {lo:.0f}–{hi:.0f} cm range – {word}."
    return MeasurementCheck(
        name=name, yours_cm=yours, range_cm=(lo, hi), status=status, difference_cm=diff, note=note
    )


def recommend(req: SizeRequest) -> SizeRecommendation:
    chart = req.chart or parse_table(req.table or [])
    mine = req.measurements.as_dict()
    weights = WEIGHTS[req.garment_type]
    shift = PREFERENCE_SHIFT[req.fit_preference]

    options: list[SizeOption] = []
    for row in chart.rows:
        checks, score = [], 0.0
        for name, yours in mine.items():
            if name in row.ranges and name in weights:
                c = _check(name, yours, row.ranges[name], shift)
                checks.append(c)
                # Being too small is worse than being too big -> penalise tightness more.
                penalty = c.difference_cm * (1.3 if c.status in ("tight", "short") else 1.0)
                score += weights[name] * penalty
        if checks:
            options.append(SizeOption(size=row.size, score=round(score, 2), checks=checks))

    if not options:
        raise ValueError(
            "None of your saved measurements appear in this size chart. "
            f"Chart has: {sorted({k for r in chart.rows for k in r.ranges})}."
        )

    options.sort(key=lambda o: o.score)
    best = options[0]
    alternative = options[1] if len(options) > 1 else None
    max_diff = max(c.difference_cm for c in best.checks)
    confidence = "high" if max_diff == 0 else "medium" if max_diff <= 3 else "low"

    problems = [c for c in best.checks if c.status != "fits"]
    if not problems:
        summary = f"Size {best.size}: all compared measurements fit."
    else:
        summary = f"Size {best.size} is the closest fit, but " + "; ".join(
            f"{c.name} {c.status} by {c.difference_cm:.0f} cm" for c in problems
        ) + "."
    if alternative and alternative.score - best.score < 1.5:
        summary += f" {alternative.size} is a close second – check the brand's fit notes."

    return SizeRecommendation(
        recommended=best.size,
        confidence=confidence,
        summary=summary,
        best=best,
        alternative=alternative,
        compared_measurements=sorted({c.name for c in best.checks}),
        chart=chart,
    )
