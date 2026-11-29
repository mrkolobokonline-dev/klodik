"""Цикл обучения: Клодик ничего не кладёт в память сам — он ПРЕДЛАГАЕТ, владелец отвечает «да / нет / потом».

  фон (close_day, learn_facts) ──put──▶ answers ──▶ главный поток: PetLearn.propose() ──▶ Learner ──▶ learn_proposals.json
  утро / «что ты понял» ──▶ окно с кнопками + голос «Клодик, да/нет/потом» по одному пункту
  «да» ──▶ память (факт) или выученные фразы (команда)   «нет» ──▶ rejected (больше не предлагать)   «потом» ──▶ ждёт ≤7 дней

Learner — без Tk: только данные и правила, проверяется отдельно. Файл пишет только главный поток (через PetLearn)."""
import datetime as dt
import uuid

from .common import *  # noqa: F401,F403
from .pet_tasks import read_json, write_json

PROPOSALS = os.path.join(DATA_DIR, "learn_proposals.json")
KINDS = ("fact", "phrase")                      # fact: факт о владельце; phrase: «как я понял непонятую фразу»
TTL_DAYS = 7                                    # «потом» или без ответа — столько ждёт, потом пропадает
MORNING_MAX = 3                                 # утром показываю не больше — остальное по «что ты понял»
LATER = re.compile(r"^(?:потом|позже|не сейчас|пропусти)\b")


class Learner:
    """Очередь предложений и список отказов. Без окна и потоков: всё вызывается из главного потока."""

    def __init__(s, path, today=None):
        s.path = path
        s.today = today or (lambda: dt.date.today().isoformat())
        d = read_json(path, {})
        s.pending, s.rejected = d.get("pending", []), d.get("rejected", [])

    def save(s):
        write_json(s.path, {"pending": s.pending, "rejected": s.rejected[-300:]})

    def _same(s, a, b):
        return match(a, b) >= 0.85

    def add(s, kind, text, source, extra=None):
        """Новое предложение. False — уже предлагал, уже отказали или мусор."""
        text = (text or "").strip(" .,!«»\"")
        if kind not in KINDS or len(text) < 3 or len(text) > 160:
            return False
        if any(p["kind"] == kind and s._same(p["text"], text) for p in s.pending):
            return False
        if any(r["kind"] == kind and match(r["text"], text) >= 0.8 for r in s.rejected):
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
        try:
            if s.learner.expire():
                s.learner.save()
        except ValueError:                                   # битая дата в файле — начинаю чисто
            s.learner.pending = []
        s.learn_current, s.learn_win = None, None

    # --- приём предложений (только главный поток) ---
    def propose(s, kind, text, source, extra=None):
        if s.learner.add(kind, text, source, extra):
            s.learner.save()
            return True
        return False

    def learn_status(s):
        n = len(s.learner.pending)
        return f"За ночь и за день я понял {n} {'вещь' if n == 1 else 'вещи' if 2 <= n <= 4 else 'вещей'} — подтверди: «что ты понял»." if n else ""

    # --- ответы ---
    def apply(s, p):
        """«Да»: факт — в память, фраза — в выученные команды."""
        if p["kind"] == "fact":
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
        if s.learn_win and verdict in ("yes", "no"):
            s.learn_window_refresh()

    def learn_describe(s, p):
        if p["kind"] == "phrase":
            return f"«{p['extra']['heard']}» — это команда «{p['extra']['cmd']}»"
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
        """«Да / нет / потом» в течение минуты после вопроса → True, если это был ответ."""
        cur = s.learn_current
        if not cur or s.clock > cur["until"]:
            s.learn_current = None
            return False
        from .pet_pc import NO, YES
        t = text.lower().strip()
        verdict = "yes" if YES.match(t) else "no" if NO.match(t) else "later" if LATER.match(t) else None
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
        if s.learn_win and s.learn_win.winfo_exists():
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
        return None


def today_iso():
    return dt.date.today().isoformat()
