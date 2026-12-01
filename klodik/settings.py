"""Окно настроек Клодика (графитовый девайс, DESIGN.md): вкладки Голос, Характер, Мозг, Режимы, Память, Команды."""
from .common import *  # noqa: F401,F403
from . import device
from .device import heading, note, segments, toggle, slider, screen_list, entry, Key
from .apps import save_learned
from .voice import VOICES
from .pet_fun import PERSONAS
from .pet_pc import write_json, MODES
from .pet_smart import MEMORY
from .looks import paint2, HAT_LEVEL

HELP = """Позвать: «Клодик» (или зажми правый Ctrl). 20 секунд после команды — можно без имени.
Программы: открой Steam · закрой Дискорд · сверни/разверни/покажи окно · что можешь запустить
Окна: разгреби все окна (бульдозер) · закрой все окна · залезь на окно / слезь
Звук: громче / тише на 20 · выключи звук · пауза · следующий трек
Поиск: найди рецепт борща · найди файл отчёт · открой первый · открой загрузки · последняя загрузка
Дела: напомни завтра в 9 позвонить маме · засеки 5 минут · какие напоминания · отмени напоминание про маму
Список: запиши купить хлеб · что в списке · вычеркни хлеб · открой список
Счёт и язык: сколько будет 15% от 3400 · переведи доброе утро на английский
Буфер: переведи/сократи/исправь/объясни то, что скопировал · напечатай привет
Память: запомни, что я люблю… · что ты обо мне знаешь · забудь, что я… · итоги дня · утренняя сводка
Режимы: запомни режим работы: открой хром и фигму · режим работы · какие режимы
Комп: заблокируй · выключи комп через час (переспросит) · отмени выключение · что жрёт место
Игры: камень ножницы бумага · угадай число · викторина · лови печеньки · сколько я сегодня играл
Характер: будь дерзким / пиратом / как Джарвис / добрым · потанцуй · надень корону · включи снег
Голос: говори тише/громче · смени голос на Руслана · молчи · говори вслух · подстройся под мой голос
Ещё: покорми · мячик · позови друга · сфоткай · как там комп · иди спать · ко мне"""
BG = device.GR[0]


