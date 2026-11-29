"""«Карманный девайс» — дизайн-система окон Клодика (DESIGN.md): окно без рамки Windows — это корпус гаджета,
внутри экранчик-LCD, где живёт Клодик, аппаратные переключатели и клавиши, которые нажимаются.
Всё рисуется на Canvas: скругления — сглаженные многоугольники, объём — слои со сдвигом (без альфы и размытия)."""
import tkinter as tk

KEY = "#ff00fe"                                  # цвет-прозрачность вокруг корпуса
SHELL = {"orange": ("#d97757", "#9e4e33", "#f2a685", "#3a1f14"),   # корпус, литая тень, блик, надписи
         "graphite": ("#3a3936", "#242321", "#55534f", "#ece7dd")}
LCD, LCD_SHADE, INK, INK_DIM = "#a9b394", "#8e987a", "#1e2819", "#97a182"
CAP, CAP_SHADOW = "#ece7dd", "#b8b1a3"
COBALT, COBALT_SLAB = "#2c55d1", "#1c3a94"
BEZEL = "#2b2927"
UI = "Segoe UI Variable Text Semibold"        # shortcut: системный шрифт вместо Onest, пока Onest не вшит в exe
MONO = "Consolas"                              # shortcut: вместо JetBrains Mono, пока не вшит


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
    c.create_text(lx1 + 20, ly1 + 22, text="КЛОДИК", anchor="nw", fill=INK, font=(MONO, 28, "bold"))
    c.create_text(lx1 + 22, ly1 + 66, text="Помощник, который живёт\nвнизу экрана.", anchor="nw", fill=INK,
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


def say(d, text, color=INK):
    """Строка состояния на экранчике (ошибки — тем же экраном, без всплывающих окон)."""
    lx1, ly1 = d.lcd_box[:2]
    d.c.delete("pitch", "status")
    d.c.create_text(lx1 + 22, ly1 + 66, text=text, anchor="nw", fill=color, font=(MONO, 12), tags="status",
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
    c.create_text(lx1 + 22, ly1 + 66, text=text, anchor="nw", fill=INK, font=(MONO, 12), tags="status")


if __name__ == "__main__":                         # предпросмотр: python -m klodik.device
    r = tk.Tk()
    dev = installer_view(r, lambda d, *a: [r.after(i * 120, progress, d, i / 20, f"Ставлю… {i * 5}%") for i in range(21)],
                         r.destroy)
    r.mainloop()
