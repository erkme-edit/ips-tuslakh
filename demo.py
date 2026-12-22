"""Demo горим: Gemini дуудахгүйгээр бэлэн, кэш эсвэл түлхүүр үгийн хариулт гаргана.

DEMO_MODE=true үед үргэлж, мөн Gemini 429 (хязгаар) өгөх үед автоматаар ашиглагдана.
"""
import csv
import json
import re
import sys

import config

sys.path.insert(0, str(config.BASE_DIR / "eval"))
from run_eval import baseline  # noqa: E402  (түлхүүр үгийн энгийн дүрэм)

NOTE = "Одоогоор жишээ хариулт харуулж байна"
LEVEL_OF = {"Хамгаалалттай": "Бага", "Тэнцвэртэй": "Дунд", "Өсөлтийн": "Өндөр"}


def is_quota_error(e: Exception) -> bool:
    msg = str(e).lower()
    return getattr(e, "code", None) == 429 or "resource_exhausted" in msg or "quota" in msg


def fallback_reason(e: Exception) -> str | None:
    """Түр зуурын Gemini алдаа бол жишээ хариу руу шилжих шалтгааныг буцаана, бусад үед None.

    429 — квот дууссан; хугацаа хэтэрсэн (504 орно); 500/503 — Google-ийн тал ачаалалтай/түр унасан.
    """
    import timeouts
    if is_quota_error(e):
        return "Gemini-ийн хязгаар (429)"
    if timeouts.is_timeout(e):
        return "Gemini хугацаандаа хариу өгсөнгүй (timeout)"  # app.js, server.py «timeout» үгийг хайдаг
    code = getattr(e, "code", None)
    msg = str(e).lower()
    if code in (500, 503) or "unavailable" in msg or "overloaded" in msg or "high demand" in msg:
        return f"Gemini түр ачаалалтай ({code or 503})"
    return None


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").strip())


def _load(path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def examples() -> list[dict]:
    return _load(config.DEMO_RESPONSES).get("examples", [])


def _from_examples(text: str):
    for ex in examples():
        if _norm(ex["текст"]) == _norm(text):
            return ex["үр_дүн"], "жишээ профайл"
    return None


def _from_llm_cache(text: str):
    """eval/llm_cache.json нь профайлын ID-аар хадгалагддаг — profiles.csv-ээс текстээр ID олно."""
    cache = _load(config.BASE_DIR / "eval" / "llm_cache.json")
    csv_path = next((p for p in [config.BASE_DIR / "eval" / "profiles.csv", config.BASE_DIR / "profiles.csv"]
                     if p.exists()), None)
    if not cache or not csv_path:
        return None
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if _norm(r.get("Хэрэглэгчийн бичсэн текст", "")) == _norm(text) and r.get("ID", "").strip() in cache:
                return cache[r["ID"].strip()]["үр_дүн"], "өмнө хадгалсан Gemini хариу"
    return None


def _from_keywords(text: str) -> tuple[dict, str]:
    profile, conflict = baseline(text)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*жил", text)
    years = float(m.group(1).replace(",", ".")) if m else None
    liquidity = ("Дунд" if years is None else "Өндөр" if years <= 3 else "Дунд" if years <= 7 else "Бага")
    level = LEVEL_OF[profile]
    first = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0][:160]
    return {
        "зорилго": first, "хугацаа_жил": years, "хөрвөх_чадвар": liquidity,
        "чадвар": level, "хүсэл": level, "профайл": profile, "зөрчил": conflict,
        "зөрчлийн_тайлбар": ("Түлхүүр үгээр: богино хугацаа/эрсдэлтэй нөхцөл ба өндөр өгөөжийн хүсэл "
                             "зэрэг байна." if conflict else None),
        "тусгай_хязгаарлалт": None,
    }, "түлхүүр үгийн энгийн дүрэм"


def analyze(text: str, reason: str) -> dict:
    import extract
    clean, removed = extract.redact(text)
    res, source = _from_examples(text) or _from_llm_cache(text) or _from_keywords(clean)
    return {"үр_дүн": res, "нуусан_мэдээлэл": removed,
            "demo": True, "demo_тэмдэглэл": NOTE, "demo_эх": source, "demo_шалтгаан": reason}


# ---------- /ask ----------
import math  # noqa: E402
from functools import lru_cache  # noqa: E402

STOP = {"вэ", "бэ", "юу", "яаж", "ямар", "хэд", "хэдэн", "гэж", "гэдэг", "нь", "ба", "болон", "эсэх",
        "уу", "үү", "юм", "энэ", "тэр", "аль", "бол", "байна", "байх", "хэрхэн", "одоо", "ямар", "вэ?"}


def _tokens(text: str) -> list[str]:
    """Монгол үгийн нөхцөл олон тул эхний 5 үсгээр нь харьцуулна."""
    return [w[:5] for w in re.findall(r"[а-яёөүa-z0-9]+", text.lower()) if len(w) >= 3 and w not in STOP]


