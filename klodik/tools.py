"""«Руки» Клодика: реестр инструментов. У каждого — категория риска из policy.json, описание для ИИ-плана,
выполнение и (где можно) откат. Всё через штатные средства Windows; системные и защитные вещи не трогаем."""
import glob as _glob

from .common import *  # noqa: F401,F403

# Первое звено конвейера: только читающие команды (Get-Credential спрашивает пароль — не она)
READ_FIRST = re.compile(r"^(?:Get-(?!Credential\b)\w+|Test-\w+|Resolve-DnsName|ipconfig(?:\s+/all)?|systeminfo|whoami|"
                        r"ping|tracert|nslookup|tasklist|driverquery|netstat|wmic\s+\w+\s+get)(?:\s|$)", re.I)
# Следующие звенья (после |): только сортировка/фильтр/вывод на экран, никакого Out-File, ForEach-Object, iex
READ_NEXT = re.compile(r"^(?:Select-Object|Select|Sort-Object|Sort|Where-Object|Where|Measure-Object|Measure|"
                       r"Group-Object|Format-Table|Format-List|ft|fl|Out-String|ConvertTo-Json|ConvertTo-Csv|"
                       r"Select-String|findstr)(?:\s|$)", re.I)
# Всё, что может запустить ещё что-то или записать: цепочки, перенаправления, скобки и блоки кода, экранирование
SHELL_META = re.compile(r"[;&<>(){}`\r\n]|\|\|")


def is_readonly(cmd):
    """Без спроса — только если ВСЯ команда читающая, а не просто начинается с Get-."""
    cmd = cmd.strip()
    if not cmd or SHELL_META.search(cmd):
        return False
    first, *rest = [p.strip() for p in cmd.split("|")]
    return bool(READ_FIRST.match(first)) and all(READ_NEXT.match(p) for p in rest)
DANGER = re.compile(r"Remove-Item|rm\s|del\s|rd\s|rmdir|format|diskpart|bcdedit|reg\s+delete|Set-MpPreference|"
                    r"netsh\s+advfirewall|Stop-Service|sc\s+(?:stop|delete)|shutdown|Clear-|Disable-", re.I)


def ps(cmd, timeout=60):
    r = run_quiet(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + cmd],
                  encoding="utf-8", errors="replace", timeout=timeout)
    return (r.stdout or "").strip(), (r.stderr or "").strip(), r.returncode


# --- громкость (pycaw: точный процент) ---
def _endpoint():
    import comtypes
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    comtypes.CoInitialize()
    dev = AudioUtilities.GetSpeakers()
    return cast(getattr(dev, "_dev", dev).Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def get_volume():
    try:
        return round(_endpoint().GetMasterVolumeLevelScalar() * 100)
    finally:
        com_done()


def set_volume(percent):
    try:
        _endpoint().SetMasterVolumeLevelScalar(max(0, min(100, float(percent))) / 100, None)
    finally:
        com_done()


def get_brightness():
    out, err, _ = ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop).CurrentBrightness")
    if not out.strip().isdigit():
        raise RuntimeError("у этого монитора нет управления яркостью из Windows (обычно так у внешних мониторов)")
    return int(out.split()[0])


def set_brightness(percent):
    get_brightness()
    _, err, code = ps(f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods)"
                      f".WmiSetBrightness(1,{int(max(0, min(100, float(percent))))}) | Out-Null")
    if code:
        raise RuntimeError(err[:120] or "не удалось")


PLANS = {"balanced": "SCHEME_BALANCED", "high": "SCHEME_MIN", "saver": "SCHEME_MAX"}   # MIN = макс. производительность


def get_power_plan():
    out, _, _ = ps("powercfg /getactivescheme")
    m = re.search(r"([0-9a-f-]{36})", out)
    return m[1] if m else None


def set_power_plan(plan):
    target = PLANS.get(plan, plan)
    r = run_quiet(["powercfg", "/setactive", target], timeout=20)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout or "план не найден").strip()[:120])


THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def get_theme():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, THEME_KEY) as k:
        return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"


def set_theme(mode):
    import winreg
    v = 1 if mode == "light" else 0
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, THEME_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "AppsUseLightTheme", 0, winreg.REG_DWORD, v)
        winreg.SetValueEx(k, "SystemUsesLightTheme", 0, winreg.REG_DWORD, v)


