"""3 жишээ текстээр /analyze-ийг туршина. Ажиллуулах: .venv/bin/python test_examples.py"""
import json

from fastapi.testclient import TestClient

import extract
from server import app

EXAMPLES = [
    "3 жилийн дараа байр авахын урьдчилгаа цуглуулна. Сард 500 мянга хадгална. "
    "Мөнгөө алдахаас их айдаг. Утас 99112233, регистр УБ90010112.",
    "Би 28 настай, 20 жилийн дараа тэтгэвэртээ гарахдаа хангалттай мөнгөтэй болмоор байна. "
    "Цалин тогтвортой, өр байхгүй. Зах зээл унахад сандрахгүй, урт хугацаанд өсөлт хүсэж байна. "
    "Тамхи, архины компанид хөрөнгө оруулахгүй. Холбогдох: +976 8811-2233.",
    "1 жилийн дараа хүүхдийн сургалтын төлбөр 15 сая төлнө. Гэхдээ хувьцаанд оруулаад хурдан "
    "2 дахин өсгөмөөр байна. Ажил маань тогтворгүй. 50000000 төгрөгийн хадгаламжтай.",
]

print("=== 1. Нууцлах шалгалт (Gemini руу юу явах вэ) ===")
for t in EXAMPLES:
    clean, n = extract.redact(t)
    print(f"[{n} нуусан] {clean}\n")

print("=== 2. /analyze дуудлага ===")
client = TestClient(app)
for i, t in enumerate(EXAMPLES, 1):
    r = client.post("/analyze", json={"text": t})
    print(f"--- Жишээ {i} (HTTP {r.status_code}) ---")
    print(json.dumps(r.json(), ensure_ascii=False, indent=2))
