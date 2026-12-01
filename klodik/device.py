"""«Карманный девайс» — дизайн-система окон Клодика (DESIGN.md): окно без рамки Windows — это корпус гаджета,
внутри экранчик-LCD, где живёт Клодик, аппаратные переключатели и клавиши, которые нажимаются.
Всё рисуется на Canvas: скругления — сглаженные многоугольники, объём — слои со сдвигом (без альфы и размытия)."""
import os
import time
import tkinter as tk

FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fonts")


def load_fonts():
    """Onest и JetBrains Mono (OFL, лежат в data/fonts и едут в exe) — только для этого процесса (FR_PRIVATE),
    в систему не ставим. Не вышло — остаёмся на системных шрифтах."""
    try:
        import ctypes
        return all(ctypes.windll.gdi32.AddFontResourceExW(os.path.join(FONTS, f), 0x10, 0)
                   for f in ("Onest.ttf", "JetBrainsMono.ttf"))
    except (OSError, AttributeError):
        return False


_OWN_FONTS = load_fonts()

KEY = "#ff00fe"                                  # цвет-прозрачность вокруг корпуса
SHELL = {"orange": ("#d97757", "#9e4e33", "#f2a685", "#3a1f14"),   # корпус, литая тень, блик, надписи
         "graphite": ("#3a3936", "#242321", "#55534f", "#ece7dd")}
LCD, LCD_SHADE, INK, INK_DIM = "#a9b394", "#8e987a", "#1e2819", "#97a182"
CAP, CAP_SHADOW = "#ece7dd", "#b8b1a3"
COBALT, COBALT_SLAB = "#2c55d1", "#1c3a94"
BEZEL = "#2b2927"
UI = "Onest SemiBold" if _OWN_FONTS else "Segoe UI Variable Text Semibold"     # надписи на корпусе и клавишах
MONO = "JetBrains Mono" if _OWN_FONTS else "Consolas"                          # всё на экранчике


def rrect(c, x1, y1, x2, y2, r, **kw):
    """Скруглённый прямоугольник одним сглаженным многоугольником."""
    p = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
         x1, y1 + r, x1, y1]
    return c.create_polygon(p, smooth=True, **kw)


def klodik(c, x, y, cell, color="#d97757", eye="#1b1b1b", legs=0, sleep=False, tag="pet"):
    """Пиксельный Клодик 16×10 клеток любого масштаба (как в sprites.paint)."""
    def px(col, row, w, h, fill=color):
        c.create_rectangle(x + col * cell, y + row * cell, x + (col + w) * cell, y + (row + h) * cell,
                           fill=fill, outline="", tags=tag)
    lift = 0 if sleep else 1
    px(2, 0 + lift * 0, 12, 7)
    px(0, 3, 2, 2)
    px(14, 3, 2, 2)
    for i, col in enumerate((3, 5, 10, 12)):
        px(col, 7, 1, 2 if (not sleep and i % 2 == legs) else 3)
    for col in (4, 11):
        px(col, 3 if sleep else 2, 1, 1 if sleep else 2, eye)


GLYPHS = {                                       # жирные пиксельные буквы 6×7 (у Pixelify Sans сломана «К»)
    "К": ("XX..XX", "XX.XX.", "XXXX..", "XXX...", "XXXX..", "XX.XX.", "XX..XX"),
    "Л": ("..XXXX", ".XX.XX", ".XX.XX", ".XX.XX", ".XX.XX", "XX..XX", "XX..XX"),
    "О": (".XXXX.", "XX..XX", "XX..XX", "XX..XX", "XX..XX", "XX..XX", ".XXXX."),
    "Д": ("..XXXX", ".XX.XX", ".XX.XX", ".XX.XX", ".XX.XX", "XXXXXX", "XX..XX"),
    "И": ("XX..XX", "XX..XX", "XX.XXX", "XXXXXX", "XXX.XX", "XX..XX", "XX..XX"),
}
LCD_OFF = "#a0aa8b"                              # незажжённый пиксель экранчика


