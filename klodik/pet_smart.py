"""Ум: память о тебе, дневник и итоги дня (сам доучивается на своих ошибках), свежие фразы от ИИ,
подсказки «сам предлагает» и утренняя сводка. Всё на компе: ИИ — Ollama, без интернета и токенов."""
import datetime as dt

from .common import *  # noqa: F401,F403
from .apps import *  # noqa: F401,F403
from .winapi import *  # noqa: F401,F403
from .monitor import *  # noqa: F401,F403
from .brain import *  # noqa: F401,F403
from .voice import *  # noqa: F401,F403
from .sprites import *  # noqa: F401,F403
from .pet_tasks import read_json, write_json
from .tasks import fmt_when
from .pet_learn import MEMORY_MAX, recall as recall_facts

MEMORY = os.path.join(DATA_DIR, "memory.json")       # факты о тебе
DAY = os.path.join(DATA_DIR, "day.json")             # что было сегодня: команды, ошибки, игры
DIARY = os.path.join(DATA_DIR, "diary.json")         # итоги прошлых дней
FRESH = os.path.join(DATA_DIR, "phrases.json")       # свежие фразы от ИИ
ABOUT_ME = re.compile(r"\b(?:я|меня|мне|мной|мой|моя|моё|мое|мои|моего|моей|у меня)\b")


def today():
    return dt.date.today().isoformat()


