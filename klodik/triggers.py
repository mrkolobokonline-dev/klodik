"""Напоминания по событиям, а не по времени: «когда открою Photoshop, напомни сохранить», «когда сядет батарея»,
«когда закончу играть», «когда вернусь». Разбор фразы — без ИИ; проверка — раз в 10 секунд."""
from .common import *  # noqa: F401,F403

TRIGGERS = os.path.join(DATA_DIR, "triggers.json")
EVENT = (r"(?:открою|запущу|включу|зайду в)\s+(?P<app>[\w .+-]{2,30}?)"
         r"|(?:сядет|разрядится|кончится)\s+(?:зарядка|батаре\w*)(?:\s+до\s+(?P<pct>\d{1,2}))?"
         r"|(?:закончу|выключу|выйду из)\s+(?:играть|игр\w*)"
         r"|(?:вернусь|приду|сяду за комп)")
FORMS = (re.compile(r"^когда\s+(?:я\s+)?(?P<ev>" + EVENT + r")\s*,?\s*напомни(?:\s+мне)?\s+(?P<text>.+)$", re.I),
         re.compile(r"^напомни(?:\s+мне)?\s+(?P<text>.+?)\s*,?\s+когда\s+(?:я\s+)?(?P<ev>" + EVENT + r")\s*$", re.I))


def parse(seg):
    """Фраза → {"kind", "what", "text"} или None."""
    for rx in FORMS:
        m = rx.match(seg.strip())
        if not m:
            continue
        ev, text = m["ev"].lower(), m["text"].strip(" .,!")
        if m["app"]:
            return {"kind": "app", "what": m["app"].strip(), "text": text}
        if re.search(r"батаре|зарядк", ev):
            return {"kind": "battery", "what": int(m["pct"] or 20), "text": text}
        if re.search(r"игр", ev):
            return {"kind": "game_end", "what": "", "text": text}
        return {"kind": "back", "what": "", "text": text}
    return None


def describe(t):
    return {"app": f"когда откроешь {t['what']}", "battery": f"когда батарея сядет до {t['what']}%",
            "game_end": "когда закончишь играть", "back": "когда вернёшься за компьютер"}[t["kind"]]


def fired(t, st):
    """Сработало ли событие. st — снимок: окно (процесс, заголовок), батарея, была ли игра, простой."""
    k = t["kind"]
    if k == "app":
        proc, title = st["proc"], st["title"]
        return bool(proc) and (match(t["what"], os.path.splitext(proc)[0]) > 0.75 or tr(t["what"]) in tr(title))
    if k == "battery":
        return st["battery"] is not None and not st["on_ac"] and st["battery"] <= t["what"]
    if k == "game_end":
        return st["game_ended"]
    return st["came_back"]
