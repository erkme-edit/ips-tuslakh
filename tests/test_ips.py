"""Дэлгэрэнгүй IPS-ийн дүрэм: профайл, хуваарилалт, үнэт цаасны төрөл, хэрэгтэй өгөөж."""
import itertools

import pytest
from fastapi.testclient import TestClient

import demo
import ips
import server

client = TestClient(server.app)
R = {"зорилго": "тест", "хугацаа_жил": 10, "хөрвөх_чадвар": "Бага", "чадвар": "Өндөр", "хүсэл": "Өндөр", "профайл": "Өсөлтийн"}


def plan(r=None, **d):
    return ips.build(ips.PlanRequest(үр_дүн={**R, **(r or {})}, нэмэлт=d))


def item(p, id_):
    return next(i for i in p["үнэт_цаас"] if i["id"] == id_)


def test_every_combination_is_consistent():
    """Бүх хослолд: нийлбэр 100, хүрээ зөв, хэрэгслийн хувь ангиллынхтай тэнцүү, дээшээ өөрчлөхгүй."""
    combos = itertools.product(ips.PROFILES, [None, 0.4, 1, 3, 4, 5, 7, 25], ips.LEVELS, ["Төгрөг", "Ам.доллар"],
                               [[], ["Компанийн бонд"], ["Гадаад хөрөнгө"], ["Компанийн бонд", "Гадаад хөрөнгө"]],
                               ["Байхгүй", "Туршлагатай"])
    for prof, h, liq, cur, ban, exp in combos:
        lv = ips.LEVELS[ips.PROFILES.index(prof)]
        p = plan({"профайл": prof, "чадвар": lv, "хүсэл": lv, "хугацаа_жил": h, "хөрвөх_чадвар": liq},
                 зорилгын_валют=cur, хориг=ban, туршлага=exp, эхний_дүн=10_000_000)
        ctx = (prof, h, liq, cur, ban, exp)
        assert sum(a["хувь"] for a in p["хуваарилалт"]) == 100, ctx
        assert all(a["хүрээ"][0] <= a["хувь"] <= a["хүрээ"][1] for a in p["хуваарилалт"]), ctx
        for a in p["хуваарилалт"]:
            got = sum(i["хувь"] for i in p["үнэт_цаас"] if i["ангилал"] == a["ангилал"])
            assert got == a["хувь"], (ctx, a, got)
        assert all(not i["хувь"] for i in p["үнэт_цаас"] if i["төлөв"] == "Тохиромжгүй"), ctx
        assert ips.PROFILES.index(p["профайл"]["профайл"]) <= ips.PROFILES.index(prof), ctx


def test_short_horizon_has_no_risky_assets():
    p = plan({"хугацаа_жил": 25}, хугацаа_жил=2)  # маягтын хугацаа текстээс давуу
    assert p["профайл"]["профайл"] == "Хамгаалалттай" and p["профайл"]["шалтгаан"]
    assert {a["ангилал"] for a in p["хуваарилалт"]} <= {ips.MNT, ips.GOV, ips.USD}
    assert item(p, "top20")["төлөв"] == "Тохиромжгүй"


@pytest.mark.parametrize("d,expected", [
    ({"өндөр_хүүтэй_өр": True}, "Хамгаалалттай"),
    ({"уналтад": "Бүгдийг зарна"}, "Хамгаалалттай"),
    ({"уналтад": "Хэсгийг зарна"}, "Тэнцвэртэй"),
    ({"хадгаламж": 2_000_000, "сарын_зарлага": 1_000_000}, "Тэнцвэртэй"),
    ({"ажлын_тогтвортой": "Тогтворгүй"}, "Тэнцвэртэй"),
    ({"уналтад": "Нэмж авна"}, "Өсөлтийн"),
])
def test_details_can_only_lower_profile(d, expected):
    assert plan(**d)["профайл"]["профайл"] == expected


def test_details_never_raise_profile():
    p = plan({"профайл": "Хамгаалалттай", "чадвар": "Бага", "хүсэл": "Бага"}, уналтад="Нэмж авна", хугацаа_жил=30)
    assert p["профайл"]["профайл"] == "Хамгаалалттай"


def test_required_return_math():
    assert ips.required_return(100, 100, 0, 1) == 0
    assert ips.required_return(110, 100, 0, 1) == pytest.approx(10, abs=0.01)
    assert ips.required_return(200, 100, 0, 1) == pytest.approx(100, abs=0.01)
    r = ips.required_return(30e6, 4e6, 200e3, 7)
    assert ips.future_value(4e6, 200e3, 84, (1 + r / 100) ** (1 / 12) - 1) == pytest.approx(30e6, rel=1e-6)
    assert ips.required_return(100, 0, 0, 5) is None


def test_suggested_monthly_saving_reaches_goal():
    g = plan(зорилтот_дүн=100e6, эхний_дүн=1e6, сарын_нэмэлт=0, хугацаа_жил=5)["зорилгын_шалгалт"]
    assert g["код"] == "бодит_бус"
    i = (1 + g["лавлах_хүү_татварын_дараа"] / 100) ** (1 / 12) - 1
    assert ips.future_value(1e6, g["хэрэгтэй_сарын_хуримтлал"], 60, i) == pytest.approx(100e6, rel=0.01)


def test_reserve_is_kept_out_of_portfolio():
    p = plan(хадгаламж=10e6, сарын_зарлага=2e6, эхний_дүн=9e6)
    assert p["хөрөнгө_оруулах_дүн"] == 4e6
    assert any("нөөц" in w for w in p["анхааруулга"])


def test_forbidden_never_suitable():
    p = plan(туршлага="Туршлагатай", хугацаа_жил=30)
    assert {item(p, i)["төлөв"] for i in ("crypto", "leveraged")} == {"Тохиромжгүй"}


def test_endpoint_and_demo_examples():
    for ex in demo.examples():
        fields = ips.Details.model_fields
        r = client.post("/ips-plan", json={"үр_дүн": ex["үр_дүн"], "нэмэлт": {k: v for k, v in ex["тоо"].items() if k in fields}})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["профайл"]["профайл"] == ex["үр_дүн"]["профайл"], ex["id"]
        assert len(d["баримт"]) == 8 and all(v for s in d["баримт"] for _, v in s["мөр"])


@pytest.mark.parametrize("bad", [{"хугацаа_жил": -1}, {"эхний_дүн": -5}, {"туршлага": "???"}, {"нас": 5}])
def test_bad_input_rejected(bad):
    assert client.post("/ips-plan", json={"үр_дүн": R, "нэмэлт": bad}).status_code == 422