class PetSmart:
    def smart_load(s):
        s.memory = read_json(MEMORY, [])
        s.day = read_json(DAY, {})
        s.fresh = read_json(FRESH, [])
        s.hinted = {}                                    # какие подсказки уже давал (чтобы не занудствовать)
        s.game_t = 0.0
        s.closing, s.closing_t = False, 0.0
        if s.day.get("date") not in (None, today()):
            s.start_close_day()                          # вчерашний день не подведён — подводим
        elif not s.day:
            s.day = s.new_day()
        s.morning_due = s.day.get("morning") != today()

    @staticmethod
    def new_day():
        return {"date": today(), "cmds": {}, "fails": [], "chat": 0, "games": {}}

    def start_close_day(s):
        """Смена дня — сразу и в главном потоке (иначе события нового дня терялись бы, пока модель думает);
        подведение итогов вчерашнего — в фоне, результат вернётся через answers."""
        old, s.day = s.day, s.new_day()
        s.day_save()
        s.closing, s.closing_t = True, getattr(s, "clock", 0.0)
        s.morning_due = True                                # Клодик работал всю ночь — утро всё равно будет

        def go():
            try:
                s.close_day(old)
            finally:
                s.answers.put(("close_end", ""))
        threading.Thread(target=go, daemon=True).start()

    def day_save(s):
        write_json(DAY, s.day)

    def day_note(s, kind, text):
        """Отметка в дневник дня: что выполнил, что не понял, сколько болтали."""
        if s.day.get("date") != today():
            return
        if kind == "cmd":
            s.day["cmds"][text] = s.day["cmds"].get(text, 0) + 1
        elif kind == "fail" and text not in s.day["fails"]:
            s.day["fails"] = (s.day["fails"] + [text])[-40:]
        elif kind == "chat":
            s.day["chat"] = s.day.get("chat", 0) + 1
        s.day_save()

    # --- ИИ без характера Клодика (для служебных задач) ---
    def llm(s, system, prompt, tokens=400):
        if s.brain != "ollama":
            return None
        try:                                               # та же модель и настройки, что у болтовни — без перезагрузок
            return s.ai.ollama(system, prompt, False, tokens, temp=0.8)
        except RuntimeError:                               # Ollama не запущена / нет моделей
            return None

    # --- память о тебе ---
    def memory_text(s, topic=None):
        """Факты для локальной модели: по теме фразы + последние (без темы — последние 20)."""
        facts = recall_facts(s.memory, topic) if topic else s.memory[-20:]
        return "; ".join(f["fact"] for f in facts)

    def remember(s, fact, quiet=False):
        fact = fact.strip(" .,!")
        if len(fact) < 3:
            return
        if any(match(fact, f["fact"]) > 0.85 for f in s.memory):
            return quiet or s.say("Это я уже помню!", 2)
        s.memory = (s.memory + [{"fact": fact, "t": time.time()}])[-MEMORY_MAX:]
        write_json(MEMORY, s.memory)
        if not quiet:
            s.say(f"Запомнил: {fact}", 3)

    def recall(s):
        if not s.memory:
            return s.say("Я про тебя пока ничего не знаю. Скажи «запомни, что я люблю…»", 4)
        s.say("Что я о тебе знаю:\n" + "\n".join("• " + f["fact"] for f in s.memory[-12:]), 12)

    def forget_fact(s, what):
        what = what.strip(" .,")
        if re.match(r"^(?:вс[её])?\s*(?:обо мне|про меня)?$", what):
            s.memory = []
            write_json(MEMORY, s.memory)
            return s.say("Забыл всё о тебе. Начнём знакомство заново!", 3)
        hit = [f for f in s.memory if what in f["fact"].lower() or match(what, f["fact"]) > 0.6]
        s.memory = [f for f in s.memory if f not in hit]
        write_json(MEMORY, s.memory)
        s.say(f"Забыл: {hit[0]['fact']}" if hit else "Такого я и не помнил", 2)

    def learn_facts(s, said):
        """После разговора тихо выписываю новые факты о тебе (в фоне, Ollama)."""
        if not ABOUT_ME.search(said.lower()) or not s.on("learn_facts"):
            return

        def go():
            try:
                out = s.llm("Ты выделяешь факты о пользователе из его фразы. Отвечай списком, по одному факту в строке, "
                            "от третьего лица («любит Dota 2», «зовут Олег»). Только устойчивые факты: имя, интересы, "
                            "семья, работа, планы, привычки. Если фактов нет — ответь словом «нет».",
                            f"Фраза пользователя: «{said}»\nУже известно: {s.memory_text(said) or 'ничего'}", 120)
            except (OSError, ValueError, KeyError):
                return
            for line in (out or "").splitlines():
                f = line.strip(" -•*0123456789.").strip()
                if f and f.lower() != "нет" and len(f) < 120:     # в память — только после «да» (D7)
                    s.answers.put(("propose", ("fact", f, f"разговор: «{said[:60]}»", None)))
        threading.Thread(target=go, daemon=True).start()

    # --- игры: сколько и во что (для сводки и подсказок) ---
    def track_game(s, dt_s):
        if not s.gaming:
            s.game_t = 0.0
            return
        h = u32.GetForegroundWindow()
        pid = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        name = os.path.splitext(proc_name(pid.value))[0] or "игра"
        if name.lower() in NOT_GAMES:                      # видео в браузере на весь экран — не игра
            return
        if s.day.get("date") == today():
            s.day["games"][name] = s.day["games"].get(name, 0) + dt_s
        s.game_t += dt_s

    # --- сам предлагает ---
    def hints(s):
        now, hour = time.time(), time.localtime().tm_hour

        def once(key, every, text):
            if key in s.prefs.get("rejected", []):          # ты сказал «не надо» — не предлагаю
                return False
            if now - s.hinted.get(key, 0) > every:
                s.hinted[key] = now
                s.last_hint = (key, s.clock)
                s.say(text, 8, speak=True)
                return True
        if s.game_t > 3 * 3600 and once("game", 3 * 3600, "Ты уже 3 часа в игре — может, перерыв и водички?"):
            return
        if 1 <= hour < 5 and not s.gaming and once("late", 6 * 3600, "Уже глубокая ночь… Может, спать? Я покараулю комп."):
            return
        if s.clock > 2 * 3600 and not s.gaming and once("break", 2 * 3600, "Два часа за компом — разомнись минутку!"):
            return
        fails = s.day.get("fails", [])
        if len(fails) >= 3 and once("fails", 4 * 3600, "Я сегодня не понял несколько твоих фраз. Ночью разберусь, "
                                                         "а можешь пройти подстройку: «подстройся под мой голос»."):
            return

    # --- итоги дня: догадки, дневник, свежие фразы. ФОН: только считает и отдаёт через answers, ничего не пишет ---
    def close_day(s, d):
        if not s.on("diary"):                             # итоги выключены — день уже сменён, больше ничего
            return
        guesses = s.guess_fails(d.get("fails", []))      # D8: догадки первыми — к утру они важнее итога
        s.answers.put(("guesses", (d.get("date"), guesses)))
        games = ", ".join(f"{g} — {fmt_secs(t)}" for g, t in sorted(d.get("games", {}).items(), key=lambda x: -x[1])[:5])
        top = ", ".join(f"«{c}» ×{n}" for c, n in sorted(d.get("cmds", {}).items(), key=lambda x: -x[1])[:8])
        facts = s.memory_text()
        summary, phrases = "", []
        try:
            out = s.llm("Ты Клодик — пиксельный помощник на рабочем столе. Пиши только по-русски.",
                        f"Мой день ({d.get('date')}):\nкоманды: {top or 'нет'}\nигры: {games or 'нет'}\n"
                        f"болтали раз: {d.get('chat', 0)}\nчто я не понял: {'; '.join(d.get('fails', [])[:15]) or 'нет'}\n"
                        f"что я знаю о хозяине: {facts or 'мало'}\n\n"
                        "1) Первой строкой: «ИТОГ: …» — 2 коротких предложения, итоги дня от твоего лица, по-дружески. "
                        "Без оценок и упрёков: не говори, как хозяину надо было тратить время, не советуй «полезнее».\n"
                        "2) Потом 25 строк: «Ф: …» — новые короткие смешные фразы, которые ты скажешь во время "
                        "прогулки по экрану завтра (до 60 символов, учитывай интересы хозяина, без повторов).", 900)
            for line in (out or "").splitlines():          # ИИ пишет фразы то «Ф: …», то «1) …» — берём оба
                line = line.strip()
                if line.upper().startswith("ИТОГ:"):
                    summary = line.split(":", 1)[1].strip()
                    continue
                p = re.sub(r"^(?:ф:|\d+[).]|[-•*])\s*", "", line, flags=re.I).strip(" «»\"")
                if p != line.strip(" «»\"") and 3 < len(p) <= 70 and not any(match(p, q) > 0.8 for q in phrases):
                    phrases.append(p)
        except (OSError, ValueError, KeyError) as e:
            log_error(f"итоги дня: {e}")
        s.answers.put(("day_done", {"date": d.get("date"), "summary": summary, "phrases": phrases,
                                    "games": d.get("games", {}), "cmds": sum(d.get("cmds", {}).values()),
                                    "guessed": len(guesses)}))

    def guess_fails(s, fails):
        """ФОН. Непонятые фразы → догадки модели «это была команда X». Только возвращает список:
        проверка «это правда команда» — в главном потоке (local_command трогает окно), выученным — после «да» (D9)."""
        found = []
        for f in fails[:15]:
            if f in s.learned:
                continue
            try:
                out = s.llm(SYSTEM, f"Фраза с распознавания голоса: «{f}». Если это искажённая команда — ответь "
                                    "«CMD: <команда>», иначе ответь «нет».", 60)
            except (OSError, ValueError, KeyError) as e:
                log_error(f"догадки по непонятому: {e}")
                break
            m = re.match(r"\s*CMD:\s*(.+)", out or "")
            if m:
                found.append((f, m[1].strip().strip("«»\"'")))
        return found

    def on_guesses(s, payload):
        """Главный поток: догадки ночи → предложения."""
        date, guesses = payload
        for heard, cmd in guesses:
            if s.local_command(cmd, dry=True):           # правда ли это команда — проверяю здесь, не в фоне
                s.propose("phrase", f"{heard} → {cmd}", f"непонятая фраза за {date}", {"heard": heard, "cmd": cmd})

    def on_day_done(s, r):
        """Главный поток: единственный писатель дневника и свежих фраз."""
        if r.get("date"):
            diary = read_json(DIARY, [])
            diary = (diary + [{"date": r["date"], "summary": r["summary"], "games": r["games"],
                               "cmds": r["cmds"], "guessed": r["guessed"]}])[-60:]
            write_json(DIARY, diary)
        if r["phrases"]:
            s.fresh = r["phrases"]
            write_json(FRESH, r["phrases"])

    def walk_phrase(s):
        pool = (s.fresh or []) + PHRASES
        return random.choice(s.fresh if s.fresh and random.random() < 0.7 else pool)

    # --- утренняя сводка: всё, что есть на компе, без интернета ---
    def morning(s):
        s.morning_due = False
        s.day["morning"] = today()
        s.day_save()
        h = time.localtime().tm_hour
        hello = "Доброе утро" if h < 12 else "Добрый день" if h < 18 else "Добрый вечер"
        hello += f", {s.addr()}!" if s.addr() else "!"
        now = s.now()
        end_of_day = dt.datetime.combine(dt.date.today(), dt.time(23, 59)).timestamp()
        todays = [r for r in s.reminders if r["t"] <= end_of_day]
        parts = [hello]
        if todays:
            r = todays[0]
            parts.append(f"Напоминаний на сегодня: {len(todays)}, первое {fmt_when(r['t'], now)}"
                         + (f" — {r['text']}." if r["text"] else "."))
        if s.notes:
            parts.append(f"В списке дел {len(s.notes)}: {', '.join(s.notes[:3])}{'…' if len(s.notes) > 3 else ''}.")
        if s.yesterday_project():
            parts.append(s.yesterday_project())
        if s.alive() and s.last_dream():
            parts.append(f"А мне снилось: {s.last_dream()}")
        diary = read_json(DIARY, [])
        if diary:
            y = diary[-1]
            if y.get("games"):
                g, t = max(y["games"].items(), key=lambda x: x[1])
                parts.append(f"Вчера ты больше всего играл в {g} — {fmt_secs(t)}.")
            if y.get("summary"):
                parts.append(y["summary"])
        if s.learn_status():                             # R3: «понял N, подтверди» вместо «выучил N»
            parts.append(s.learn_status())
            s.root.after(9000, s.learn_offer)
        s.stats.poll()
        if s.stats.disk_free is not None and s.stats.disk_free < 20:
            parts.append(f"На диске C осталось всего {s.stats.disk_free:.0f} ГБ.")
        fixed = [k for k in s.kb if k.get("t") == time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))]
        if fixed:
            parts.append(f"Вчера я починил: {', '.join(k['problem'][:30] for k in fixed[:3])}.")
        if s.triggers:
            parts.append(f"Жду событий для напоминаний: {len(s.triggers)}.")
        s.say(" ".join(parts), 20, speak=True)
        if s.on("morning_weather"):
            s.root.after(21000, lambda: s.weather_rates("weather"))   # погода — следом, отдельным облачком
        from .mail import env as mail_env
        if mail_env().get("GCAL_ICS_URL"):
            s.root.after(30000, lambda: s.calendar_say(0))           # и что сегодня в календаре

    def smart_tick(s):
        """Раз в 10 секунд: игры, подсказки, смена дня, утренняя сводка."""
        s.track_game(10)
        from .pet_soul import idle_seconds
        idle = idle_seconds()
        s.check_triggers(idle)
        s.watch_pc(idle)
        if s.day.get("date") != today() and not s.closing:
            s.start_close_day()
        if s.clock > 20 and not getattr(s, "alive_marked", False):
            s.alive_marked = True
            from .update import mark_alive
            mark_alive()                                   # «новая версия запустилась» — откат не нужен
            s.daily_backup()

            def deps():                                    # свои детали: PDF, звук, клики, поиск по смыслу
                from .deps import ensure
                got = ensure(log_error)
                if got:
                    log_error(f"доставил сам: {', '.join(got)}")
            threading.Thread(target=deps, daemon=True).start()
        if (s.clock > 300 and time.time() - s.prefs.get("weekly_last", time.time() - 6 * 86400) > 7 * 86400
                and not s.quiet_now() and not s.gaming and s.on("diary")):
            s.prefs["weekly_last"] = time.time()          # раз в неделю: что узнал, что починил, что предлагаю
            s.save()
            s.weekly_report()
        thinking_night = s.closing and s.clock - s.closing_t < 120   # D8: даю разбору дня до 2 минут
        if (s.morning_due and time.localtime().tm_hour >= 5 and s.clock > 8 and not s.gaming and not s.busy
                and s.on("morning") and not s.quiet_now() and "name" in s.ob["done"] and not thinking_night):
            s.morning()
        elif not s.morning_due and not s.closing and s.clock > 30:
            s.learn_offer()                              # не успел к сводке — «я понял…» в свободную минуту
        if not s.busy and not s.gaming:
            if s.on("hints") and not s.quiet_now():
                (s.on("game_talk") and s.diablo_hint()) or s.hints()
        if FROZEN and s.day.get("date") == today() and s.day.get("upd") != today() and s.clock > 60 and s.on("updates"):
            s.day["upd"] = today()                        # раз в день: нет ли новой версии
            s.day_save()
            s.check_update()

    def watch_pc(s, idle):
        """Фоновый присмотр (раз в 10 с): зависшие программы; ночью в простое — обновить индекс файлов."""
        if not getattr(s, "ws_rotated", False):
            s.ws_rotated = True
            from . import workspace
            workspace.rotate()                              # снимок прошлой сессии — «как было до перезагрузки»
        if s.clock - getattr(s, "ws_t", -10**9) > 300 and s.clock > 60:
            s.ws_t = s.clock
            s.ws_snapshot()
        if s.gaming or not s.on("watch"):
            return
        now = time.time()
        if s.clock - getattr(s, "hung_t", 0) > 30:
            s.hung_t = s.clock
            from .pet_desk import hung_windows
            hs = {w["hwnd"]: w for w in hung_windows()}
            seen = getattr(s, "hung_seen", {})
            for h, w in hs.items():                         # висит 2 проверки подряд (~30 с) и про неё ещё не говорил
                if h in seen and now - s.warned.get(f"hung{h}", 0) > 600 and not s.busy and not s.quiet_now():
                    s.warned[f"hung{h}"] = now
                    s.emote("doubt", "light")
                    s.say(f"«{w['title'][:40] or w['proc']}» не отвечает. Скажи «закрой зависшую» — закрою.", 8,
                          speak=True)
            s.hung_seen = hs
        if (s.prefs.get("report_day") != today() and s.clock > 900 and idle < 60 and time.localtime().tm_hour >= 10
                and not s.busy and not s.thinking and not s.quiet_now() and not getattr(s, "reporting", False)):
            s.prefs["report_day"] = today()                 # раз в день, когда владелец за компом, — доклад о ПК
            s.save()
            s.pc_report(show=False)
        if idle > 120 and s.clock > 120 and s.clock - getattr(s, "backup_t", -10**9) > 1800:
            s.backup_t = s.clock                            # бэкапы, которым больше суток, — пока владелец отошёл
            s.backup_now(quiet=True, due_only=True)
        if (idle > 600 and s.prefs.get("index_day") != today() and s.clock > 300
                and not getattr(s, "indexing", False)):
            s.prefs["index_day"] = today()
            s.save()
            s.index_files(quiet=True)

    def ws_snapshot(s):
        def go():
            from . import workspace
            try:
                workspace.save(workspace.snapshot())
            except Exception as e:  # снимок не должен ронять Клодика
                log_error(f"рабочее место: {e}")
        threading.Thread(target=go, daemon=True).start()

    def ws_restore(s):
        """«Восстанови рабочее место»: показать, чего не хватает, и открыть после «да»."""
        from . import workspace

        def go():
            apps, folders = workspace.missing(workspace.snapshot())
            s.answers.put(("ws_restore", json.dumps({"apps": apps, "folders": folders}, ensure_ascii=False)))
        threading.Thread(target=go, daemon=True).start()

    def ws_restore_ready(s, payload):
        d = json.loads(payload)
        apps, folders = d["apps"][:12], d["folders"][:8]
        if not apps and not folders:
            return s.say("Всё, что было открыто, и так открыто.", 3, speak=True)
        names = [a["title"][:28] or os.path.basename(a["exe"]) for a in apps] + [os.path.basename(f) or f for f in folders]
        s.say("Было открыто, а сейчас нет:\n" + "\n".join(f"• {n}" for n in names), 12)

        def do():
            for a in apps:
                try:
                    os.startfile(a["exe"])
                except OSError:
                    pass
            for f in folders:
                try:
                    os.startfile(f)
                except OSError:
                    pass
            s.log("restore_workspace", f"{len(apps)} программ, {len(folders)} папок", "открыл")
            s.say(f"Открыл {len(apps)} программ и {len(folders)} папок.", 4, speak=True)
        s.ask_confirm("Открыть всё это?", do)

    def smart_command(s, seg):
        """Команды памяти → функция или None."""
        if re.search(r"что ты (?:обо мне|про меня) (?:знаешь|помнишь)|что ты помнишь|что ты знаешь обо мне", seg):
            return s.recall
        if m := re.match(r"^забудь,?\s+(?:что\s+)?(.+)", seg):
            if not re.search(r"выученн", m[1]):
                return lambda w=m[1]: s.forget_fact(w)
        if (m := re.match(r"^запомни,?\s+(?:что\s+)?(.+)", seg)) and ABOUT_ME.search(m[1]):
            return lambda f=m[1]: s.remember(re.sub(r"^я\s+", "", f))
        if re.search(r"восстанови (?:моё |мое )?рабоче\w* мест|открой (?:всё|все) как было|верни (?:мои )?программы", seg):
            return s.ws_restore
        if re.search(r"(?:итоги|дневник)\s+(?:дня|за день)|как прош[её]л день", seg):
            return s.show_diary
        if re.search(r"утренн\w+ сводк|что сегодня|сводка", seg):
            return s.morning
        return None

    def show_diary(s):
        diary = read_json(DIARY, [])
        if not diary:
            d = s.day
            return s.say(f"Сегодня: выполнил {sum(d.get('cmds', {}).values())} команд, болтали {d.get('chat', 0)} раз. "
                         "Итоги подведу ночью.", 6, speak=True)
        y = diary[-1]
        s.say(f"{y['date']}: {y.get('summary') or 'день как день'} Выучил: {y.get('learned', 0)}.", 10, speak=True)
