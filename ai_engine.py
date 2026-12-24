import json
import os
import random
import time
import aiohttp

FALLBACK_QUESTIONS = [
    {"q": "أي بروتوكول يُستخدم لتأمين تصفح الويب؟", "options": ["FTP", "HTTPS", "SMTP", "Telnet"], "answer": 1},
    {"q": "ما اسم أكبر صحراء حارة في العالم؟", "options": ["جوبي", "الربع الخالي", "الصحراء الكبرى", "كالاهاري"], "answer": 2},
    {"q": "في أي لعبة شهيرة يظهر شخصية Creeper؟", "options": ["Roblox", "Minecraft", "Valorant", "Apex Legends"], "answer": 1},
    {"q": "ما العنصر الكيميائي الذي رمزه Au؟", "options": ["الفضة", "الألمنيوم", "الذهب", "الأرجون"], "answer": 2},
    {"q": "ما أسرع حيوان بري في العالم؟", "options": ["الأسد", "الفهد", "الغزال", "النمر"], "answer": 1},
]

_CACHE: list[tuple[float, dict]] = []
_CACHE_TTL = 1800.0
_SESSION: aiohttp.ClientSession | None = None


async def _get_session() -> aiohttp.ClientSession:
    global _SESSION
    if _SESSION is None or _SESSION.closed:
        _SESSION = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=7))
    return _SESSION


async def close_ai_session():
    global _SESSION
    if _SESSION is not None and not _SESSION.closed:
        await _SESSION.close()
        _SESSION = None


def _extract_text(data: dict) -> str | None:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return None
    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list) or not parts:
        return None
    text = parts[0].get("text") if isinstance(parts[0], dict) else None
    return text.strip() if isinstance(text, str) else None


async def generate_trivia_ai() -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return random.choice(FALLBACK_QUESTIONS)

    now = time.time()
    fresh = [q for ts, q in _CACHE if now - ts < _CACHE_TTL]
    if fresh and random.random() < 0.35:
        return random.choice(fresh)

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )
    prompt = (
        "أعطني سؤال ألعاب أو ثقافة عامة واحد بالعربية بصيغة JSON فقط بدون Markdown: "
        '{"q":"...","options":["...","...","...","..."],"answer":0}'
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    try:
        session = await _get_session()
        async with session.post(url, json=payload) as resp:
            if resp.status != 200:
                return random.choice(fresh or FALLBACK_QUESTIONS)
            data = await resp.json()
        text = _extract_text(data)
        if not text:
            return random.choice(fresh or FALLBACK_QUESTIONS)
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(text)
        if (
            isinstance(parsed.get("q"), str)
            and isinstance(parsed.get("options"), list)
            and len(parsed["options"]) == 4
            and isinstance(parsed.get("answer"), int)
            and 0 <= parsed["answer"] < 4
        ):
            _CACHE.append((now, parsed))
            if len(_CACHE) > 75:
                del _CACHE[:-75]
            return parsed
    except Exception:
        pass

    return random.choice(fresh or FALLBACK_QUESTIONS)