def open_settings(p):
    if getattr(p, "settings_win", None) and p.settings_win.winfo_exists():
        return p.settings_win.lift()
    win = device.Win(p.root, "Настройки")
    tabs, pages = tk.StringVar(win.top, value="Голос"), {}
    win.top.tabs_var = tabs                          # держим ссылку: иначе переменная умрёт и вкладка «погаснет»
    names = ("Голос", "Характер", "Мозг", "Режимы", "Память", "Команды")
    segments(win.body, [(n, n) for n in names], tabs, lambda n: pages[n].tkraise(), cols=6)
    stack = tk.Frame(win.body, bg=BG)
    stack.pack(fill="both", expand=True, pady=(6, 0))

    def tab(name):                                   # все вкладки в одной клетке — окно по размеру самой большой
        f = pages[name] = tk.Frame(stack, bg=BG)
        f.grid(row=0, column=0, sticky="nsew")
        return f

    # Голос
    f = tab("Голос")
    toggle(f, "Слушать «Клодик» (микрофон, офлайн)", p.listen_var, lambda: p.set_listen(p.listen_var.get()))
    toggle(f, "Говорить вслух", p.tts_var, lambda: p.set_tts(p.tts_var.get()))
    heading(f, "Голос Клодика")
    segments(f, list(VOICES.items()), p.voice_var, p.set_voice)
    heading(f, "Громкость голоса")
    row = tk.Frame(f, bg=BG)
    row.pack(anchor="w")
    slider(row, p.vol_var, 10, 100, 280).bind("<ButtonRelease-1>", lambda e: p.set_volume(p.vol_var.get()))
    Key(f, "Подстроить уши под мой голос", p.calibrate).pack(anchor="w", pady=(12, 0))
    note(f, "Говорить без имени: зажми правый Ctrl.")

    # Характер
    f = tab("Характер")
    heading(f, "Характер")
    segments(f, [(k, v[0]) for k, v in PERSONAS.items()], p.persona_var, p.set_persona)
    heading(f, "Гардероб")
    row = tk.Frame(f, bg=BG)
    row.pack(fill="x")
    fit = tk.Canvas(row, width=W, height=H, bg=device.LCD, highlightthickness=8, highlightbackground=device.BEZEL)
    fit.pack(side="left", anchor="n", padx=(0, 10))
    right = tk.Frame(row, bg=BG)
    right.pack(side="left", fill="x", expand=True)
    segments(right, list(HATS.items()), p.hat_var, p.set_hat)

    def try_on(*_):                                  # примерочная: Клодик в выбранной вещи; закрытая — силуэт
        fit.delete("all")
        hat = p.hat_var.get()
        if hat == "auto" and hasattr(p, "hat_now"):
            hat = p.hat_now()
        paint2(fit, OX + 8, H - 10 * C + 4, {"hat": hat, "ground": True, "eyes": "happy", "mouth": "smile"})
        need, lvl = HAT_LEVEL.get(hat, 0), getattr(p, "soul", {}).get("level", 1)
        if need > lvl:
            for item in fit.find_all():
                fit.itemconfig(item, fill=device.INK_DIM)
            fit.create_text(W / 2 + 8, 20, text=f"с {need} ур.", fill=device.INK, font=(device.MONO, 9, "bold"))
    try_on()
    win.top.fit_trace = p.hat_var.trace_add("write", try_on)
    win.top.bind("<Destroy>", lambda e: e.widget is win.top and p.hat_var.trace_remove("write", win.top.fit_trace))

    # Мозг
    f = tab("Мозг")
    heading(f, "Чем Клодик болтает")
    segments(f, list(BRAINS.items()), p.brain_var, p.set_brain, cols=1)
    note(f, "Команды (открыть, напомнить, посчитать…) работают без ИИ и без интернета.")

    # Режимы
    f = tab("Режимы")
    heading(f, "Режимы: одна фраза — несколько команд")
    lb = screen_list(f, 70, 8)
    lb.pack(fill="x")

    def fill_modes():
        lb.delete(0, "end")
        for k, v in p.modes.items():
            lb.insert("end", f"{k}…  →  {v}")
    fill_modes()

    def del_mode():
        sel = lb.curselection()
        if sel:
            del p.modes[list(p.modes)[sel[0]]]
            write_json(MODES, p.modes)
            fill_modes()
    Key(f, "Удалить выбранный", del_mode).pack(anchor="w", pady=6)
    row = tk.Frame(f, bg=BG)
    row.pack(fill="x", pady=(6, 0))
    name, cmds = entry(row, 12), entry(row, 36)
    name.insert(0, "название")
    cmds.insert(0, "открой steam, открой discord")
    name.pack(side="left")
    cmds.pack(side="left", padx=6)
    Key(row, "Добавить", lambda: (p.save_mode(name.get(), cmds.get()), fill_modes()), main=True).pack(side="left")

    # Память
    f = tab("Память")
    heading(f, "Что я знаю о тебе")
    mem = screen_list(f, 70, 7)
    mem.pack(fill="x")
    heading(f, "Выученные фразы (как я тебя понимаю)")
    lrn = screen_list(f, 70, 5)
    lrn.pack(fill="x")

    def fill_mem():
        mem.delete(0, "end")
        for x in p.memory:
            mem.insert("end", x["fact"])
        lrn.delete(0, "end")
        for k, v in p.learned.items():
            lrn.insert("end", f"«{k}» → {v}")
    fill_mem()

    def del_fact():
        sel = mem.curselection()
        if sel:
            p.memory.pop(sel[0])
            write_json(MEMORY, p.memory)
            fill_mem()

    def del_learned():
        sel = lrn.curselection()
        if sel:
            p.learned.pop(list(p.learned)[sel[0]])
            p._vocab = None
            save_learned(p.learned)
            fill_mem()
    row = tk.Frame(f, bg=BG)
    row.pack(anchor="w", pady=6)
    Key(row, "Забыть факт", del_fact).pack(side="left")
    Key(row, "Забыть фразу", del_learned).pack(side="left", padx=6)

    # Команды
    f = tab("Команды")
    t = device.screen(lambda **k: tk.Text(f, width=86, height=19, wrap="word", **k))
    t.insert("1.0", HELP)
    t.config(state="disabled")
    t.pack(fill="both", expand=True, pady=(6, 0))

    pages["Голос"].tkraise()
    p.settings_win = win.done()
    return p.settings_win