def wordmark(c, x, y, cell, text="КЛОДИК", tag="logo", animate=True):
    """Логотип клетками, как на настоящем LCD: сетка незажжённых пикселей, буквы загораются слева направо (300 мс)."""
    cols = len(text) * 7 - 1
    lit = [[] for _ in range(cols)]
    for n, ch in enumerate(text):
        for r, line in enumerate(GLYPHS[ch]):
            for i, value in enumerate(line):
                if value == "X":
                    lit[n * 7 + i].append(r)
    pixels = [[] for _ in range(cols)]
    for col, rows in enumerate(lit):
        for row in range(7):
            pixel = c.create_rectangle(
                x + col * cell, y + row * cell, x + (col + 1) * cell - 1, y + (row + 1) * cell - 1,
                fill=LCD_OFF, outline="", tags=tag + "off",
            )
            if row in rows:
                pixels[col].append(pixel)

    def light(col):
        for pixel in pixels[col]:
            c.itemconfigure(pixel, fill=INK, tags=tag)

    if animate:
        pending = []
        started = time.monotonic()
        interval = 0.3 / (cols - 1)

        def step(col):
            pending.clear()
            elapsed = time.monotonic() - started
            last = min(cols - 1, int(elapsed / interval))
            for current in range(col, last + 1):
                light(current)
            if last + 1 < cols:
                delay = max(1, round(1000 * ((last + 1) * interval - elapsed)))
                pending.append(c.after(delay, step, last + 1))

        def cancel_animation(_event):
            for timer in pending:
                c.after_cancel(timer)
            pending.clear()

        c.bind("<Destroy>", cancel_animation, add="+")
        step(0)
    else:
        for col in range(cols):
            light(col)
    return cols * cell, 7 * cell


class Device:
    """Корпус-гаджет: окно без рамки на прозрачном фоне, тянется за корпус."""
    def __init__(s, root, w, h, kind="orange", radius=28):
        s.root, s.w, s.h = root, w, h
        s.shell, s.mold, s.hi, s.label = SHELL[kind]
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", KEY)
        root.config(bg=KEY)
        s.c = tk.Canvas(root, width=w, height=h + 8, bg=KEY, highlightthickness=0)
        s.c.pack()
        # литой корпус: нижний слой темнее и толще снизу — выглядит как пластик с объёмом
        rrect(s.c, 0, 6, w, h + 8, radius, fill=s.mold, outline="")
        rrect(s.c, 0, 0, w, h, radius, fill=s.shell, outline="")
        rrect(s.c, 2, 2, w - 2, h - 2, radius - 2, fill="", outline=s.hi, width=1)
        for sx in (14, w - 14):                                # винтики
            s.c.create_oval(sx - 3, 11, sx + 3, 17, fill=s.mold, outline=s.hi)
        s.c.bind("<ButtonPress-1>", s._press)
        s.c.bind("<B1-Motion>", s._drag)

    def _press(s, e):
        s._d = (e.x_root - s.root.winfo_x(), e.y_root - s.root.winfo_y())

    def _drag(s, e):
        s.root.geometry(f"+{e.x_root - s._d[0]}+{e.y_root - s._d[1]}")

    def center(s):
        s.root.update_idletasks()
        sw, sh = s.root.winfo_screenwidth(), s.root.winfo_screenheight()
        s.root.geometry(f"+{(sw - s.w) // 2}+{(sh - s.h) // 2}")

    def lcd(s, x1, y1, x2, y2):
        """Утопленный экранчик: тёмная рамка, внутренняя тень сверху-слева."""
        rrect(s.c, x1, y1, x2, y2, 16, fill=BEZEL, outline="")
        rrect(s.c, x1 + 7, y1 + 7, x2 - 7, y2 - 7, 10, fill=LCD_SHADE, outline="")
        rrect(s.c, x1 + 10, y1 + 10, x2 - 7, y2 - 7, 9, fill=LCD, outline="")
        return x1 + 10, y1 + 10, x2 - 7, y2 - 7

    def grille(s, x, y, cols=6, rows=3):
        for i in range(cols):
            for j in range(rows):
                s.c.create_oval(x + i * 9, y + j * 9, x + i * 9 + 4, y + j * 9 + 4, fill=s.mold, outline="")

    def switch(s, x, y, text, on=True):
        """Аппаратный слайдер 72×28: ползунок-клавиша едет за 90 мс."""
        var = tk.BooleanVar(value=on)
        rrect(s.c, x, y, x + 72, y + 28, 14, fill=BEZEL, outline="")
        led = s.c.create_oval(x + 84, y + 10, x + 92, y + 18, fill=COBALT if on else s.mold, outline="")
        thumb = []

        def draw():
            for t in thumb:
                s.c.delete(t)
            tx = x + (42 if var.get() else 4)
            thumb[:] = [rrect(s.c, tx, y + 4, tx + 26, y + 26, 9, fill=CAP_SHADOW, outline=""),
                        rrect(s.c, tx, y + 3, tx + 26, y + 23, 9, fill=CAP, outline="")]
            s.c.itemconfig(led, fill=COBALT if var.get() else s.mold)
            for t in thumb:
                s.c.tag_bind(t, "<Button-1>", flip)

        def flip(_=None):
            var.set(not var.get())
            draw()
            return "break"
        draw()
        lab = s.c.create_text(x + 104, y + 14, text=text, anchor="w", fill=s.label, font=(UI, 11))
        for t in (lab, led):
            s.c.tag_bind(t, "<Button-1>", flip)
        return var

    def key(s, x, y, w, h, text, command, color=COBALT, slab=COBALT_SLAB, fg="white", size=13):
        """Клавиша с плитой-тенью: при нажатии колпачок опускается на 4 px."""
        tag = f"key{x}_{y}"
        rrect(s.c, x, y + 6, x + w, y + h + 6, 12, fill=slab, outline="", tags=tag + "slab")
        cap = rrect(s.c, x, y, x + w, y + h, 12, fill=color, outline="", tags=tag)
        s.c.create_text(x + w / 2, y + h / 2, text=text, fill=fg, font=(UI, size), tags=tag)

        def down(_):
            s.c.move(tag, 0, 4)
            return "break"

        def up(_):
            s.c.move(tag, 0, -4)
            s.root.after(60, command)
            return "break"
        s.c.tag_bind(tag, "<ButtonPress-1>", down)
        s.c.tag_bind(tag, "<ButtonRelease-1>", up)
        return cap


