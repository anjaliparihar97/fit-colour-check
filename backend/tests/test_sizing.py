import pytest

from app.models import Measurements, SizeRequest
from app.sizing import canonical_measurement, parse_range, parse_table, recommend

TSHIRT_TABLE = [
    ["Size", "Chest (cm)", "Waist (cm)", "Shoulder (cm)", "Length (cm)"],
    ["S", "87-92", "75-80", "42-44", "68-70"],
    ["M", "93-98", "81-86", "44-46", "70-72"],
    ["L", "99-104", "87-92", "46-48", "72-74"],
]

JEANS_TABLE_DE = [
    ["Größe", "34", "36", "38", "40"],
    ["Bundweite", "64-67", "68-71", "72-75", "76-79"],
    ["Hüftumfang", "89-92", "93-96", "97-100", "101-104"],
    ["Innenbeinlänge", "78", "79", "80", "81"],
]


@pytest.mark.parametrize(
    "header,key",
    [("Chest (cm)", "chest"), ("Brustumfang", "chest"), ("Bundweite", "waist"),
     ("Hüftumfang", "hips"), ("Innenbeinlänge", "inseam"), ("Ärmellänge", "sleeve"),
     ("Length", "length"), ("Size", None)],
)
def test_header_synonyms(header, key):
    assert canonical_measurement(header) == key


def test_parse_range_variants():
    assert parse_range("96-100") == (96, 100)
    assert parse_range("96 – 100") == (96, 100)
    assert parse_range("96,5 bis 100") == (96.5, 100)
    assert parse_range("98") == (97, 99)
    assert parse_range("38-40", unit="in") == pytest.approx((96.52, 101.6))
    assert parse_range("") is None


def test_parse_table_rows_layout():
    chart = parse_table(TSHIRT_TABLE)
    assert [r.size for r in chart.rows] == ["S", "M", "L"]
    assert chart.rows[1].ranges["chest"] == (93, 98)


def test_parse_table_columns_layout_german():
    chart = parse_table(JEANS_TABLE_DE)
    assert [r.size for r in chart.rows] == ["34", "36", "38", "40"]
    assert chart.rows[2].ranges["waist"] == (72, 75)
    assert chart.rows[2].ranges["inseam"] == (79, 81)


def test_parse_table_inches_converted():
    chart = parse_table([["Size", "Chest (inches)"], ["M", "38-40"]])
    assert chart.unit_detected == "in"
    assert chart.rows[0].ranges["chest"][0] == pytest.approx(96.52)


def test_unrecognised_table_raises():
    with pytest.raises(ValueError):
        parse_table([["Colour", "Price"], ["Red", "10"]])


def _req(table, garment="top", pref="regular", **m):
    return SizeRequest(measurements=Measurements(**m), table=table, garment_type=garment, fit_preference=pref)


def test_recommend_perfect_fit_is_high_confidence():
    r = recommend(_req(TSHIRT_TABLE, chest=95, waist=83, shoulder=45))
    assert r.recommended == "M"
    assert r.confidence == "high"
    assert all(c.status == "fits" for c in r.best.checks)


def test_recommend_between_sizes_explains_tightness():
    r = recommend(_req(TSHIRT_TABLE, chest=99.5, waist=86, shoulder=46))
    assert r.recommended in {"M", "L"}
    assert r.alternative is not None
    assert any("cm" in c.note for c in r.best.checks)


def test_loose_preference_can_size_up():
    regular = recommend(_req(TSHIRT_TABLE, chest=97.5))
    loose = recommend(_req(TSHIRT_TABLE, pref="loose", chest=97.5))
    assert regular.recommended == "M"
    assert loose.recommended == "L"


def test_recommend_bottoms_from_german_table():
    r = recommend(_req(JEANS_TABLE_DE, garment="bottom", waist=73, hips=98, inseam=80))
    assert r.recommended == "38"
    assert r.compared_measurements == ["hips", "inseam", "waist"]


def test_no_overlap_measurements_raises():
    with pytest.raises(ValueError):
        recommend(_req(JEANS_TABLE_DE, garment="bottom", chest=95))


def test_measurements_require_one_value():
    with pytest.raises(ValueError):
        Measurements()