def winget_find(name):
    r = run_quiet(["winget", "search", "--accept-source-agreements", name], encoding="utf-8", errors="replace", timeout=60)
    for line in (r.stdout or "").splitlines():
        cols = re.split(r"\s{2,}", line.strip())
        if len(cols) >= 3 and "." in cols[1] and not line.startswith(("-", "Name", "Имя")):
            return cols[0], cols[1], cols[-1]              # имя, id, источник
    return None


def autostart():
    import winreg
    out = []
    for hive, path in ((winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
                       (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run")):
        try:
            with winreg.OpenKey(hive, path) as k:
                i = 0
                while True:
                    try:
                        out.append(winreg.EnumValue(k, i)[0])
                        i += 1
                    except OSError:
                        break
        except OSError:
            pass
    out += [os.path.splitext(os.path.basename(f))[0] for f in _glob.glob(os.path.join(special_dir(0x07), "*.lnk"))]
    return out


def temp_junk(days=2):
    """Временные файлы старше N дней: (путь, размер)."""
    lim, out = time.time() - days * 86400, []
    for root, _, files in os.walk(os.environ.get("TEMP", "")):
        for f in files:
            p = os.path.join(root, f)
            try:
                st = os.stat(p)
                if st.st_mtime < lim:
                    out.append((p, st.st_size))
            except OSError:
                pass
        if len(out) > 3000:
            break
    return out


def internet():
    r = run_quiet(["ping", "-n", "2", "-w", "1500", "8.8.8.8"], encoding="oem", errors="replace", timeout=15)
    ok_ip = "TTL=" in (r.stdout or "")
    try:
        urllib.request.urlopen("https://www.google.com/generate_204", timeout=6)
        ok_web = True
    except OSError:
        ok_web = False
    ms = re.findall(r"=(\d+)\s*мс|time[=<](\d+)ms", r.stdout or "")
    return ok_ip, ok_web, ms


ERRORISH = re.compile(r"Traceback|Exception|\bError\b|ошибк|не удалось|failed|is not recognized|не является", re.I)


def verify(command, cwd=None, timeout=90):
    """Повторить то, что падало: (ушла ли ошибка, хвост вывода). Падение = код возврата ≠ 0 или текст ошибки."""
    cwd = os.path.expandvars(str(cwd or "")) or None
    if cwd and not os.path.isdir(cwd):
        raise RuntimeError(f"нет папки {cwd}")
    r = run_quiet(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + command],
                  cwd=cwd, encoding="utf-8", errors="replace", timeout=timeout)
    out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    return r.returncode == 0 and not ERRORISH.search(r.stderr or ""), out[-600:]


def winget_upgrades():
    """Что можно обновить: [(имя, id, было, станет)]."""
    r = run_quiet(["winget", "upgrade", "--accept-source-agreements"], encoding="utf-8", errors="replace", timeout=120)
    out = []
    for line in (r.stdout or "").splitlines():
        cols = re.split(r"\s{2,}", line.strip())
        if len(cols) >= 4 and "." in cols[1] and re.match(r"[\d<]", cols[2]) and not line.startswith(("-", "Name", "Имя")):
            out.append(tuple(cols[:4]))
    return out


def winget_upgrade(name=""):
    """Обновить одну программу (по имени) или все. Возвращает короткий итог."""
    if name:
        found = winget_find(name)
        if not found:
            raise RuntimeError(f"в winget нет «{name}»")
        args = ["--id", found[1], "-e"]
    else:
        args = ["--all"]
    r = run_quiet(["winget", "upgrade", *args, "--silent", "--accept-source-agreements", "--accept-package-agreements"],
                  encoding="utf-8", errors="replace", timeout=3600)
    tail = [x for x in (r.stdout or "").splitlines() if x.strip()][-1:] or ["готово"]
    if r.returncode and "No applicable" not in (r.stdout or "") and "Не найдено" not in (r.stdout or ""):
        raise RuntimeError(tail[0][:150])
    return tail[0][:150]


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_off(name):
    """Убрать из автозапуска (свой раздел реестра или ярлык «Автозагрузки»). → функция отката.
    Общий для всех пользователей раздел (HKLM) требует администратора — его не трогаю, только подскажу."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        i = 0
        while True:
            try:
                n, v, typ = winreg.EnumValue(k, i)
            except OSError:
                break
            if n.lower() == name.lower():
                winreg.DeleteValue(k, n)

                def undo(n=n, v=v, typ=typ):
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k2:
                        winreg.SetValueEx(k2, n, 0, typ, v)
                return undo
            i += 1
    for f in _glob.glob(os.path.join(special_dir(0x07), "*.lnk")):
        if os.path.splitext(os.path.basename(f))[0].lower() == name.lower():
            keep = os.path.join(DATA_DIR, "backups", "startup")
            os.makedirs(keep, exist_ok=True)
            dst = os.path.join(keep, os.path.basename(f))
            shutil.move(f, dst)
            return lambda: shutil.move(dst, f)
    if name.lower() in (x.lower() for x in autostart()):
        raise RuntimeError(f"«{name}» в общем автозапуске для всех пользователей — нужен администратор; "
                           "выключи в «Диспетчер задач → Автозагрузка»")
    raise RuntimeError(f"«{name}» нет в автозапуске")


SORT_KINDS = {"Фото": (".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp"),
              "Видео": (".mp4", ".mkv", ".mov", ".avi", ".webm"), "Архивы": (".zip", ".rar", ".7z", ".tar", ".gz"),
              "Документы": (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".pptx", ".csv", ".odt", ".rtf"),
              "Программы": (".exe", ".msi"), "Музыка": (".mp3", ".wav", ".flac", ".ogg", ".m4a"),
              "Торренты": (".torrent",), "Образы": (".iso", ".img")}


def sort_folder(folder):
    """Файлы из корня папки → в подпапки по типу. Недокачанное и неизвестное не трогаю, ничего не удаляю.
    → [(откуда, куда)] сделанных переносов (для отката)."""
    done = []
    for f in os.listdir(folder):
        p = os.path.join(folder, f)
        ext = os.path.splitext(f)[1].lower()
        kind = next((k for k, exts in SORT_KINDS.items() if ext in exts), None)
        if not kind or not os.path.isfile(p):
            continue
        dst = os.path.join(folder, kind, f)
        if os.path.exists(dst):
            stem, e = os.path.splitext(f)
            dst = os.path.join(folder, kind, f"{stem} ({time.strftime('%Y%m%d%H%M%S')}){e}")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            shutil.move(p, dst)
            done.append((p, dst))
        except OSError:                                     # файл открыт/качается — пропускаю
            pass
    return done


def find_window(name):
    from .winapi import list_windows
    name = name.lower().replace(".exe", "")
    return next((w for w in list_windows() if name in w["proc"].lower() or name in w["title"].lower()), None)


def monitors():
    """Прямоугольники мониторов слева направо."""
    out = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wt.RECT), ctypes.c_double)
    cb = proc(lambda h, dc, r, _: out.append((r.contents.left, r.contents.top, r.contents.right, r.contents.bottom)) or 1)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, cb, 0)
    return sorted(out)


def window(name, do):
    """Окно программы: показать / развернуть / свернуть / закрыть / на следующий монитор. → откат или None."""
    from .uia import target_window
    u = ctypes.windll.user32
    w = find_window(name) if name else target_window()     # без имени — окно владельца, а не облачко Клодика
    h = w["hwnd"] if w else None
    if not h:
        raise RuntimeError(f"окна «{name}» не нашёл — открыть: «открой {name}»")
    title = w["title"] if w else "активное окно"
    if do == "close":
        u.PostMessageW(h, 0x0010, 0, 0)                     # WM_CLOSE — программа сама спросит про несохранённое
        return f"закрыл «{title}»", None
    if do == "min":
        u.ShowWindow(h, 6)
        return f"свернул «{title}»", lambda: u.ShowWindow(h, 9)
    if do == "max":
        u.ShowWindow(h, 3)
        return f"развернул «{title}»", lambda: u.ShowWindow(h, 9)
    if do == "next_monitor":
        mons = monitors()
        if len(mons) < 2:
            raise RuntimeError("монитор один — переносить некуда")
        r = wt.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        cx = (r.left + r.right) // 2
        i = next((i for i, m in enumerate(mons) if m[0] <= cx < m[2]), 0)
        m = mons[(i + 1) % len(mons)]
        u.ShowWindow(h, 9)
        u.SetWindowPos(h, 0, m[0] + 40, m[1] + 40, 0, 0, 0x0015)
        u.ShowWindow(h, 3)
        old = (r.left, r.top)
        return f"перенёс «{title}» на монитор {(i + 1) % len(mons) + 1}", \
            lambda: (u.ShowWindow(h, 9), u.SetWindowPos(h, 0, old[0], old[1], 0, 0, 0x0015))
    u.ShowWindow(h, 9)                                      # focus
    u.SetForegroundWindow(h)
    return f"показал «{title}»", None


MEDIA_KEYS = {"play_pause": 0xB3, "next": 0xB0, "prev": 0xB1, "stop": 0xB2}


def media(do):
    vk = MEDIA_KEYS.get(do)
    if not vk:
        raise RuntimeError("умею: play_pause, next, prev, stop")
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
    return {"play_pause": "пауза/играть", "next": "следующий трек", "prev": "предыдущий трек", "stop": "стоп"}[do]


def unmute():
    e = _endpoint()
    try:
        was = bool(e.GetMute())
        e.SetMute(0, None)
        if e.GetMasterVolumeLevelScalar() < 0.05:
            e.SetMasterVolumeLevelScalar(0.3, None)
        return was
    finally:
        del e
        com_done()


def elevated(cmd):
    """Одна команда от администратора: Windows сама покажет окно UAC — разрешение на каждое действие, не навсегда."""
    _, err, code = ps("Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
                      f"'-NoProfile','-Command','{cmd}'", timeout=300)
    if code:
        raise RuntimeError("не разрешили запуск от администратора" if "cancel" in err.lower() or "отмен" in err.lower()
                           else err[:150] or "не вышло")


def fix_network():
    for args in (["ipconfig", "/flushdns"], ["ipconfig", "/release"], ["ipconfig", "/renew"]):
        run_quiet(args, timeout=60)
    ok_ip, ok_web, _ = internet()
    return "сеть ожила" if ok_web else "адрес обновил, но сайты всё ещё не открываются" if ok_ip else "интернета всё ещё нет"


SETTINGS = {"sound": "ms-settings:sound", "microphone": "ms-settings:privacy-microphone", "network": "ms-settings:network",
            "bluetooth": "ms-settings:bluetooth", "display": "ms-settings:display", "update": "ms-settings:windowsupdate",
            "apps": "ms-settings:appsfeatures", "startup": "ms-settings:startupapps", "printers": "ms-settings:printers",
            "camera": "ms-settings:privacy-webcam", "storage": "ms-settings:storagesense"}


def run_script(code, daily=""):
    """Скрипт PowerShell: сохранить в папку Клодика и запустить (или поставить на каждый день в ЧЧ:ММ)."""
    folder = os.path.join(DATA_DIR, "scripts")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime("%Y%m%d-%H%M%S") + ".ps1")
    open(path, "w", encoding="utf-8-sig").write(code)
    if daily:
        if not re.fullmatch(r"\d{1,2}:\d{2}", daily):
            raise RuntimeError("время — в виде 09:30")
        name = "Klodik " + os.path.basename(path)[:-4]
        r = run_quiet(["schtasks", "/Create", "/F", "/SC", "DAILY", "/ST", daily.zfill(5), "/TN", name, "/TR",
                       f'powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{path}"'],
                      encoding="oem", errors="replace", timeout=30)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout).strip()[:150])
        return f"скрипт каждый день в {daily} ({path})", lambda: run_quiet(["schtasks", "/Delete", "/F", "/TN", name])
    r = run_quiet(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path], encoding="utf-8",
                  errors="replace", timeout=300)
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    if r.returncode:
        raise RuntimeError(out[-200:] or "скрипт упал")
    return (out[-250:] or "скрипт выполнен") + f" ({path})", None


# Инструменты для ИИ-плана: имя → (действие для политики, описание и аргументы)
TOOLS = {
    "command": ("open", "выполнить обычную команду Клодика текстом, например «открой steam», «сверни окна», "
                        "«напомни через 10 минут…»: {\"text\": \"...\"}"),
    "set_volume": ("volume", "громкость системы в процентах: {\"percent\": 30}"),
    "set_brightness": ("brightness", "яркость экрана (ноутбук) в процентах: {\"percent\": 60}"),
    "power_plan": ("change_system_settings", "схема питания: {\"plan\": \"balanced|high|saver\"}"),
    "theme": ("change_system_settings", "тема Windows: {\"mode\": \"dark|light\"}"),
    "install_app": ("install", "установить программу через winget: {\"name\": \"...\"}"),
    "uninstall_app": ("uninstall", "удалить программу через winget: {\"name\": \"...\"}"),
    "list_autostart": ("pc_info", "показать автозапуск (только показ): {}"),
    "clean_temp": ("delete_file", "убрать в корзину временные файлы старше 2 дней: {}"),
    "internet_check": ("pc_info", "проверить интернет и пинг: {}"),
    "flush_dns": ("network_changes", "сбросить кэш DNS: {}"),
    "powershell": ("shell", "команда PowerShell с объяснением (только если других инструментов нет): "
                            "{\"command\": \"...\", \"why\": \"...\"}"),
    "pc_summary": ("pc_info", "сводка по ПК: загрузка, память, диск, видеокарта: {}"),
    "recycle": ("delete_file", "убрать файл или папку В КОРЗИНУ (можно вернуть): {\"path\": \"...\"}"),
    "edit_file": ("edit_file", "исправить текстовый файл/код: заменить точный кусок (копия сохранится, можно откатить): "
                               "{\"path\": \"...\", \"find\": \"точный старый текст\", \"replace\": \"новый текст\"}"),
    "kill_process": ("kill", "закрыть зависшую программу по имени процесса: {\"name\": \"chrome.exe\"}"),
    "open_url": ("url", "открыть ссылку в браузере: {\"url\": \"https://...\"}"),
    "verify": ("shell", "ПРОВЕРКА последним шагом починки: снова запустить то, что падало, и убедиться, что ошибки "
                        "нет (если осталась — попробую иначе): {\"command\": \"python main.py\", \"cwd\": \"папка\"}"),
    "update_apps": ("install", "обновить программы через winget — одну по имени или все (пусто): {\"name\": \"\"}"),
    "autostart_off": ("autostart", "убрать программу из автозапуска, чтобы Windows грузилась быстрее (можно вернуть): "
                                   "{\"name\": \"имя из списка автозапуска\"}"),
    "sort_folder": ("move_file", "разложить файлы папки по подпапкам (Фото, Видео, Документы…), ничего не удаляет: "
                                 "{\"path\": \"...\"}"),
    "window": ("focus", "окно программы: {\"name\": \"discord\", \"do\": \"focus|max|min|close|next_monitor\"}"),
    "media": ("media", "музыка/видео: {\"do\": \"play_pause|next|prev|stop\"}"),
    "unmute": ("volume", "включить звук, если он выключен или на нуле: {}"),
    "restart_audio": ("change_system_settings", "перезапустить службу звука Windows (Windows спросит администратора): {}"),
    "fix_network": ("network_changes", "оживить сеть: сбросить DNS и заново получить адрес: {}"),
    "reset_network": ("network_reset", "глубокий сброс сети Windows (winsock; спросит администратора, потом перезагрузка): {}"),
    "open_settings": ("open", "открыть раздел настроек Windows: {\"page\": \"sound|microphone|camera|network|bluetooth|"
                              "display|update|apps|startup|printers|storage\"}"),
    "run_script": ("shell", "написать и выполнить скрипт PowerShell, когда других инструментов нет (код покажу "
                            "владельцу); daily — каждый день в это время: {\"code\": \"...\", \"daily\": \"\"}"),
    "send_mail": ("send", "отправить письмо с почты владельца (покажу текст и спрошу «да»): "
                          "{\"to\": \"адрес@почта\", \"subject\": \"...\", \"text\": \"...\"}"),
    "ui_click": ("ui", "нажать кнопку/пункт/галочку в активном окне по её имени (сначала посмотри ui_elements): "
                       "{\"name\": \"Сохранить\", \"window\": \"программа или пусто\"}"),
    "ui_type": ("ui", "вписать текст в поле активного окна по имени поля (из ui_elements): {\"name\": \"Поиск\", "
                      "\"text\": \"...\", \"window\": \"\"}"),
}


def tool_action(name, args):
    """Категория для политики (для PowerShell — по самой команде: чтение сразу, опасное — с подтверждением)."""
    if name in ("verify", "run_script"):
        return "anything_hard_to_undo" if DANGER.search(str(args.get("command") or args.get("code") or "")) else "shell"
    if name == "powershell":
        cmd = str(args.get("command", ""))
        if DANGER.search(cmd):
            return "anything_hard_to_undo"
        return "pc_info" if is_readonly(cmd) else "shell"
    return TOOLS.get(name, ("anything_hard_to_undo",))[0]
