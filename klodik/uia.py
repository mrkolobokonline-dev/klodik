"""Клики и ввод в программах через UI Automation (то, чем пользуются экранные дикторы): Клодик находит кнопку
или поле по имени и нажимает его штатно, а не тыкает мышью по угаданным координатам. Только обычные окна:
в играх ничего не нажимаем (античит), пароли не вписываем."""
from .common import *  # noqa: F401,F403

TYPES = {50000: "кнопка", 50002: "галочка", 50003: "список", 50004: "поле", 50005: "ссылка", 50007: "пункт списка",
         50011: "пункт меню", 50013: "переключатель", 50019: "вкладка", 50024: "пункт дерева", 50031: "кнопка-меню"}
INVOKE, VALUE, TOGGLE, SELECT, EXPAND = 10000, 10002, 10015, 10010, 10005
MAX_ELEMENTS = 600


def _uia():
    import comtypes
    import comtypes.client as cc
    comtypes.CoInitialize()
    mod = cc.GetModule("UIAutomationCore.dll")
    return mod, cc.CreateObject(mod.CUIAutomation, interface=mod.IUIAutomation)


def target_window():
    """Окно, с которым работает владелец: верхнее не свёрнутое чужое окно (окна Клодика не в счёт)."""
    from .winapi import list_windows
    return next((w for w in list_windows() if not w["min"] and w["title"]), None)


def pick_window(window=""):
    """Окно по имени программы/заголовку, иначе — то, с которым работает владелец."""
    if window:
        from .tools import find_window
        w = find_window(window)
        if not w:
            raise RuntimeError(f"окна «{window}» не нашёл")
        return w
    return target_window()


def elements(hwnd=None, window=""):
    """[(имя, тип, элемент)] видимых управляемых элементов окна."""
    mod, auto = _uia()
    w = None if hwnd else pick_window(window)
    h = hwnd or (w and w["hwnd"])
    if not h:
        raise RuntimeError("нет открытого окна")
    found = auto.ElementFromHandle(h).FindAll(4, auto.CreateTrueCondition())   # 4 = все потомки
    out = []
    for i in range(min(found.Length, MAX_ELEMENTS * 3)):
        e = found.GetElement(i)
        try:
            kind = TYPES.get(e.CurrentControlType)
            name = (e.CurrentName or "").strip()
            if kind and name and e.CurrentIsEnabled and not e.CurrentIsOffscreen:
                out.append((name[:60], kind, e))
        except Exception:  # элемент исчез, пока читали — пропускаем
            continue
        if len(out) >= MAX_ELEMENTS:
            break
    return out, (w["title"] if w else "")


def describe(limit=80, window=""):
    els, title = elements(window=window)
    seen, rows = set(), []
    for name, kind, _ in els:
        if (name, kind) not in seen:
            seen.add((name, kind))
            rows.append(f"{kind}: {name}")
    return f"Окно «{title}». Элементы ({len(rows)}):\n" + "\n".join(rows[:limit])


def find(name, window=""):
    els, title = elements(window=window)
    low = name.lower().strip()
    hit = next((x for x in els if x[0].lower() == low), None) or next((x for x in els if low in x[0].lower()), None)
    if not hit:
        raise RuntimeError(f"в окне «{title}» нет «{name}»")
    return hit, title


def _pattern(mod, e, pid, iface):
    try:
        p = e.GetCurrentPattern(pid)
        return p.QueryInterface(iface) if p else None
    except Exception:  # у элемента нет такого умения
        return None


def click(name, window=""):
    mod, _ = _uia()
    (nm, kind, e), title = find(name, window)
    for pid, iface, act in ((INVOKE, mod.IUIAutomationInvokePattern, "Invoke"),
                            (TOGGLE, mod.IUIAutomationTogglePattern, "Toggle"),
                            (SELECT, mod.IUIAutomationSelectionItemPattern, "Select"),
                            (EXPAND, mod.IUIAutomationExpandCollapsePattern, "Expand")):
        p = _pattern(mod, e, pid, iface)
        if p:
            getattr(p, act)()
            return f"нажал «{nm}» ({kind}) в «{title}»"
    r = e.CurrentBoundingRectangle                           # нет штатного нажатия — щелчок по центру элемента
    u = ctypes.windll.user32
    u.SetCursorPos((r.left + r.right) // 2, (r.top + r.bottom) // 2)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)
    return f"щёлкнул «{nm}» в «{title}»"


def type_into(name, text, window=""):
    if re.search(r"парол|password|cvv|карт", name, re.I):
        raise RuntimeError("пароли и карты не вписываю — это владелец делает сам")
    mod, _ = _uia()
    (nm, kind, e), title = find(name, window)
    p = _pattern(mod, e, VALUE, mod.IUIAutomationValuePattern)
    if not p:
        raise RuntimeError(f"в «{nm}» нельзя вписать текст")
    old = p.CurrentValue
    p.SetValue(text)
    return f"вписал в «{nm}» ({title})", (lambda: p.SetValue(old))
