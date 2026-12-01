"""«Восстанови рабочее место»: раз в 5 минут запоминаю открытые программы (путь exe) и папки Проводника.
При запуске Клодика прошлый снимок становится «до перезагрузки» — после отключения света или ребута открываю то,
чего сейчас нет (после «да»). Только локально; системное, игры-лаунчеры не трогаю — только то, что было открыто."""
from .common import *  # noqa: F401,F403

NOW = os.path.join(DATA_DIR, "workspace.json")
PREV = os.path.join(DATA_DIR, "workspace_prev.json")
SKIP = {"explorer.exe", "pythonw.exe", "python.exe", "applicationframehost.exe", "systemsettings.exe", "textinputhost.exe",
        "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe", "lockapp.exe", "klodik.exe",
        "ollama app.exe", "ollama.exe", "taskmgr.exe", "conhost.exe", "openconsole.exe", "werfault.exe"}


def snapshot():
    """{"apps": [{"exe", "title"}], "folders": [путь], "t"} — что сейчас открыто."""
    import psutil
    from .winapi import list_windows
    apps, seen = [], set()
    for w in list_windows():
        if not w["title"] or w["proc"].lower() in SKIP:
            continue
        pid = wt.DWORD()
        u32.GetWindowThreadProcessId(w["hwnd"], ctypes.byref(pid))
        try:
            exe = psutil.Process(pid.value).exe()
        except (psutil.Error, OSError):
            continue
        low = exe.lower()
        if low in seen or "\\windows\\system32\\" in low or "\\windowsapps\\" in low:
            continue
        seen.add(low)
        apps.append({"exe": exe, "title": w["title"][:60]})
    out = run_quiet(["powershell", "-NoProfile", "-Command",
                     "[Console]::OutputEncoding=[Text.Encoding]::UTF8;(New-Object -ComObject Shell.Application).Windows() | "
                     "ForEach-Object { try { $_.Document.Folder.Self.Path } catch {} }"],
                    encoding="utf-8", errors="replace", timeout=20).stdout or ""
    folders = sorted({x.strip() for x in out.splitlines() if os.path.isdir(x.strip())})
    return {"apps": apps, "folders": folders, "t": time.time()}


def save(snap):
    if snap["apps"] or snap["folders"]:
        json.dump(snap, open(NOW, "w", encoding="utf-8"), ensure_ascii=False)


def rotate():
    """Клодик запустился: последний снимок прошлой сессии — это «рабочее место до перезагрузки»."""
    if os.path.exists(NOW):
        os.replace(NOW, PREV)


def missing(current):
    """Что было открыто (до перезагрузки и в этой сессии), а сейчас нет."""
    want = {"apps": {}, "folders": set()}
    for path in (PREV, NOW):
        try:
            d = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for a in d.get("apps", []):
            want["apps"][a["exe"].lower()] = a
        want["folders"] |= set(d.get("folders", []))
    have_apps = {a["exe"].lower() for a in current["apps"]}
    apps = [a for k, a in want["apps"].items() if k not in have_apps and os.path.exists(a["exe"])]
    folders = sorted(f for f in want["folders"] - set(current["folders"]) if os.path.isdir(f))
    return apps, folders
