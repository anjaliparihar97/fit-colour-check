import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.colour import (
    analyse_skin,
    check_colour,
    colour_name,
    dominant_colour,
    hex_to_rgb,
    rgb_to_lab,
    skin_mask,
)


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def face_photo(skin_rgb, bg=(60, 90, 140)) -> bytes:
    img = Image.new("RGB", (300, 300), bg)
    ImageDraw.Draw(img).ellipse((60, 40, 240, 260), fill=skin_rgb)
    return png(img)


def test_lab_reference_values():
    assert rgb_to_lab(np.array([255, 255, 255])) == pytest.approx([100, 0, 0], abs=0.1)
    assert rgb_to_lab(np.array([0, 0, 0])) == pytest.approx([0, 0, 0], abs=0.1)


def test_skin_mask_finds_skin_not_blue_background():
    rgb = np.array([[[224, 172, 130], [60, 90, 140]]], dtype=np.uint8)
    assert skin_mask(rgb).tolist() == [[True, False]]


@pytest.mark.parametrize("skin", [(241, 194, 125), (198, 134, 66), (141, 85, 36)])
def test_warm_skin_tones_detected_as_warm(skin):
    p = analyse_skin(face_photo(skin))
    assert p.undertone == "warm"
    assert p.season in {"spring", "autumn"}


def test_cool_pinkish_skin_detected_as_cool():
    p = analyse_skin(face_photo((235, 190, 185)))
    assert p.undertone == "cool"
    assert p.season in {"summer", "winter"}


def test_depth_light_vs_deep():
    assert analyse_skin(face_photo((241, 200, 160))).depth == "light"
    assert analyse_skin(face_photo((110, 70, 40))).depth == "deep"


def test_no_skin_raises_helpful_error():
    with pytest.raises(ValueError, match="skin"):
        analyse_skin(png(Image.new("RGB", (200, 200), (30, 60, 200))))


def test_dominant_colour_ignores_white_background():
    img = Image.new("RGB", (400, 400), (250, 250, 250))
    ImageDraw.Draw(img).rectangle((120, 80, 280, 340), fill=(107, 142, 35))
    hx = dominant_colour(png(img))
    r, g, b = hex_to_rgb(hx)
    assert g > r > b  # olive green, not white
    assert colour_name(hx) == "olive"


def test_olive_great_for_autumn_poor_for_winter():
    autumn = check_colour("#6b8e23", "autumn", "warm")
    winter = check_colour("#6b8e23", "winter", "cool")
    assert autumn.verdict == "great"
    assert autumn.score > winter.score
    assert winter.better_alternatives


def test_verdict_fields_are_consistent():
    v = check_colour("#ff1493", "autumn")
    assert 0 <= v.score <= 100
    assert v.verdict in {"great", "okay", "avoid"}
    assert v.garment_colour_name == "hot pink"
