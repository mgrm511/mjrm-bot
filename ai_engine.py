import json
import os
import random
import aiohttp

FALLBACK_QUESTIONS = [
    {
        "q": "أي بروتوكول يُستخدم لتأمين تصفح الويب؟",
        "options": ["FTP", "HTTPS", "SMTP", "Telnet"],
        "answer": 1,
    },
    {
        "q": "ما اسم أكبر صحراء حارة في العالم؟",
        "options": ["جوبي", "الربع الخالي", "الصحراء الكبرى", "كالاهاري"],
        "answer": 2,
    },
    {
        "q": "في أي لعبة شهيرة يظهر شخصية Creeper؟",
        "options": ["Roblox", "Minecraft", "Valorant", "Apex Legends"],
        "answer": 1,
    },
]


async def generate_trivia_ai() -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return random.choice(FALLBACK_QUESTIONS)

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
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    return random.choice(FALLBACK_QUESTIONS)
                data = await resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(text)
        if (
            isinstance(parsed.get("q"), str)
            and isinstance(parsed.get("options"), list)
            and len(parsed["options"]) == 4
            and isinstance(parsed.get("answer"), int)
            and 0 <= parsed["answer"] < 4
        ):
            return parsed
    except Exception:
        pass

    return random.choice(FALLBACK_QUESTIONS)