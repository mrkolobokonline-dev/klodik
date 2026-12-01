"""Цикл обучения: Клодик ничего не кладёт в память сам — он ПРЕДЛАГАЕТ, владелец отвечает «да / нет / потом».

  фон (close_day, learn_facts) ──put──▶ answers ──▶ главный поток: PetLearn.propose() ──▶ Learner ──▶ learn_proposals.json
  утро / «что ты понял» ──▶ окно с кнопками + голос «Клодик, да/нет/потом» по одному пункту
  «да» ──▶ память (факт) или выученные фразы (команда)   «нет» ──▶ rejected (больше не предлагать)   «потом» ──▶ ждёт ≤7 дней

Learner — без Tk: только данные и правила, проверяется отдельно. Файл пишет только главный поток (через PetLearn).
Память о владельце уходит только в локальную модель, в облако — никогда (решение D5)."""
import datetime as dt
import uuid

from .common import *  # noqa: F401,F403
from .pet_tasks import read_json, write_json

PROPOSALS = os.path.join(DATA_DIR, "learn_proposals.json")
KINDS = ("fact", "phrase", "replace")           # fact: новый факт; phrase: «как я понял непонятую фразу»; replace: факт устарел
TTL_DAYS = 7                                    # «потом» или без ответа — столько ждёт, потом пропадает
MORNING_MAX = 3                                 # утром показываю не больше — остальное по «что ты понял»
MEMORY_MAX = 1000
# ответ — только вся фраза целиком: «да открой стим» — это команда, а не «да» на догадку
ANSWER_YES = re.compile(r"^(?:да|ага|угу|точно|давай|конечно|верно)\W*$")
ANSWER_NO = re.compile(r"^(?:нет|не надо|неверно|не так)\W*$")
ANSWER_LATER = re.compile(r"^(?:потом|позже|не сейчас|пропусти)\W*$")
# служебные слова не делают факты «про одно и то же» («любит Dota» и «любит пиццу» — про разное)
STOP = set("это этот эта эти есть быть было была были будет очень люблю любит любить нравится хочет может нужно какой какая "
           "который которая когда потому всегда иногда тоже также просто сейчас свой своя свои своих своей меня тебя "
           "него неё ними чтобы если только ещё уже".split())
# признак перемены — новый факт заменяет старый, а не дополняет его
CHANGE = re.compile(r"(?:^|\s)(?:бросил\w*|больше не|теперь|перестал\w*|переехал\w*|сменил\w*|уже не|раньше)(?:\s|$|[.,!])")


def keywords(text):
    """Ключевые слова: от 4 букв, без служебных, грубая основа («доту» = «дота», «котик» = «котиков»).
    shortcut: латиница и кириллица не совпадают («Dota» ≠ «дота») — добавить транслит, если будут промахи."""
    return {w[:4] if len(w) >= 5 else w[:3] for w in re.findall(r"[a-zа-яё0-9]{4,}", (text or "").lower()) if w not in STOP}


def recall(facts, text, k=8, recent=5):
    """Факты по теме фразы (до k, больше общих слов — выше) + несколько последних. Только для локальной модели (D5)."""
    kw = keywords(text)
    scored = [(len(kw & keywords(f["fact"])), i, f) for i, f in enumerate(facts)] if kw else []
    hit = [f for n, _, f in sorted(scored, key=lambda x: (-x[0], -x[1])) if n][:k]
    return hit + [f for f in facts[-recent:] if f not in hit]


def outdated(memory, fact):
    """Старый факт, который новый заменяет («бросил Dota» после «любит Dota 2»), или None."""
    if not CHANGE.search(fact.lower()):
        return None
    kw = keywords(fact)
    return next((m["fact"] for m in reversed(memory) if kw & keywords(m["fact"])), None)


def valid_date(d):
    try:
        dt.date.fromisoformat(d)
        return True
    except (TypeError, ValueError):
        return False


