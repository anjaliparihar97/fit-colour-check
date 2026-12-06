"""End-to-end API tests. Need fastapi + httpx (in requirements-dev.txt)."""

import io

import pytest
from PIL import Image, ImageDraw

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_size_endpoint():
    r = client.post("/api/size/recommend", json={
        "measurements": {"chest": 95, "waist": 83},
        "table": [["Size", "Chest", "Waist"], ["S", "87-92", "75-80"], ["M", "93-98", "81-86"]],
    })
    assert r.status_code == 200
    assert r.json()["recommended"] == "M"


def test_size_endpoint_bad_table_is_422():
    r = client.post("/api/size/recommend", json={
        "measurements": {"chest": 95}, "table": [["Colour", "Price"], ["Red", "10"]],
    })
    assert r.status_code == 422


def test_skin_endpoint():
    img = Image.new("RGB", (300, 300), (60, 90, 140))
    ImageDraw.Draw(img).ellipse((60, 40, 240, 260), fill=(198, 134, 66))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    r = client.post("/api/colour/skin", files={"photo": ("me.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 200
    assert r.json()["undertone"] == "warm"


def test_colour_check_with_base64():
    import base64
    img = Image.new("RGB", (200, 200), (250, 250, 250))
    ImageDraw.Draw(img).rectangle((50, 40, 150, 170), fill=(107, 142, 35))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    r = client.post("/api/colour/check", json={"image_base64": b64, "season": "autumn", "undertone": "warm"})
    assert r.status_code == 200
    assert r.json()["verdict"] == "great"


def test_demo_page_served():
    r = client.get("/demo/")
    assert r.status_code == 200
    assert "size-chart" in r.text
