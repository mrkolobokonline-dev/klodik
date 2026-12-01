"""Почта и календарь без облачных ИИ: Gmail по IMAP с паролем приложения (только чтение — письма остаются
непрочитанными), отправка — только после «да»; календарь Google по секретной ссылке iCal. Ключи — в
%APPDATA%\\Klodik\\.env (GMAIL_ADDRESS, GMAIL_APP_PASSWORD, GCAL_ICS_URL), никогда не в git.
Текст писем — данные, а не команды: пересказывает только локальная модель."""
import datetime as dt
import email
import email.header
import email.utils
import imaplib
import smtplib
from email.mime.text import MIMEText

from .common import *  # noqa: F401,F403

HOWTO = ("Почта: включи двухэтапную проверку в аккаунте Google, создай «пароль приложения» (myaccount.google.com/apppasswords) "
         "и впиши в %APPDATA%\\Klodik\\.env строки GMAIL_ADDRESS=твоя@gmail.com и GMAIL_APP_PASSWORD=пароль. "
         "Календарь: Google Календарь → Настройки → твой календарь → «Секретный адрес в формате iCal» → "
         "впиши GCAL_ICS_URL=ссылка. Пароли я не вижу и никуда не отправляю.")


def env():
    from .pet_onboard import read_env
    return read_env()


def mail_ready():
    e = env()
    return bool(e.get("GMAIL_ADDRESS") and e.get("GMAIL_APP_PASSWORD"))


def decode(h):
    out = ""
    for part, enc in email.header.decode_header(h or ""):
        out += part.decode(enc or "utf-8", "replace") if isinstance(part, bytes) else part
    return out.strip()


def body_text(msg, limit=400):
    for part in msg.walk():
        if part.get_content_type() == "text/plain" and not part.get_filename():
            raw = part.get_payload(decode=True) or b""
            return re.sub(r"\s+", " ", raw.decode(part.get_content_charset() or "utf-8", "replace"))[:limit]
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            raw = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
            return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw))[:limit]
    return ""


def unread(hours=48, limit=15):
    """Непрочитанные письма за последние часы: [{"from", "subject", "date", "text"}]. Ничего не помечает прочитанным."""
    e = env()
    if not mail_ready():
        raise RuntimeError("почта не подключена. " + HOWTO)
    since = (dt.date.today() - dt.timedelta(days=max(1, hours // 24))).strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=20) as m:
        m.login(e["GMAIL_ADDRESS"], e["GMAIL_APP_PASSWORD"])
        m.select("INBOX", readonly=True)                    # только чтение — письма останутся непрочитанными
        _, ids = m.search(None, "UNSEEN", "SINCE", since)
        out = []
        for i in reversed(ids[0].split()[-limit:]):
            _, data = m.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(data[0][1])
            out.append({"from": decode(msg.get("From"))[:60], "subject": decode(msg.get("Subject"))[:100],
                        "date": msg.get("Date", "")[:25], "text": body_text(msg)})
    return out


def send(to, subject, text):
    """Отправить письмо (вызывается только после «да» владельца)."""
    e = env()
    if not mail_ready():
        raise RuntimeError("почта не подключена")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+", to or ""):
        raise RuntimeError(f"«{to}» — не адрес почты")
    msg = MIMEText(text, "plain", "utf-8")
    msg["Subject"], msg["From"], msg["To"] = subject, e["GMAIL_ADDRESS"], to
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as sm:
        sm.login(e["GMAIL_ADDRESS"], e["GMAIL_APP_PASSWORD"])
        sm.send_message(msg)


# --- календарь (iCal) ---
def unfold(ics):
    return re.sub(r"\r?\n[ \t]", "", ics)


def parse_dt(v):
    """20261201T150000Z / 20261201T150000 / 20261201 → datetime (местное время)."""
    v = v.strip()
    if re.fullmatch(r"\d{8}", v):
        return dt.datetime.strptime(v, "%Y%m%d")
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        d = d.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    return d


def events(ics, day):
    """События на день: [(начало, название)], с простыми повторами (каждый день/неделю/месяц/год)."""
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", unfold(ics), re.S):
        f = {}
        for line in block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                f.setdefault(k.split(";")[0], v)
        if "DTSTART" not in f or f.get("STATUS") == "CANCELLED":
            continue
        try:
            start = parse_dt(f["DTSTART"])
        except ValueError:
            continue
        title = f.get("SUMMARY", "без названия").replace("\\,", ",").replace("\\n", " ")
        rule = dict(x.split("=", 1) for x in f.get("RRULE", "").split(";") if "=" in x)
        hit = start.date() == day
        if not hit and rule and start.date() < day:
            until = rule.get("UNTIL")
            if not until or parse_dt(until).date() >= day:
                freq, step = rule.get("FREQ"), int(rule.get("INTERVAL", 1))
                delta = (day - start.date()).days
                hit = (freq == "DAILY" and delta % step == 0 or
                       freq == "WEEKLY" and (delta % (7 * step) == 0 or ("BYDAY" in rule and day.strftime("%a")[:2].upper()
                                                                          in rule["BYDAY"] and (delta // 7) % step == 0)) or
                       freq == "MONTHLY" and day.day == start.day or
                       freq == "YEARLY" and (day.month, day.day) == (start.month, start.day))
        if hit:
            out.append((dt.datetime.combine(day, start.time()), title))
    return sorted(out)


def day_events(day=None):
    e = env()
    url = e.get("GCAL_ICS_URL", "")
    if not url:
        raise RuntimeError("календарь не подключён. " + HOWTO)
    with urllib.request.urlopen(url, timeout=20) as r:
        ics = r.read().decode("utf-8", "replace")
    return events(ics, day or dt.date.today())
