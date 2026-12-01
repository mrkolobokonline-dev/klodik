"""Точнее слышать команды: Vosk ловит имя «Клодик» и конец фразы, а саму фразу перераспознаёт Whisper (whisper.cpp,
на процессоре — видеопамять остаётся модели и играм). Сервер держит модель в памяти, ответ ~0,5–1,5 с.
Нет Whisper или он не успел — остаётся текст Vosk. Звук никуда не уходит с компьютера."""
import io
import wave
import zipfile

from .common import *  # noqa: F401,F403

DIR = os.path.join(DATA_DIR, "whisper")
EXE = os.path.join(DIR, "bin", "Release", "whisper-server.exe")
MODEL = os.path.join(DIR, "ggml-small-q5_1.bin")
ZIP_URL = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip"
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin"
PORT = 18239
_proc = None


def ready():
    return os.path.exists(EXE) and os.path.exists(MODEL)


def download():
    """whisper.cpp (8 МБ) и модель small (190 МБ), один раз."""
    os.makedirs(DIR, exist_ok=True)
    if not os.path.exists(EXE):
        z = os.path.join(DIR, "w.zip")
        urllib.request.urlretrieve(ZIP_URL, z)
        zipfile.ZipFile(z).extractall(os.path.join(DIR, "bin"))
        os.remove(z)
    if not os.path.exists(MODEL):
        urllib.request.urlretrieve(MODEL_URL, MODEL + ".part")
        os.replace(MODEL + ".part", MODEL)


def alive():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=1)
        return True
    except OSError as e:
        return "HTTP Error" in str(e)                      # отвечает, пусть и ошибкой — сервер жив


def start(threads=6):
    """Запустить сервер (если ещё нет). → готов ли."""
    global _proc
    if not ready():
        return False
    if _proc and _proc.poll() is None and alive():
        return True
    _proc = subprocess.Popen([EXE, "-m", MODEL, "-l", "ru", "-t", str(threads), "--host", "127.0.0.1",
                              "--port", str(PORT), "-nt"], creationflags=NOWIN,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=os.path.dirname(EXE))
    for _ in range(60):
        if alive():
            return True
        time.sleep(0.25)
    return False


def stop():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
    _proc = None


def to_wav(pcm16k):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm16k)
    return b.getvalue()


def transcribe(wav, prompt="Клодик", timeout=6):
    """WAV 16 кГц → текст (или "" при сбое)."""
    boundary = "klodikwhisper"
    parts = [(b'Content-Disposition: form-data; name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n', wav)]
    for k, v in (("response_format", "json"), ("language", "ru"), ("prompt", prompt), ("temperature", "0")):
        parts.append((f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode(), v.encode()))
    body = b"".join(b"--" + boundary.encode() + b"\r\n" + h + v + b"\r\n" for h, v in parts) + \
        b"--" + boundary.encode() + b"--\r\n"
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/inference", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r).get("text", "").strip()
    except (OSError, ValueError):
        return ""
