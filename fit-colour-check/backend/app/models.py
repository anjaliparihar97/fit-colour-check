"""Request and response models (Pydantic) shared by the API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

FitPreference = Literal["slim", "regular", "loose"]
GarmentType = Literal["top", "bottom", "dress", "outerwear"]
Unit = Literal["cm", "in"]

MEASUREMENT_KEYS = ("chest", "waist", "hips", "shoulder", "length", "sleeve", "inseam")


class Measurements(BaseModel):
    """The shopper's own body measurements, always in centimetres."""

    chest: Optional[float] = Field(None, gt=40, lt=200)
    waist: Optional[float] = Field(None, gt=40, lt=200)
    hips: Optional[float] = Field(None, gt=40, lt=200)
    shoulder: Optional[float] = Field(None, gt=20, lt=80)
    length: Optional[float] = Field(None, gt=30, lt=200)
    sleeve: Optional[float] = Field(None, gt=30, lt=120)
    inseam: Optional[float] = Field(None, gt=40, lt=120)

    @model_validator(mode="after")
    def at_least_one(self) -> "Measurements":
        if not any(getattr(self, k) is not None for k in MEASUREMENT_KEYS):
            raise ValueError("Provide at least one measurement (e.g. chest or waist).")
        return self

    def as_dict(self) -> dict[str, float]:
        return {k: getattr(self, k) for k in MEASUREMENT_KEYS if getattr(self, k) is not None}


class SizeRow(BaseModel):
    size: str
    # measurement name -> (min, max) in cm
    ranges: dict[str, tuple[float, float]]


class SizeChart(BaseModel):
    rows: list[SizeRow]
    unit_detected: Unit = "cm"
    source: Literal["table", "chart"] = "chart"

    @field_validator("rows")
    @classmethod
    def not_empty(cls, v: list[SizeRow]) -> list[SizeRow]:
        if not v:
            raise ValueError("Size chart has no rows.")
        return v


class SizeRequest(BaseModel):
    measurements: Measurements
    fit_preference: FitPreference = "regular"
    garment_type: GarmentType = "top"
    # Either a raw HTML table (list of rows of cell strings) or a structured chart.
    table: Optional[list[list[str]]] = None
    chart: Optional[SizeChart] = None

    @model_validator(mode="after")
    def table_or_chart(self) -> "SizeRequest":
        if self.table is None and self.chart is None:
            raise ValueError("Send either 'table' (raw cells) or 'chart'.")
        return self


class MeasurementCheck(BaseModel):
    name: str
    yours_cm: float
    range_cm: tuple[float, float]
    status: Literal["fits", "tight", "loose", "short", "long"]
    difference_cm: float
    note: str


class SizeOption(BaseModel):
    size: str
    score: float
    checks: list[MeasurementCheck]


class SizeRecommendation(BaseModel):
    recommended: str
    confidence: Literal["high", "medium", "low"]
    summary: str
    best: SizeOption
    alternative: Optional[SizeOption] = None
    compared_measurements: list[str]
    chart: SizeChart


class SkinProfile(BaseModel):
    undertone: Literal["warm", "cool", "neutral"]
    depth: Literal["light", "medium", "deep"]
    season: Literal["spring", "summer", "autumn", "winter"]
    skin_hex: str
    hue_angle: float
    skin_pixel_share: float
    palette: list[str]
    note: str


class ColourCheckRequest(BaseModel):
    image_url: Optional[str] = None
    image_base64: Optional[str] = None
    season: Literal["spring", "summer", "autumn", "winter"]
    undertone: Literal["warm", "cool", "neutral"] = "neutral"

    @model_validator(mode="after")
    def need_image(self) -> "ColourCheckRequest":
        if not self.image_url and not self.image_base64:
            raise ValueError("Send 'image_url' or 'image_base64' of the product.")
        return self


class ColourVerdict(BaseModel):
    garment_hex: str
    garment_colour_name: str
    verdict: Literal["great", "okay", "avoid"]
    score: int = Field(ge=0, le=100)
    reason: str
    closest_palette_hex: str
    better_alternatives: list[str]
