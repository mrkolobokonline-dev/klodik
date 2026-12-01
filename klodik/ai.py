"""Слой ИИ (раздел 4): один интерфейс, провайдеры взаимозаменяемы.
- Gemini (бесплатный API, ключ владельца в %APPDATA%\\Klodik\\.env) — для сложного: план, код, разбор ошибок, пересказ.
  Только обычный текст запроса: скриншоты, буфер, файлы, память и журнал в облако не уходят.
  Считаем запросы (запас под лимит), кэшируем повторы, при лимите/ошибке/без сети — сами на Ollama.
- Ollama (локально, без лимитов, офлайн) — всё личное, картинки, болтовня. Быстрая/умная/зрячая модели из .env."""
import base64
import hashlib

from .common import *  # noqa: F401,F403
from .brain import ollama_call, ollama_models, pick_model, OLLAMA
from .voice import log_error

CACHE = os.path.join(DATA_DIR, "ai_cache.json")
USAGE = os.path.join(DATA_DIR, "ai_usage.json")
LIMIT_MIN, LIMIT_DAY = 8, 200                   # бесплатный тариф Gemini: держим запас под его лимиты
CTX, KEEP = 8192, "5m"                          # одно окно на всё; 5 минут держим модель готовой, потом видеопамять свободна
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"


def env():
    from .pet_onboard import read_env
    return read_env()