class Learner:
    """Очередь предложений и список отказов. Без окна и потоков: всё вызывается из главного потока."""

    def __init__(s, path, today=None):
        s.path = path
        s.today = today or (lambda: dt.date.today().isoformat())
        d = read_json(path, {})
        d = d if isinstance(d, dict) else {}             # битый файл (список, мусор) — начинаю чисто
        s.pending = [p for p in d.get("pending", []) if isinstance(p, dict) and p.get("kind") in KINDS
                     and p.get("id") and isinstance(p.get("text"), str) and valid_date(p.get("d"))]
        s.rejected = [r for r in d.get("rejected", []) if isinstance(r, dict) and isinstance(r.get("text"), str)]

    def save(s):
        write_json(s.path, {"pending": s.pending, "rejected": s.rejected[-300:]})

    def add(s, kind, text, source, extra=None):
        """Новое предложение. False — уже предлагал, уже отказали или мусор."""
        text = (text or "").strip(" .,!«»\"")
        if kind not in KINDS or len(text) < 3 or len(text) > 160:
            return False
        if any(p["kind"] == kind and match(p["text"], text) >= 0.85 for p in s.pending):
            return False
        if any(r.get("kind") == kind and match(r["text"], text) >= 0.8 for r in s.rejected):
            return False
        s.pending.append({"id": uuid.uuid4().hex[:8], "kind": kind, "text": text, "source": source[:120],
                          "extra": extra, "d": s.today()})
        return True

    def expire(s):
        lim = (dt.date.fromisoformat(s.today()) - dt.timedelta(days=TTL_DAYS)).isoformat()
        before = len(s.pending)
        s.pending = [p for p in s.pending if p["d"] >= lim]
        return before - len(s.pending)

    def take(s, n=None):
        return s.pending[:n] if n else list(s.pending)

    def pop(s, pid):
        for i, p in enumerate(s.pending):
            if p["id"] == pid:
                return s.pending.pop(i)
        return None

    def reject(s, pid):
        p = s.pop(pid)
        if p:
            s.rejected.append({"kind": p["kind"], "text": p["text"]})
        return p