@lru_cache(maxsize=2)
def _corpus(n: int):
    import rag
    data = rag.collection().get(include=["documents", "metadatas"])
    sets = [set(_tokens(d)) for d in data["documents"]]
    df = {}
    for st in sets:
        for t in st:
            df[t] = df.get(t, 0) + 1
    idf = {t: math.log((len(sets) + 1) / (c + 0.5)) for t, c in df.items()}
    return data["documents"], data["metadatas"], sets, idf


FOUND_MIN = 0.7   # түлхүүр үг: асуултын ховор үгсийн 70%+ нэг хэсэгт байх ёстой


def ask(question: str, reason: str, offline: bool = False) -> dict:
    import extract
    import rag
    q, _ = extract.redact(question)
    base = {"demo": True, "demo_тэмдэглэл": NOTE, "demo_шалтгаан": reason}

    # 1) Embedding хайлт — бодит горимтой ЯГ ИЖИЛ босго (rag.SIM_MIN). LLM дуудахгүй.
    # offline=True (Gemini гацсан): сүлжээнд дахин гарахгүй, шууд түлхүүр үгээр хайна.
    try:
        if offline:
            raise TimeoutError("offline")
        col, n, e_docs, e_metas, e_dists = rag.search(q, 2, attempts=1)
        if not e_dists or rag.similarity(e_dists[0]) < rag.SIM_MIN:
            return rag.not_found(n, e_metas, e_dists) | base | {"demo_эх": "embedding хайлт (босгоос доош)"}
        emb_ok = True
    except Exception:
        col = rag.collection()
        n = col.count()
        emb_ok = False

    saved = _load(config.DEMO_RESPONSES).get("ask", {}).get(_norm(q))
    if saved:
        return saved | base | {"demo_эх": "бэлэн хариулт"}

    try:  # бодит ажиллуулалтын кэш (eval/rag_eval.py)
        from rag_eval import key
        hit = _load(config.BASE_DIR / "eval" / "rag_cache.json").get(key(q, n))
        if hit:
            return hit | base | {"demo_эх": "өмнө хадгалсан Gemini хариу"}
    except Exception:
        pass

    not_found = {"хариулт": rag.NOT_FOUND, "олдсон": False, "эх_сурвалж": [], "иш_татсан_файл": [],
                 "хайлтын_хэсгүүд": []} | base
    if not n:
        return not_found | {"demo_эх": "индекс хоосон"}
    docs, metas, sets, idf = _corpus(n)
    qs = {t for t in _tokens(q) if t in idf}

    if emb_ok:
        best = [(round(rag.similarity(d), 3), doc, m) for d, doc, m in zip(e_dists, e_docs, e_metas)
                if rag.similarity(d) >= rag.SIM_MIN]
        how = "эх сурвалжаас утгаараа хамгийн ойр хэсэг"
        src = "embedding хайлт"
    else:
        # 2) Сүлжээ/хязгаар саад болвол: түлхүүр үгээр (ховор үг илүү жинтэй)
        unseen = math.log((len(sets) + 1) / 0.5)
        total = sum(idf.get(t, unseen) for t in set(_tokens(q))) or 1
        scored = sorted(((sum(idf[t] for t in qs & st) / total, i) for i, st in enumerate(sets)), reverse=True)
        best = [(round(sc, 3), docs[i], metas[i]) for sc, i in scored[:2] if sc >= FOUND_MIN]
        how = "эх сурвалжаас асуулттай хамгийн их давхцсан хэсэг"
        src = "түлхүүр үгийн хайлт"
    if not best:
        return not_found | {"demo_эх": src}

    def excerpt(doc: str) -> str:
        words = doc.split()
        hits = [1 if w.lower()[:5] in qs else 0 for w in words]
        win = 60
        start = max(range(max(1, len(words) - win + 1)), key=lambda k: sum(hits[k:k + win]))
        return ("… " if start else "") + " ".join(words[start:start + win]) + " …"

    sources = list(dict.fromkeys(rag.cite(m) for _, _, m in best))
    body = f"Хиймэл оюунаар хариулт бичээгүй — {how}:\n\n«{excerpt(best[0][1])}»"
    return {"хариулт": body + "\n\nЭх сурвалж: " + "; ".join(sources), "олдсон": True,
            "эх_сурвалж": sources, "иш_татсан_файл": list(dict.fromkeys(m["file"] for _, _, m in best)),
            "хайлтын_хэсгүүд": [{"дугаар": k, "файл": m["file"], "эх": rag.cite(m), "оноо": round(sc, 3)}
                                 for k, (sc, _, m) in enumerate(best, 1)],
            "индекс": rag.index_status(n)} | base | {"demo_эх": src}
