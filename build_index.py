"""data/docs/ доторх PDF-үүдийг хэсэглэж, embedding үүсгээд Chroma-д хадгална.

Ажиллуулах:  .venv/bin/python build_index.py            # шинэ/өөрчлөгдсөн хэсгийг нэмнэ
             .venv/bin/python build_index.py --rebuild  # индексийг бүрэн шинээр
Аль хэдийн индексжсэн хэсгийг дахин embedding хийхгүй (тасарвал үргэлжлүүлж болно).
"""
import argparse
import csv
import hashlib
import sys
import time

from pypdf import PdfReader

import config
import rag

sys.path.insert(0, str(config.BASE_DIR / "eval"))
from run_eval import daily_reset_text, is_daily_quota, is_quota_error, quota_summary  # noqa: E402

CHUNK_WORDS, OVERLAP = 500, 100   # ~500 үг, 100 үг давхцана
BATCH = 10                        # нэг дуудлагад хэдэн хэсэг (минутад 30k токены хязгаар)
MINUTE_WAIT, MAX_WAITS = 65, 10   # минутын хязгаар/timeout дээр хүлээх сек, дараалсан дээд тоо
STATUS_PATH = config.DATA_DIR / "index_status.json"


def write_status(items, col):
    """Индекс бүрэн эсэхийг rag.py мэдэхийн тулд нийт/хадгалсан хэсгийн тоог бичнэ."""
    import json
    stored = set(col.get(ids=[i for i, _, _ in items], include=[])["ids"]) if items else set()
    per_file = {}
    for cid, _, m in items:
        f = per_file.setdefault(m["file"], {"нийт": 0, "хадгалсан": 0})
        f["нийт"] += 1
        f["хадгалсан"] += cid in stored
    STATUS_PATH.write_text(json.dumps(
        {"нийт": len(items), "хадгалсан": len(stored), "файлууд": per_file},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return len(stored)


def load_sources() -> dict:
    """sources.csv: .pdf-ээр төгссөн утгатай баганыг файлын нэр гэж үзэж, бусдыг эх сурвалж болгоно."""
    if not config.SOURCES_CSV.exists():
        print(f"⚠️  {config.SOURCES_CSV.name} олдсонгүй — эх сурвалжийн мэдээлэлгүй үргэлжилнэ.")
        return {}
    with open(config.SOURCES_CSV, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return {}
    file_col = next((c for c in rows[0] if any(str(r[c]).strip().lower().endswith(".pdf") for r in rows)), None)
    if not file_col:
        print(f"⚠️  sources.csv-д .pdf файлын нэртэй багана олдсонгүй. Баганууд: {list(rows[0])}")
        return {}
    title_col = next((c for c in rows[0] if c.strip().lower() in ("гарчиг", "title", "нэр")), None)
    out = {}
    for r in rows:
        if title_col and str(r[title_col]).strip():
            out[r[file_col].strip()] = str(r[title_col]).strip()  # иш татахад гарчиг хангалттай
        else:
            other = [str(v).strip() for c, v in r.items() if c != file_col and v and str(v).strip()]
            out[r[file_col].strip()] = " · ".join(other)
    return out


def read_pdf(path) -> list[tuple[int, str]]:
    """[(хуудасны дугаар, үг), ...] — үг бүр өөрийн хуудсыг санана."""
    words = []
    for pno, page in enumerate(PdfReader(path).pages, 1):
        words += [(pno, w) for w in (page.extract_text() or "").split()]
    return words


def chunk(words):
    step = CHUNK_WORDS - OVERLAP
    for start in range(0, max(len(words) - OVERLAP, 1), step):
        part = words[start:start + CHUNK_WORDS]
        if part:
            yield part[0][0], part[-1][0], " ".join(w for _, w in part)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--check", action="store_true", help="embedding хийхгүй, юу үлдсэнийг л харуулна")
    ap.add_argument("--sleep", type=float, default=1.0, help="embedding дуудлага хоорондын хүлээлт")
    a = ap.parse_args()

    pdfs = sorted(config.DOCS_DIR.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"{config.DOCS_DIR} дотор PDF алга.")
    sources = load_sources()

    if a.rebuild and config.CHROMA_DIR.exists():
        import chromadb
        chromadb.PersistentClient(path=str(config.CHROMA_DIR)).delete_collection(rag.COLLECTION)
    col = rag.collection()

    items, empty = [], []
    for pdf in pdfs:
        words = read_pdf(pdf)
        if not words:
            empty.append(pdf.name)
            continue
        n = 0
        for p1, p2, text in chunk(words):
            cid = hashlib.sha256(f"{pdf.name}|{p1}|{text}".encode()).hexdigest()[:20]
            items.append((cid, text, {"file": pdf.name, "page_start": p1, "page_end": p2,
                                      "source": sources.get(pdf.name, "")}))
            n += 1
        print(f"{pdf.name}: {len(words)} үг → {n} хэсэг"
              f"{'' if pdf.name in sources or not sources else '  (sources.csv-д алга)'}")

    have = set(col.get(ids=[i for i, _, _ in items])["ids"]) if items else set()
    todo = [it for it in items if it[0] not in have]
    print(f"\nНийт {len(items)} хэсэг, үүнээс {len(have)} нь индекст аль хэдийн байна, {len(todo)}-г нэмнэ.")
    write_status(items, col)
    if a.check:
        left = {}
        for _, _, m in todo:
            left[m["file"]] = left.get(m["file"], 0) + 1
        for f, n in left.items():
            print(f"  үлдсэн: {f} — {n} хэсэг")
        return

    for b in range(0, len(todo), BATCH):
        batch = todo[b:b + BATCH]
        if b:
            time.sleep(a.sleep)
        for wait_no in range(MAX_WAITS + 1):
            try:
                vecs = rag.embed([t for _, t, _ in batch], "RETRIEVAL_DOCUMENT", attempts=1)
                break
            except Exception as e:
                msg = str(e)
                if is_quota_error(e) and is_daily_quota(msg):  # өдрийн хязгаар: хүлээхгүй
                    write_status(items, col)
                    sys.exit(f"\n⛔ {daily_reset_text(msg)}. ({b}/{len(todo)} дээр зогслоо)\n"
                             f"   [{quota_summary(msg)}]")
                per_minute = is_quota_error(e) and "PerMinute" in msg
                timed_out = "timeout" in type(e).__name__.lower() or "timed out" in msg.lower()
                if (per_minute or timed_out) and wait_no < MAX_WAITS:
                    why = "минутын хязгаар" if per_minute else "хариу ирсэнгүй (timeout)"
                    print(f"  … {why}, {MINUTE_WAIT} сек хүлээж байна", flush=True)
                    time.sleep(MINUTE_WAIT)
                    continue
                write_status(items, col)
                why = quota_summary(msg) if is_quota_error(e) else f"{type(e).__name__}: {msg[:300]}"
                sys.exit(f"\n⛔ Embedding зогслоо ({b}/{len(todo)}): {why}\n"
                         "   Дахин ажиллуулахад хадгалагдсан хэсгүүдийг алгасаад үргэлжилнэ.")
        col.upsert(ids=[i for i, _, _ in batch], documents=[t for _, t, _ in batch],
                   metadatas=[m for _, _, m in batch], embeddings=vecs)
        print(f"  {min(b + BATCH, len(todo))}/{len(todo)} хадгалагдлаа", flush=True)

    write_status(items, col)
    print(f"\n✅ Индекст нийт {col.count()} хэсэг байна ({config.CHROMA_DIR}).")
    if empty:
        print(f"⚠️  Текст уншигдаагүй (скан зураг байж магадгүй, OCR хэрэгтэй): {', '.join(empty)}")
    missing = [p.name for p in pdfs if sources and p.name not in sources]
    if missing:
        print(f"⚠️  sources.csv-д бүртгэлгүй PDF: {', '.join(missing)}")


if __name__ == "__main__":
    main()
