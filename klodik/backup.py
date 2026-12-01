"""Автобэкап важных папок: раз в день докопирую новое и изменённое на другой диск или флешку. Только добавляет —
в копии ничего не удаляется, даже если файл стёрли в оригинале (так случайное удаление не «доедет» до копии)."""
from .common import *  # noqa: F401,F403

JOBS = os.path.join(DATA_DIR, "backup_jobs.json")
HOME = os.path.expanduser("~")
KNOWN = {"документ": "Documents", "рабочий стол": "Desktop", "рабоч": "Desktop", "загрузк": "Downloads",
         "фото": "Pictures", "картинк": "Pictures", "изображен": "Pictures", "музык": "Music", "видео": "Videos"}


def drives():
    """[(буква, тип)] — 2 съёмный (флешка), 3 жёсткий диск."""
    k = ctypes.windll.kernel32
    out = []
    for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
        t = k.GetDriveTypeW(f"{letter}:\\")
        if t in (2, 3):
            out.append((letter, t))
    return out


def resolve_src(name):
    """«документы» / «проекты» / C:\\путь → настоящая папка или None."""
    name = name.strip().strip("«»\"'")
    if os.path.isdir(os.path.expandvars(name)):
        return os.path.abspath(os.path.expandvars(name))
    low = name.lower()
    for key, sub in KNOWN.items():
        if key in low:
            for base in (HOME, os.path.join(HOME, "OneDrive")):
                if os.path.isdir(os.path.join(base, sub)):
                    return os.path.join(base, sub)
    for base in (HOME, os.path.join(HOME, "Documents"), os.path.join(HOME, "Desktop"), os.path.join(HOME, "OneDrive", "Desktop")):
        try:
            for e in os.scandir(base):
                if e.is_dir() and match(low, e.name) > 0.8:
                    return e.path
        except OSError:
            pass
    return None


def resolve_dst(text):
    """«на диск D» / «на флешку» / путь → корень копии или None."""
    low = text.lower()
    if m := re.search(r"\b([a-zа-я])\s*:?\\?$|диск\s+([a-zа-я])\b", low):
        letter = (m[1] or m[2]).upper().translate(str.maketrans("ДЕФ", "DEF"))
        if os.path.isdir(f"{letter}:\\"):
            return f"{letter}:\\"
    if "флеш" in low:
        usb = [d for d, t in drives() if t == 2]
        return f"{usb[0]}:\\" if usb else None
    if os.path.isdir(text.strip()):
        return os.path.abspath(text.strip())
    other = [d for d, t in drives() if t == 3]
    return f"{other[0]}:\\" if other and not text.strip() else None


def target(job):
    return os.path.join(job["dst"], "KlodikBackup", os.path.basename(job["src"].rstrip("\\/")) or "disk")


def run(job, timeout=3600):
    """Докопировать новое/изменённое. → (ок, итог)."""
    dst = target(job)
    if norm_path(dst).startswith(norm_path(job["src"]) + "\\"):
        return False, "копия внутри самой папки — так нельзя"
    os.makedirs(dst, exist_ok=True)
    r = run_quiet(["robocopy", job["src"], dst, "/E", "/XO", "/R:1", "/W:1", "/MT:8", "/NFL", "/NDL", "/NJH", "/NP",
                   "/XD", "node_modules", ".git", "__pycache__", "$RECYCLE.BIN"],
                  encoding="oem", errors="replace", timeout=timeout)
    ok = r.returncode < 8                                   # у robocopy 0–7 — успех (1 = что-то скопировал)
    tail = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()][-6:]
    return ok, ("скопировано" if ok else "ошибка") + (": " + " | ".join(tail[:2]) if tail else "")


def norm_path(p):
    return os.path.normcase(os.path.abspath(p))