def installer_view(root, on_install, on_cancel, have_ai=False):
    """Окно установки: девайс 420×560, в экранчике спит Клодик."""
    d = Device(root, 420, 560)
    lx1, ly1, lx2, ly2 = d.lcd(32, 36, 388, 276)
    c = d.c
    wordmark(c, lx1 + 20, ly1 + 20, 6)                    # пиксельный логотип загорается при открытии
    c.create_text(lx1 + 22, ly1 + 74, text="Помощник, который живёт\nвнизу экрана.", anchor="nw", fill=INK,
                  font=(MONO, 12), tags="pitch")
    floor = ly2 - 18
    c.create_line(lx1 + 14, floor, lx2 - 14, floor, fill=INK_DIM, width=2, tags="floor")
    klodik(c, lx2 - 130, floor - 60, 6, sleep=True)
    zz = c.create_text(lx2 - 40, floor - 78, text="z", fill=INK, font=(MONO, 12, "bold"), tags="zz")

    def snore(n=0):
        if c.winfo_exists() and c.find_withtag("zz"):
            c.itemconfig(zz, text="z" * (1 + n % 3))
            root.after(700, snore, n + 1)
    snore()
    v_auto = d.switch(40, 300, "Запускать вместе с Windows")
    v_desk = d.switch(40, 340, "Ярлык на рабочем столе")
    v_ai = d.switch(40, 380, "Локальный ИИ · 3 ГБ" if not have_ai else "ИИ уже есть ✓", on=not have_ai)
    d.c.create_text(40, 418, text="ИИ ставится бесплатно (Ollama), с её условиями. Без него Клодик умеет всё, кроме болтовни.",
                    anchor="nw", fill=d.label, font=(UI, 8), width=340)
    d.grille(40, 462)
    d.key(108, 452, 196, 64, "Установить", lambda: on_install(d, v_auto.get(), v_desk.get(), v_ai.get()), size=14)
    d.key(316, 460, 72, 48, "✕", on_cancel, color="#3a3936", slab="#242321", fg=CAP, size=12)
    d.lcd_box = (lx1, ly1, lx2, ly2, floor)
    d.center()
    return d


