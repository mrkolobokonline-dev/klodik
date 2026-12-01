"""Поиск файла по смыслу («где тот договор с прошлой недели»): индекс имён и начала текста файлов из рабочего
стола, документов и загрузок. Смысл считает маленькая локальная модель (embeddinggemma в Ollama), без неё —
по словам. Индекс лежит в папке Клодика и никуда не уходит; секреты и системное не индексируем."""
import math
import zipfile

from .common import *  # noqa: F401,F403
from .brain import ollama_call, ollama_models

INDEX = os.path.join(DATA_DIR, "file_index.json")
EMBED = "embeddinggemma"                              # многоязычная, русский понимает (nomic-embed-text — нет)
TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".html", ".htm", ".xml", ".ini", ".cfg", ".log",
            ".lua", ".cs", ".cpp", ".c", ".h", ".java", ".bat", ".ps1", ".yml", ".yaml", ".rtf", ".srt"}
DOC_EXT = {".pdf", ".docx", ".xlsx", ".pptx"}
SKIP_DIRS = re.compile(r"\\(?:node_modules|\.git|__pycache__|venv|\.venv|appdata|cache|temp|tmp|vendor|dist|build)(?:\\|$)",
                       re.I)
SECRETISH = re.compile(r"\.env|id_rsa|\.pem$|\.key$|\.kdbx$|парол|passw|wallet", re.I)
MAX_FILES = 4000
JUNK_EXT = {".woff", ".woff2", ".ttf", ".otf", ".dll", ".pyc", ".map", ".lock", ".bin", ".dat", ".cache", ".tmp",
            ".crdownload", ".part", ".lnk", ".ini", ".db", ".sqlite", ".idx", ".pack"}


def roots():
    home = os.path.expanduser("~")
    return [p for p in (os.path.join(home, d) for d in ("Desktop", "Documents", "Downloads", "OneDrive\\Documents",
                                                          "OneDrive\\Desktop")) if os.path.isdir(p)]


def doc_text(path, limit=4000):
    """Текст документа: обычный текст, PDF (если есть pypdf), Word/Excel/PowerPoint (это zip с XML)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXT:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            return ""
        out = ""
        for page in PdfReader(path).pages[:30]:
            out += (page.extract_text() or "") + "\n"
            if len(out) >= limit:
                break
        return out[:limit]
    if ext in (".docx", ".xlsx", ".pptx"):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if re.match(r"(word/document|xl/sharedStrings|ppt/slides/slide\d+)\.xml$", n)]
            xml = " ".join(z.read(n).decode("utf-8", "replace") for n in names[:40])
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml)).strip()[:limit]
    return ""


def embed(texts):
    """Векторы смысла или None (нет Ollama/модели)."""
    models = ollama_models() or []
    if not any(m.startswith(EMBED) for m in models):
        return None
    try:
        return ollama_call("/api/embed", {"model": EMBED, "input": texts, "keep_alive": "2m"}, 120)["embeddings"]
    except (OSError, ValueError, KeyError):
        return None


def load():
    """Индекс {путь: {m, t, v}}; если считан другой моделью смысла — пустой (векторы несравнимы)."""
    try:
        d = json.load(open(INDEX, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d.get("files", {}) if d.get("model") == EMBED + ":2" else {}


def build(stop=lambda: False):
    """Обновить индекс (только новые/изменённые файлы). → сколько файлов в индексе."""
    old, new, todo = load(), {}, []
    for root in roots():
        for d, dirs, files in os.walk(root):
            if SKIP_DIRS.search(d + "\\"):
                dirs[:] = []
                continue
            for f in files:
                p = os.path.join(d, f)
                if SECRETISH.search(f) or f.startswith(("~$", ".")) or os.path.splitext(f)[1].lower() in JUNK_EXT:
                    continue
                try:
                    mt = int(os.path.getmtime(p))
                except OSError:
                    continue
                if p in old and old[p]["m"] == mt:
                    new[p] = old[p]
                else:
                    todo.append((p, mt))
                if len(new) + len(todo) >= MAX_FILES:
                    break
    for i in range(0, len(todo), 16):
        if stop():
            break
        batch = []
        for p, mt in todo[i:i + 16]:
            ext = os.path.splitext(p)[1].lower()
            try:
                body = doc_text(p, 600) if ext in TEXT_EXT | DOC_EXT and os.path.getsize(p) < 30 * 2**20 else ""
            except Exception:  # битый/запертый файл — индексирую только имя
                body = ""
            batch.append((p, mt, body))
        vecs = embed([f"title: {os.path.basename(os.path.dirname(p))} / {os.path.basename(p)} | text: {body[:500]}" for p, _, body in batch])
        for j, (p, mt, body) in enumerate(batch):
            new[p] = {"m": mt, "t": body[:300], "v": [round(x, 4) for x in vecs[j]] if vecs else None}
    tmp = INDEX + ".tmp"
    json.dump({"model": EMBED + ":2", "files": new}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, INDEX)
    return len(new)


def days_hint(q):
    q = q.lower()
    for words, days in ((("сегодня",), 1), (("вчера",), 2), (("недел",), 14), (("месяц",), 45), (("год",), 400)):
        if any(w in q for w in words):
            return days
    return None


def words(q):
    return [w for w in re.findall(r"\w{3,}", q.lower()) if w not in {"где", "тот", "та", "файл", "который", "прошлой",
                                                                     "недели", "найди", "мой", "мою", "вчера"}]


def search(q, top=8):
    """→ [(путь, оценка, дата)] — самые похожие по смыслу (или по словам, если модели смысла нет)."""
    idx = load()
    if not idx:
        build()
        idx = load()
    lim = days_hint(q)
    now = time.time()
    qv = embed([f"task: search result | query: {q}"])
    qv = qv[0] if qv else None
    qn = math.sqrt(sum(x * x for x in qv)) if qv else 1
    ws = words(q)
    out = []
    for p, e in idx.items():
        if lim and now - e["m"] > lim * 86400:
            continue
        hay = (os.path.basename(p) + " " + e.get("t", "")).lower()
        score = sum(0.15 for w in ws if w[:5] in hay)
        if qv and e.get("v"):
            v = e["v"]
            score += sum(a * b for a, b in zip(qv, v)) / (qn * (math.sqrt(sum(x * x for x in v)) or 1))
        out.append((p, score, e["m"]))
    out.sort(key=lambda x: -x[1])
    return [(p, round(s, 2), time.strftime("%d.%m.%Y", time.localtime(m))) for p, s, m in out[:top] if s > 0.25]
