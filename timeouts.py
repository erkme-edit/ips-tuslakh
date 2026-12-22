"""Backend timeout: удаан ажлыг тусдаа thread-д ажиллуулж, хугацаа хэтэрвэл хүлээхээ болино.

Анхаар: Python-д ажиллаж буй thread-ийг хүчээр зогсоох боломжгүй. Тиймээс хоёр давхар хамгаална:
  1) config.GEMINI_TIMEOUT_MS — Gemini-ийн HTTP хүсэлт өөрөө таслагдана (thread чөлөөлөгдөнө);
  2) run() — хэрэглэгч нийт хэдэн секунд хүлээхийг хязгаарлана.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor

import config

# FastAPI-ийн үндсэн pool-оос тусдаа: Gemini гацсан ч /api/health, хуудас хэвийн ажиллана.
_POOL = ThreadPoolExecutor(max_workers=config.WORKER_THREADS, thread_name_prefix="slow")


class DeadlineExceeded(Exception):
    """Нийт хугацааны хязгаар хэтэрсэн."""


async def run(fn, seconds: float, *args):
    fut = asyncio.get_running_loop().run_in_executor(_POOL, fn, *args)
    try:
        return await asyncio.wait_for(fut, timeout=seconds)
    except asyncio.TimeoutError as e:
        # fn өөрөө TimeoutError шидсэн байж ч болно — аль ч тохиолдолд хугацаа хэтэрсэн гэж үзнэ
        raise DeadlineExceeded(f"{seconds:g} секундэд хариу ирсэнгүй") from e


def is_timeout(e: BaseException) -> bool:
    """httpx/Gemini-ийн timeout-ыг сангийн хувилбараас үл хамааран таньна."""
    seen = 0
    while e is not None and seen < 6:
        if isinstance(e, (DeadlineExceeded, TimeoutError)) or "timeout" in type(e).__name__.lower():
            return True
        if getattr(e, "code", None) in (408, 504):
            return True
        e, seen = e.__cause__ or e.__context__, seen + 1
    return False