def slide(win, x0, y0, x1, y1, frames=6, ms=22, n=0):
    """Выезд окна с ease-out (DESIGN.md → Motion: short 140–200 мс)."""
    if not win.winfo_exists():
        return
    t = 1 - (1 - n / frames) ** 2
    win.geometry(f"+{round(x0 + (x1 - x0) * t)}+{round(y0 + (y1 - y0) * t)}")
    if n < frames:
        win.after(ms, slide, win, x0, y0, x1, y1, frames, ms, n + 1)


def _checked(m, i):
    t = m.type(i)
    var = m.entrycget(i, "variable") if t in ("checkbutton", "radiobutton") else ""
    if not var:
        return None
    val = str(m.tk.call("set", var)) if m.tk.call("info", "exists", var) else ""
    if t == "radiobutton":
        return val == str(m.entrycget(i, "value"))
    try:
        return m.tk.getboolean(val)
    except tk.TclError:
        return False


class MenuView:
    """Меню по ПКМ — графитовая полоса 248 px. Модель — обычный tk.Menu (его собирает popup):
    команды верхнего уровня — клавиши, подменю — «картриджи», их пункты выезжают на боковом экранчике."""
    W, ROW = 248, 24

    def __init__(s, master, menu, x, y, status="", on_status=None, primary="Поговорить"):
        s.menu, s.panel, s.master = menu, None, master
        tops = [i for i in range((menu.index("end") or -1) + 1)]
        seps = [i for i in tops if menu.type(i) == "separator"]
        foot = [i for i in tops if seps and i > seps[-1]]
        s.keys = [i for i in tops if i not in foot and menu.type(i) in ("command", "checkbutton")]
        s.carts = [i for i in tops if menu.type(i) == "cascade"]
        kh = (len(s.keys) + 1) // 2 * 46
        h = 98 + kh + len(s.carts) * 40 + (50 if foot else 6)
        s.top = tk.Toplevel(master)
        d = s.d = Device(s.top, s.W, h, "graphite", radius=22)
        c = d.c
        lx1, ly1, lx2, ly2 = d.lcd(14, 16, s.W - 14, 86)
        c.create_line(lx1 + 6, ly2 - 6, lx2 - 6, ly2 - 6, fill=INK_DIM, width=2)
        klodik(c, lx1 + 8, ly2 - 6 - 30, 3)
        st = c.create_text(lx1 + 64, ly1 + 6, text=status or "Чем займёмся?", anchor="nw", fill=INK,
                           font=(MONO, 9), width=lx2 - lx1 - 70)
        if status and on_status:
            c.tag_bind(st, "<Button-1>", lambda _: s.run(on_status))
        for n, i in enumerate(s.keys):                     # клавиши 2 в ряд, нечётная последняя — во всю ширину
            kx, ky = 16 + n % 2 * 112, 98 + n // 2 * 46
            kw = 216 if n == len(s.keys) - 1 and n % 2 == 0 else 104
            label = menu.entrycget(i, "label")
            prim = label == primary
            d.key(kx, ky, kw, 34, label, lambda i=i: s.pick(menu, i), color=COBALT if prim else CAP,
                  slab=COBALT_SLAB if prim else CAP_SHADOW, fg="white" if prim else INK, size=10)
            on = _checked(menu, i)
            if on is not None:                             # переключатель-клавиша: лампочка на колпачке
                c.create_oval(kx + 10, ky + 13, kx + 18, ky + 21, fill=COBALT if on else CAP_SHADOW, outline="",
                              tags=f"key{kx}_{ky}")
        s.cart_bg, cy = {}, 98 + kh + 4
        for i in s.carts:
            tag = f"cart{i}"
            s.cart_bg[i] = rrect(c, 16, cy, s.W - 16, cy + 34, 10, fill=d.mold, outline="", tags=tag)
            c.create_rectangle(26, cy + 10, 30, cy + 24, fill=SHELL["orange"][0], outline="", tags=tag)
            c.create_text(42, cy + 17, text=menu.entrycget(i, "label"), anchor="w", fill=CAP, font=(UI, 10), tags=tag)
            c.create_text(s.W - 30, cy + 16, text="›", fill=d.hi, font=(UI, 13), tags=tag)
            for ev in ("<Enter>", "<Button-1>"):
                c.tag_bind(tag, ev, lambda _, i=i, cy=cy: s.open(i, cy))
            cy += 40
        if foot:
            d.grille(22, h - 36, cols=5, rows=2)
            for n, i in enumerate(reversed([i for i in foot if menu.type(i) != "separator"])):
                d.key(s.W - 16 - 96 * (n + 1), h - 42, 88, 28, menu.entrycget(i, "label"), lambda i=i: s.pick(menu, i),
                      color=d.mold, slab="#161514", fg=CAP, size=9)
        sw, sh = s.top.winfo_screenwidth(), s.top.winfo_screenheight()
        s.x = max(8, min(x - s.W // 2, sw - s.W - 8))
        s.y = max(8, min(y - h - 12, sh - h - 16))
        s.h = h
        slide(s.top, s.x, s.y + 18, s.x, s.y)              # выпрыгивает из Клодика вверх
        s.top.bind("<Escape>", lambda _: s.close())
        s.top.focus_force()
        s.mouse_down = True  # отпускаем кнопку, которой открыли меню, прежде чем ловить новый клик
        s.watch_id = None
        s._watch()

    def _inside(s, win, px, py):
        return win and win.winfo_exists() and win.winfo_rootx() <= px < win.winfo_rootx() + win.winfo_width() \
            and win.winfo_rooty() <= py < win.winfo_rooty() + win.winfo_height()

    def _watch(s):
        """Клик мимо меню — закрыть (окна без рамки не всегда получают фокус, поэтому смотрим на мышь)."""
        s.watch_id = None
        if not s.top.winfo_exists():
            return
        import ctypes
        down = any(ctypes.windll.user32.GetAsyncKeyState(b) & 0x8000 for b in (1, 2))
        px, py = s.top.winfo_pointerxy()
        if down and not s.mouse_down and not (s._inside(s.top, px, py) or s._inside(s.panel, px, py)):
            return s.close()
        s.mouse_down = down
        s.watch_id = s.top.after(50, s._watch)

    def close(s):
        if s.watch_id is not None and s.top.winfo_exists():
            s.top.after_cancel(s.watch_id)
            s.watch_id = None
        for w in (s.panel, s.top):
            if w and w.winfo_exists():
                w.destroy()

    def run(s, fn):
        s.close()
        fn()

    def pick(s, menu, i):
        s.close()
        menu.invoke(i)

    def open(s, i, cy):
        for j, bg in s.cart_bg.items():
            s.d.c.itemconfig(bg, fill=s.d.hi if j == i else s.d.mold)
        if getattr(s, "cur", None) == (i, None):
            return
        sub = s.menu.nametowidget(s.menu.entrycget(i, "menu"))
        s.show(sub, s.menu.entrycget(i, "label"), cy, [])
        s.cur = (i, None)

    def show(s, sub, title, cy, back):
        """Боковой экранчик с пунктами подменю; вложенные подменю открываются в нём же (‹ назад)."""
        import tkinter.font as tkfont
        fresh = not (s.panel and s.panel.winfo_exists())
        if not fresh:
            s.panel.destroy()
        rows = [i for i in range((sub.index("end") or -1) + 1)]
        f = tkfont.Font(family=MONO, size=10)
        pw = int(min(380, max(220, 70 + max([f.measure(title)] + [f.measure(sub.entrycget(i, "label"))
                                                                  for i in rows if sub.type(i) != "separator"]))))
        ph = 30 + 34 + sum(10 if sub.type(i) == "separator" else s.ROW for i in rows)
        p = s.panel = tk.Toplevel(s.top)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.attributes("-transparentcolor", KEY)
        p.config(bg=KEY)
        c = s.pc = tk.Canvas(p, width=pw, height=ph, bg=KEY, highlightthickness=0)
        c.pack()
        rrect(c, 0, 0, pw, ph, 16, fill=BEZEL, outline="")
        rrect(c, 7, 7, pw - 7, ph - 7, 10, fill=LCD_SHADE, outline="")
        rrect(c, 10, 10, pw - 7, ph - 7, 9, fill=LCD, outline="")
        head = c.create_text(22, 24, text=("‹ " if back else "") + title, anchor="w", fill=INK, font=(MONO, 10, "bold"))
        if back:
            c.tag_bind(head, "<Button-1>", lambda _: s.show(*back[-1], cy, back[:-1]))
        c.create_line(18, 38, pw - 16, 38, fill=INK_DIM, width=2)
        s.rows, y = [], 44
        for i in rows:
            t = sub.type(i)
            if t == "separator":
                c.create_line(24, y + 5, pw - 24, y + 5, fill=INK_DIM, dash=(2, 3))
                y += 10
                continue
            on, tag = _checked(sub, i), f"row{i}"
            mark = {True: "■ " if t == "checkbutton" else "● ", False: "□ " if t == "checkbutton" else "○ "}.get(on, "  ")
            bg = c.create_rectangle(14, y, pw - 12, y + s.ROW, fill=LCD, outline="", tags=tag)
            fg = [c.create_text(20, y + s.ROW / 2, text=mark + sub.entrycget(i, "label"), anchor="w", fill=INK,
                                font=(MONO, 10), tags=tag)]
            if t == "cascade":
                fg.append(c.create_text(pw - 24, y + s.ROW / 2, text="›", fill=INK, font=(MONO, 11, "bold"), tags=tag))
            c.tag_bind(tag, "<Enter>", lambda _, bg=bg, fg=fg: [c.itemconfig(bg, fill=INK)]
                       + [c.itemconfig(x, fill=LCD) for x in fg])
            c.tag_bind(tag, "<Leave>", lambda _, bg=bg, fg=fg: [c.itemconfig(bg, fill=LCD)]
                       + [c.itemconfig(x, fill=INK) for x in fg])
            c.tag_bind(tag, "<Button-1>", lambda _, i=i: s.tap(sub, i, title, cy, back))
            s.rows.append(i)
            y += s.ROW
        sw, sh = p.winfo_screenwidth(), p.winfo_screenheight()
        right = s.x + s.W + 4 + pw < sw
        px = s.x + s.W + 4 if right else s.x - pw - 4
        py = max(8, min(s.y + cy - 14, s.y + s.h - ph, sh - ph - 16))   # не ниже корпуса меню
        if fresh:                                          # выезжает из-за корпуса
            slide(p, px + (-40 if right else 40), py, px, py)
            s.top.lift()
        else:
            p.geometry(f"+{px}+{py}")

    def tap(s, sub, i, title, cy, back):
        t = sub.type(i)
        if t == "cascade":
            s.show(sub.nametowidget(sub.entrycget(i, "menu")), sub.entrycget(i, "label"), cy, back + [(sub, title)])
        elif t in ("checkbutton", "radiobutton"):          # переключили — экран остаётся, отметки обновляются
            sub.invoke(i)
            s.show(sub, title, cy, back)
        else:
            s.pick(sub, i)


# ---------- повседневные окна (настройки, «Душа», журнал): графитовый корпус + виджеты в его стиле ----------
GR = SHELL["graphite"]
DIM = "#a8a397"                                    # второстепенные надписи на графите


class Win:
    """Окно-девайс под содержимое: наполняешь .body, потом .done() — корпус обтянет его по размеру."""
    def __init__(s, master, title, kind="graphite"):
        s.kind, s.title = kind, title
        s.top = tk.Toplevel(master)
        s.top.title(title)
        s.body = tk.Frame(s.top, bg=SHELL[kind][0])

    def done(s):
        s.top.update_idletasks()
        w, h = s.body.winfo_reqwidth() + 48, s.body.winfo_reqheight() + 84
        d = s.d = Device(s.top, w, h, s.kind, radius=22)
        klodik(d.c, 24, 20, 2)
        d.c.create_text(64, 30, text=s.title, anchor="w", fill=d.label, font=(UI, 12))
        d.key(w - 58, 16, 36, 28, "✕", s.top.destroy, color=d.mold, slab="#161514", fg=CAP, size=9)
        d.c.create_window(24, 60, anchor="nw", window=s.body)
        s.body.tkraise()
        d.center()
        return s.top


def heading(parent, text, bg=GR[0], fg=CAP):
    lab = tk.Label(parent, text=text, bg=bg, fg=fg, font=(UI, 11), anchor="w")
    lab.pack(anchor="w", pady=(8, 3))
    return lab


def note(parent, text, wrap=420, bg=GR[0], fg=DIM):
    lab = tk.Label(parent, text=text, bg=bg, fg=fg, font=(UI, 9), wraplength=wrap, justify="left")
    lab.pack(anchor="w", pady=(4, 0))
    return lab


def screen(widget, **kw):
    """Список/текст/надпись на «экранчике»: стекло LCD, рамка-bezel, моно-шрифт."""
    return widget(font=(MONO, 9), bg=LCD, fg=INK, relief="flat", bd=0, highlightthickness=8,
                  highlightbackground=BEZEL, highlightcolor=BEZEL, **kw)


def screen_list(parent, width, height):
    return screen(lambda **k: tk.Listbox(parent, width=width, height=height, selectbackground=INK,
                                         selectforeground=LCD, activestyle="none", **k))


def segments(parent, options, var, command=None, kind="graphite", cols=None):
    """Выбор клавишами-сегментами: выбранная — кобальт. Короткие — в строку, длинные — столбцами."""
    shell, mold, hi, _ = SHELL[kind]
    row = tk.Frame(parent, bg=shell)
    row.pack(anchor="w", fill="x", pady=(0, 6))
    horiz = sum(len(v) for _, v in options) <= 44
    cols = cols or (len(options) if horiz else 2 if len(options) > 4 else 1)
    for n, (k, v) in enumerate(options):
        b = tk.Radiobutton(row, text=v, value=k, variable=var, indicatoron=False, relief="flat", bd=0, offrelief="flat",
                           bg=mold, fg="white", selectcolor=COBALT, activebackground=hi, activeforeground="white",
                           font=(UI, 10), padx=12, pady=5, cursor="hand2", anchor="w",
                           command=(lambda k=k: command(k)) if command else None)
        b.grid(row=n // cols, column=n % cols, sticky="w" if horiz else "we", padx=(0, 6), pady=2)
    return row


class Toggle(tk.Canvas):
    """Тумблер: дорожка-bezel, ручка-колпачок; включено — дорожка кобальт, ручка справа. Подпись рядом."""
    def __init__(s, parent, text, var, command=None, kind="graphite"):
        import tkinter.font as tkfont
        w = 58 + tkfont.Font(family=UI, size=10).measure(text)
        super().__init__(parent, width=w, height=30, bg=SHELL[kind][0], highlightthickness=0, cursor="hand2")
        s.text, s.var, s.command = text, var, command
        s.bind("<Button-1>", lambda _: s.invoke())
        s.draw()

    def invoke(s):
        s.var.set(not s.var.get())
        s.draw()
        if s.command:
            s.command()

    def draw(s):
        s.delete("all")
        on = bool(s.var.get())
        rrect(s, 0, 6, 42, 26, 10, fill=COBALT if on else BEZEL, outline="")
        x = 30 if on else 12
        rrect(s, x - 10, 5, x + 10, 27, 8, fill=CAP_SHADOW, outline="")
        rrect(s, x - 10, 3, x + 10, 24, 8, fill=CAP, outline="")
        s.create_text(54, 15, text=s.text, anchor="w", fill=CAP if on else DIM, font=(UI, 10))


def toggle(parent, text, var, command=None, kind="graphite"):
    b = Toggle(parent, text, var, command, kind)
    b.pack(anchor="w", pady=2)
    return b


class Slider(tk.Canvas):
    """Ползунок: дорожка-bezel, заливка кобальтом, колпачок-ручка, число на маленьком экранчике.
    Значение — в var; отпускание (<ButtonRelease-1>) оставлено вызывающему коду."""
    def __init__(s, parent, var, a, b, length=300, kind="graphite"):
        super().__init__(parent, width=length + 52, height=30, bg=SHELL[kind][0], highlightthickness=0, cursor="hand2")
        s.var, s.a, s.b, s.L = var, a, b, length
        for ev in ("<Button-1>", "<B1-Motion>"):
            super().bind(ev, s._set, add="+")
        s.draw()

    def _set(s, e):
        s.var.set(round(s.a + (s.b - s.a) * max(0, min(1, (e.x - 11) / (s.L - 22)))))
        s.draw()

    def draw(s):
        s.delete("all")
        x = 11 + (s.L - 22) * (s.var.get() - s.a) / (s.b - s.a)
        rrect(s, 0, 9, s.L, 21, 6, fill=BEZEL, outline="")
        rrect(s, 3, 12, max(x, 9), 18, 3, fill=COBALT, outline="")
        rrect(s, x - 11, 6, x + 11, 28, 6, fill=CAP_SHADOW, outline="")
        rrect(s, x - 11, 4, x + 11, 24, 6, fill=CAP, outline="")
        rrect(s, s.L + 8, 4, s.L + 50, 26, 6, fill=LCD, outline="")
        s.create_text(s.L + 29, 15, text=str(s.var.get()), fill=INK, font=(MONO, 9, "bold"))


def slider(parent, var, a, b, length=300, kind="graphite"):
    sc = Slider(parent, var, a, b, length, kind)
    sc.pack(anchor="w", side="left", pady=2)
    return sc


def entry(parent, width, secret=False):
    """Поле ввода — светлая «лента», рамка загорается кобальтом при вводе."""
    return tk.Entry(parent, width=width, font=(UI, 11), show="•" if secret else "", relief="flat",
                    bg=CAP, fg=INK, insertbackground=INK, highlightthickness=2,
                    highlightbackground=CAP_SHADOW, highlightcolor=COBALT)


class Key(tk.Canvas):
    """Клавиша-виджет для обычной раскладки (pack/grid): колпачок на плите, нажимается на 4 px."""
    def __init__(s, parent, text, command, main=False, bg=GR[0]):
        import tkinter.font as tkfont
        w, h = tkfont.Font(family=UI, size=10).measure(text) + 28, 30
        super().__init__(parent, width=w, height=h + 5, bg=bg, highlightthickness=0, cursor="hand2")
        color, slab, fg = (COBALT, COBALT_SLAB, "white") if main else (CAP, CAP_SHADOW, INK)
        rrect(s, 0, 5, w, h + 5, 9, fill=slab, outline="")
        rrect(s, 0, 0, w, h, 9, fill=color, outline="", tags="cap")
        s.create_text(w / 2, h / 2, text=text, fill=fg, font=(UI, 10), tags="cap")
        s.command = command
        s.bind("<ButtonPress-1>", lambda _: s.move("cap", 0, 4))
        s.bind("<ButtonRelease-1>", lambda _: (s.move("cap", 0, -4), s.after(60, command)))

    def invoke(s):
        s.command()


def say(d, text, color=INK):
    """Строка состояния на экранчике (ошибки — тем же экраном, без всплывающих окон)."""
    lx1, ly1 = d.lcd_box[:2]
    d.c.delete("pitch", "status")
    d.c.create_text(lx1 + 22, ly1 + 74, text=text, anchor="nw", fill=color, font=(MONO, 12), tags="status",
                    width=d.lcd_box[2] - lx1 - 40)


def progress(d, frac, text=""):
    """Прогресс в экранчике: 20 ячеек, Клодик идёт по ним и «пинает» каждую."""
    c, (lx1, ly1, lx2, _, floor) = d.c, d.lcd_box
    c.delete("pitch", "pet", "cells", "status", "zz")
    cells, x0, cw = 20, lx1 + 16, (lx2 - lx1 - 32) / 20
    lit = int(frac * cells)
    for i in range(cells):
        c.create_rectangle(x0 + i * cw + 1, floor - 18, x0 + (i + 1) * cw - 2, floor - 4,
                           fill=INK if i < lit else INK_DIM, outline="", tags="cells")
    px = x0 + max(0, lit - 1) * cw - 30
    klodik(c, px, floor - 18 - 10 * 4 - 1, 4, legs=lit % 2)    # стоит на ячейках
    c.create_text(lx1 + 22, ly1 + 74, text=text, anchor="nw", fill=INK, font=(MONO, 12), tags="status")


if __name__ == "__main__":                         # предпросмотр: python -m klodik.device
    r = tk.Tk()
    dev = installer_view(r, lambda d, *a: [r.after(i * 120, progress, d, i / 20, f"Ставлю… {i * 5}%") for i in range(21)],
                         r.destroy)
    r.mainloop()