class PetLearn:
    def learn_load(s):
        s.learner = Learner(PROPOSALS)
        if s.learner.expire():
            s.learner.save()
        s.learn_current, s.learn_win = None, None

    def topic_facts(s, text):
        """Факты для локальной модели: по теме фразы + последние (L3)."""
        return [f["fact"] for f in recall(s.memory, text)]

    # --- приём предложений (только главный поток) ---
    def propose(s, kind, text, source, extra=None):
        if kind == "fact" and (old := outdated(s.memory, text)):   # L5: устаревшее предлагаю заменить, а не копить
            kind, extra = "replace", {"old": old}
        if s.learner.add(kind, text, source, extra):
            s.learner.save()
            return True
        return False

    def learn_status(s):
        n = len(s.learner.pending)
        return f"За ночь и за день я понял {n} {'вещь' if n == 1 else 'вещи' if 2 <= n <= 4 else 'вещей'} — подтверди: «что ты понял»." if n else ""

    # --- ответы ---
    def apply(s, p):
        """«Да»: факт — в память (устаревший — заменить), фраза — в выученные команды."""
        if p["kind"] == "replace":
            s.memory = [m for m in s.memory if m["fact"] != p["extra"]["old"]]
            s.remember(p["text"], quiet=True)
        elif p["kind"] == "fact":
            s.remember(p["text"], quiet=True)
        elif p["kind"] == "phrase" and p.get("extra"):
            s.learn(p["extra"]["heard"], p["extra"]["cmd"])
        s.log("learn_accept", f"{p['kind']}: {p['text']}", p["source"])

    def learn_reply(s, pid, verdict):
        if verdict == "yes" and (p := s.learner.pop(pid)):
            s.apply(p)
        elif verdict == "no" and (p := s.learner.reject(pid)):
            s.log("learn_reject", f"{p['kind']}: {p['text']}", p["source"])
        s.learner.save()
        if s.learn_current and s.learn_current["id"] == pid:
            s.learn_current = None
        if verdict in ("yes", "no") and s.learn_win_alive():
            s.learn_window_refresh()

    def learn_win_alive(s):
        """Окно могли закрыть крестиком — тогда о нём забываем."""
        if s.learn_win and not s.learn_win.winfo_exists():
            s.learn_win = None
        return s.learn_win is not None

    def learn_describe(s, p):
        if p["kind"] == "phrase":
            return f"«{p['extra']['heard']}» — это команда «{p['extra']['cmd']}»"
        if p["kind"] == "replace":
            return f"Раньше: «{p['extra']['old']}». Теперь: «{p['text']}»"
        return p["text"]

    def learn_ask_voice(s):
        """Голосом — по одному пункту: «Я понял: … Да, нет или потом?»"""
        items = s.learner.take(1)
        if not items:
            s.learn_current = None
            return
        s.learn_current = dict(items[0], until=s.clock + 60)
        s.say(f"Я понял: {s.learn_describe(items[0])}. Да, нет или потом?", 12, speak=True)

    def learn_answer(s, text):
        """«Да / нет / потом» целой фразой в течение минуты после вопроса → True, если это был ответ."""
        cur = s.learn_current
        if not cur or s.clock > cur["until"]:
            s.learn_current = None
            return False
        t = text.lower().strip()
        verdict = ("yes" if ANSWER_YES.match(t) else "no" if ANSWER_NO.match(t)
                   else "later" if ANSWER_LATER.match(t) else None)
        if not verdict:
            return False
        s.learn_reply(cur["id"], verdict)
        s.say({"yes": "Запомнил!", "no": "Понял, не буду.", "later": "Ладно, спрошу потом."}[verdict], 2)
        if verdict != "later":
            s.root.after(1200, s.learn_ask_voice)
        return True

    # --- окно с кнопками ---
    def learn_window(s, limit=None):
        items = s.learner.take(limit)
        if not items:
            return s.say("Новых догадок нет — пока всё понятно.", 3, speak=True)
        if s.learn_win_alive():
            s.learn_win.destroy()
        w = s.learn_win = tk.Toplevel(s.root)
        w.title("Что я понял")
        w.attributes("-topmost", True)
        w.configure(bg=PAPER, padx=12, pady=10)
        s.learn_limit = limit
        s.learn_body = tk.Frame(w, bg=PAPER)
        s.learn_body.pack(fill="both")
        s.learn_window_refresh()
        s.emote("interest", "light")
        s.learn_ask_voice()
        return w

    def learn_window_refresh(s):
        for c in s.learn_body.winfo_children():
            c.destroy()
        items = s.learner.take(s.learn_limit)
        if not items:
            s.learn_win.destroy()
            s.learn_win = None
            return
        for p in items:
            row = tk.Frame(s.learn_body, bg=PAPER)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=s.learn_describe(p), bg=PAPER, fg=INK, wraplength=360, justify="left",
                     font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True)
            for label, v in (("Потом", "later"), ("Нет", "no"), ("Да", "yes")):
                tk.Button(row, text=label, relief="flat", command=lambda pid=p["id"], v=v: s.learn_reply(pid, v)
                          ).pack(side="right", padx=2)
            tk.Label(s.learn_body, text=f"  откуда: {p['source']}", bg=PAPER, fg=DARK,
                     font=("Segoe UI", 8)).pack(anchor="w")

    def learn_offer(s):
        """«Я понял…» в свободную минуту, раз в день (D8): не в игре, не в «я работаю», не в тихие часы."""
        if (not s.learner.pending or s.day.get("learn_offered") == today_iso() or s.gaming or s.busy
                or s.prefs.get("working") or s.quiet_now()):
            return False
        s.day["learn_offered"] = today_iso()
        s.day_save()
        s.learn_window(MORNING_MAX)
        return True

    def learn_command(s, seg):
        if re.search(r"что ты понял|что ты выучил|твои догадки", seg):
            return lambda: s.learn_window()
        if m := re.match(r"^что ты (?:знаешь|помнишь) (?:про|о|об) (?!меня|мне|себе|тебе)(.+)", seg):   # L3 голосом: поиск по теме
            def tell(q=m[1]):
                hits = [f["fact"] for f in recall(s.memory, q, recent=0)]
                s.say(("Про это я помню:\n" + "\n".join("• " + f for f in hits[:6])) if hits
                      else f"Про «{q}» я ничего не знаю.", 10, speak=True)
            return tell
        return None


def today_iso():
    return dt.date.today().isoformat()
