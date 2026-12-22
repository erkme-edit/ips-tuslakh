"""Тохиргоо: бүх утгыг .env файл болон орчны хувьсагчаас уншина."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Түлхүүрийг зөвхөн .env-ээс уншина. Кодонд хэзээ ч бичихгүй.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# PORT орчны хувьсагч байхгүй бол 3000 ашиглана.
PORT = int(os.getenv("PORT", "3000"))

PUBLIC_DIR = BASE_DIR / "public"

# Gemini загварын нэр (.env-д GEMINI_MODEL=... гэж өөрчилж болно)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# Эрсдэлийн загварын файл (.env-д RISK_MODEL_PATH=... гэж өөрчилж болно)
RISK_MODEL_PATH = Path(os.getenv("RISK_MODEL_PATH", BASE_DIR / "risk_model.joblib"))

# RAG (баримт бичгээс хариулах)
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "docs"
SOURCES_CSV = DATA_DIR / "sources.csv"
CHROMA_DIR = DATA_DIR / "chroma"

# Gemini-ийн нэг хүсэлтийг хамгийн ихдээ хэдэн миллисекунд хүлээх вэ
GEMINI_TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_MS", "30000"))

# Endpoint бүрийн НИЙТ хугацаа, секундээр (timeouts.py). Хэтэрвэл нөөц хариу эсвэл 504 буцаана.
# Вэб хуудас 75 секунд хүлээдэг тул эдгээр нь үүнээс бага байх ёстой.
ANALYZE_TIMEOUT_S = float(os.getenv("ANALYZE_TIMEOUT_S", "35"))
ASK_TIMEOUT_S = float(os.getenv("ASK_TIMEOUT_S", "50"))
LOCAL_TIMEOUT_S = float(os.getenv("LOCAL_TIMEOUT_S", "15"))  # ML, IPS тооцоо, нөөц хариу
WORKER_THREADS = int(os.getenv("WORKER_THREADS", "8"))

# Demo горим: true бол Gemini-г огт дуудахгүй, бэлэн/кэш/түлхүүр үгийн хариулт буцаана
DEMO_MODE = os.getenv("DEMO_MODE", "false").strip().lower() in ("1", "true", "yes", "on")
DEMO_RESPONSES = DATA_DIR / "demo_responses.json"

# Хэрэглэгчийн текстийн дээд урт (тэмдэгт)
MAX_TEXT_CHARS = 2000