class AI:
    def __init__(s, local_only=lambda: False, gaming=lambda: False):
        s.gaming, s.warmed = gaming, 0.0         # идёт полноэкранная игра — видеокарту не трогаем
        s.local_only = local_only                  # режим «только локально» из меню
        s.where = "local"                          # что ответило последним: cloud/local — для значка
        try:
            s.cache = json.load(open(CACHE, encoding="utf-8"))
        except (OSError, ValueError):
            s.cache = {}
        try:
            s.usage = json.load(open(USAGE, encoding="utf-8"))
        except (OSError, ValueError):
            s.usage = {}
        s.minute = []
        s.slow_until = 0.0                         # умная модель тормозит (игра заняла видеокарту) — до этого времени быстрая

    # --- учёт лимитов Gemini ---
    def can_cloud(s):
        e = env()
        if s.local_only() or not e.get("GEMINI_API_KEY"):
            return False
        now = time.time()
        s.minute = [t for t in s.minute if now - t < 60]
        day = s.usage.get(time.strftime("%Y-%m-%d"), 0)
        return len(s.minute) < LIMIT_MIN and day < LIMIT_DAY

    def count_cloud(s):
        s.minute.append(time.time())
        k = time.strftime("%Y-%m-%d")
        s.usage = {k: s.usage.get(k, 0) + 1}         # храним только сегодня
        try:
            json.dump(s.usage, open(USAGE, "w", encoding="utf-8"))
        except OSError:
            pass

    # --- провайдеры ---
    def gemini(s, system, prompt, want_json, tokens):
        e = env()
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "systemInstruction": {"parts": [{"text": system}]},
                "generationConfig": {"maxOutputTokens": tokens, "temperature": 0.7,
                                     **({"responseMimeType": "application/json"} if want_json else {})}}
        req = urllib.request.Request(GEMINI_URL.format(m=e.get("GEMINI_MODEL", "gemini-2.5-flash")),
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": e["GEMINI_API_KEY"]})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
        return d["candidates"][0]["content"]["parts"][0]["text"].strip()

    def pick(s, models, smart=True, image=False, agent=False):
        """Одна модель на болтовню и агента (qwen3, если есть): две по очереди не влезают в 8 ГБ и меняются по 4–7 с.
        В игре — лёгкая (её гоняем на процессоре)."""
        e = env()
        q3 = next((m for m in models if m.startswith("qwen3")), None)
        if image:
            want = e.get("OLLAMA_MODEL_VISION")
        elif agent:
            want = e.get("OLLAMA_MODEL_AGENT") or q3 or e.get("OLLAMA_MODEL_SMART")
        elif s.gaming() or not smart:
            want = e.get("OLLAMA_MODEL_FAST")
        else:
            want = e.get("OLLAMA_MODEL_MAIN") or q3 or e.get("OLLAMA_MODEL_SMART")
        return want if want and any(m.startswith(want) for m in models) else pick_model(models)

    def opts(s, image=False):
        """Одинаковые настройки для всех текстовых запросов: другой num_ctx заставил бы Ollama перезагрузить модель.
        В игре — на процессоре и сразу выгружаем: видеокарта игре."""
        game = s.gaming()
        o = {} if image else {"num_ctx": CTX}
        return ({**o, "num_gpu": 0} if game else o), (0 if game else KEEP)

    def warm(s):
        """Позвали или открыли окно — заранее грузим модель в видеокарту, пока владелец говорит."""
        if s.gaming() or time.time() - s.warmed < 60:
            return
        s.warmed = time.time()

        def go():
            try:
                models = ollama_models()
                if models:
                    o, keep = s.opts()
                    ollama_call("/api/generate", {"model": s.pick(models), "keep_alive": keep, "options": o}, 120)
            except (OSError, ValueError, KeyError):
                pass
        threading.Thread(target=go, daemon=True).start()

    def unload(s):
        """Началась игра — освобождаем видеопамять сразу, не ждём."""
        def go():
            try:
                for m in json.load(urllib.request.urlopen(OLLAMA + "/api/ps", timeout=5)).get("models", []):
                    ollama_call("/api/generate", {"model": m["name"], "keep_alive": 0}, 30)
            except (OSError, ValueError, KeyError):
                pass
        threading.Thread(target=go, daemon=True).start()

    def ollama(s, system, prompt, want_json, tokens, smart=True, image=None, ctx=None, agent=False, temp=0.7,
               on_token=None):
        """on_token(весь_текст_пока) — потоковый ответ: облачко показывает слова, пока модель их пишет."""
        models = ollama_models()
        if models is None:
            raise RuntimeError("Ollama не запущена")
        model = s.pick(models, smart, bool(image), agent)
        if not model:
            raise RuntimeError("нет моделей Ollama")
        msg = {"role": "user", "content": prompt}
        if image:
            msg["images"] = [base64.b64encode(open(image, "rb").read()).decode()]
        o, keep = s.opts(bool(image))
        if ctx and ctx > o.get("num_ctx", 0):
            o["num_ctx"] = ctx
        t0 = time.time()
        body = {"model": model, "stream": bool(on_token), "keep_alive": keep,
                **({"format": "json"} if want_json else {}),
                **({"think": False} if model.startswith("qwen3") else {}),   # без «размышлений» — быстрее
                "options": {"num_predict": tokens, "temperature": temp, **o},
                "messages": [{"role": "system", "content": system}, msg]}
        if on_token:
            text = stream_chat(body, on_token)
        else:
            text = ollama_call("/api/chat", body, 300)["message"]["content"]
        if smart and not image and not agent and not s.gaming() and time.time() - t0 > 20:
            s.slow_until = time.time() + 600
            log_error(f"Ollama {model} ответила за {time.time() - t0:.0f} с — 10 минут болтаю быстрой моделью")
        return text.strip()

    def ask(s, system, prompt, task="chat", private=True, want_json=False, tokens=400, image=None, ctx=None,
            on_token=None):
        """Главный вход. private=True — только локально (личное, память, буфер, файлы, картинки).
        task: chat / plan / code / summarize / explain — для сложного (и не личного) пробуем Gemini."""
        cloud_ok = (not private and image is None and task in ("plan", "code", "summarize", "explain", "chat")
                    and s.can_cloud())
        key = hashlib.sha1(f"{task}|{system}|{prompt}".encode()).hexdigest()
        hit = s.cache.get(key)
        if hit and time.time() - hit["t"] < 86400 and task not in ("chat", "agent"):   # повтор за сутки — из кэша
            s.where = hit["w"]
            return hit["a"]
        ans = None
        if cloud_ok:
            try:
                ans = s.gemini(system, prompt, want_json, tokens)
                s.count_cloud()
                s.where = "cloud"
            except (OSError, ValueError, KeyError, IndexError) as e:   # лимит 429, нет сети, сбой — идём локально
                log_error(f"Gemini: {e} — переключаюсь на Ollama")
        if ans is None:
            ans = s.ollama(system, prompt, want_json, tokens, smart=task != "fast" and time.time() > s.slow_until, image=image, ctx=ctx,
                             agent=task == "agent", on_token=on_token)   # умная — на видеокарте быстро
            s.where = "local"
        if task not in ("chat", "agent"):
            s.cache[key] = {"t": time.time(), "a": ans, "w": s.where}
            s.cache = dict(list(s.cache.items())[-300:])
            try:
                json.dump(s.cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
            except OSError:
                pass
        return ans


def stream_chat(body, on_token, every=0.12):
    """Ответ Ollama кусочками: on_token(текст_пока) не чаще раза в every с. → весь текст."""
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    text, last = "", 0.0
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            if not line.strip():
                continue
            d = json.loads(line)
            text += d.get("message", {}).get("content", "")
            if time.time() - last > every or d.get("done"):
                last = time.time()
                try:
                    on_token(text)
                except Exception:  # показ не должен ронять ответ
                    pass
            if d.get("done"):
                break
    return text


def partial_text(js):
    """Из недописанного JSON {"text": "Привет, ка… — достать то, что уже есть в поле text (для показа на лету)."""
    m = re.search(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)', js or "")
    if not m:
        return ""
    raw = m[1].rstrip("\\")
    try:
        return json.loads(f'"{raw}"')
    except ValueError:
        return raw.replace("\\n", "\n")


def parse_json(text):
    """Ответ модели → dict; модели иногда оборачивают JSON в ``` или пишут текст рядом."""
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text or "", re.S)
        if m:
            try:
                return json.loads(m[0])
            except ValueError:
                pass
    return {"text": text}
