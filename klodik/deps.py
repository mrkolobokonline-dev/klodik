"""Сам доставляю то, без чего не работают части Клодика: библиотеки Python в vendor/ (чтение PDF, звук, клики,
процессы) и маленькую модель поиска по смыслу в Ollama. Раз в запуск, в фоне, без вопросов — это его собственные
детали, не чужие программы. В собранном exe библиотеки уже внутри — там только модель."""
from .common import *  # noqa: F401,F403
from .brain import ollama_call, ollama_models

VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
PACKAGES = {"pypdf": "pypdf", "comtypes": "comtypes", "pycaw": "pycaw", "psutil": "psutil"}   # модуль → пакет pip
MODELS = ("embeddinggemma",)


def missing():
    out = []
    for mod, pkg in PACKAGES.items():
        try:
            __import__(mod)
        except ImportError:
            out.append(pkg)
    return out


def python_exe():
    """pythonw.exe не пишет в консоль — pip запускаю обычным python.exe рядом с ним."""
    exe = sys.executable
    alt = os.path.join(os.path.dirname(exe), "python.exe")
    return alt if os.path.basename(exe).lower() == "pythonw.exe" and os.path.exists(alt) else exe


def ensure(log=lambda msg: None):
    """→ что доставил (список строк). Ошибки — в журнал, Клодик работает дальше без этой части."""
    done = []
    if not FROZEN:
        for pkg in missing():
            r = run_quiet([python_exe(), "-m", "pip", "install", "--disable-pip-version-check", "--quiet",
                           "--target", VENDOR, pkg], encoding="utf-8", errors="replace", timeout=600)
            if r.returncode == 0:
                done.append(pkg)
            else:
                log(f"не поставил {pkg}: {(r.stderr or r.stdout).strip()[-150:]}")
    from . import whisper
    if not whisper.ready():                               # точный слух для свободной речи (~200 МБ, один раз)
        try:
            whisper.download()
            done.append("whisper")
        except OSError as e:
            log(f"не скачал Whisper: {e}")
    models = ollama_models()
    for m in MODELS:
        if models is not None and not any(x.startswith(m) for x in models):
            try:
                ollama_call("/api/pull", {"model": m, "stream": False}, 3600)
                done.append(m)
            except (OSError, ValueError) as e:
                log(f"не скачал модель {m}: {e}")
    return done
