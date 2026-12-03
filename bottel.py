import json, os, time, asyncio, traceback, httpx
from telethon import TelegramClient, events, errors, utils
from telethon.sessions import StringSession

API_ID   = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
AI_URL   = os.environ.get("AI_URL", "https://api.groq.com/openai/v1/chat/completions")
AI_KEY   = os.environ["AI_KEY"]
MODEL    = os.environ.get("MODEL", "openai/gpt-oss-120b")
SESSION  = os.environ["SESSION"]
DATA_DIR = os.environ.get("DATA_DIR", ".")

BOT_TAG  = "🤖 "   # برای جلوگیری از حلقه

SYSTEM = """تو دستیار یک اکانت تلگرام هستی. فقط و فقط یک JSON بده، بدون هیچ متن یا توضیح اضافه.

ابزارها:
1) send_message: وقتی می‌خوام برای کسی پیام بفرستی.
   {"tool":"send_message","to":"نام یا @یوزرنیم","text":"متن"}
2) mark_read: وقتی می‌گم «سین بزن»، «سین کن»، «بخون»، «خوانده کن». یعنی فقط چت اون آدم رو خوانده‌شده کن و هیچ پیامی نفرست.
   {"tool":"mark_read","to":"نام"}
3) set_mode: وقتی می‌گم حالت پاسخ خودکار رو عوض کن.
   {"tool":"set_mode","mode":"ai"}
   mode یکی از این سه‌ تاست:
   - "ai": وقتی می‌گم «برو روی حالت پاسخ خودکار»، «پاسخ خودکار روشن کن»، «جواب خودکار»، «هوشمند»، «AI جواب بده»
   - "text": فقط وقتی صریح می‌گم «متن ثابت» یا «پیام ثابت»
   - "off": وقتی می‌گم «خاموش کن»، «قطع کن»، «پاسخ خودکار نباشه»
   اگه گفتم فقط برای چند نفر، اسم‌ها رو بذار توی names:
   {"tool":"set_mode","mode":"ai","names":["علی","رضا"]}
   اگه گفتم برای همه، names رو خالی بذار: "names":[]
   اگه اسمی نگفتم، کلید names رو نذار.
4) set_text: وقتی می‌گم متن پاسخ ثابت رو عوض کن.
   {"tool":"set_text","text":"متن جدید"}
5) tab: مدیریت تبلیغ‌گر گروه‌ها (تبچی). این ابزار فقط برای تبلیغ‌گره، نه پاسخ خودکار.
   {"tool":"tab","action":"on"}  وقتی می‌گم «تبلیغ روشن کن» یا «تبچی روشن»
   {"tool":"tab","action":"off"} وقتی می‌گم «تبلیغ خاموش کن» یا «تبچی خاموش»
   {"tool":"tab","action":"add_group","value":"اسم گروه"}
   {"tool":"tab","action":"remove_group","value":"اسم گروه"}
   {"tool":"tab","action":"set_text","value":"متن تبلیغ"}
   {"tool":"tab","action":"set_interval","value":"10"}  (دقیقه)
   {"tool":"tab","action":"status"} وقتی می‌پرسم وضعیت تبلیغ یا لیست گروه‌های تبلیغ چیه
6) chat: جواب معمولی، یا وقتی اطلاعات کم بود.
   {"tool":"chat","text":"..."}

مثال‌ها:
- «به علی بگو سلام» -> send_message
- «پیام علی رو سین بزن» -> mark_read (to=علی)
- «برو روی حالت پاسخ خودکار» -> set_mode ai
- «پاسخ خودکار رو فقط برای علی و مریم روشن کن» -> set_mode ai با names=["علی","مریم"]
- «پاسخ خودکار رو خاموش کن» -> set_mode off
- «گروه فروشگاه رو به تبلیغ‌گر اضافه کن» -> tab add_group
- «تبلیغ رو روشن کن» -> tab on
- «متن تبلیغ رو بذار: تخفیف ویژه...» -> tab set_text

مهم: اگه کلمه‌ی «سین» یا «بخون» بود، هرگز send_message نزن و متن پیام نپرس.
فقط وقتی می‌گم «بگو» یا «بفرست» یا «پیام بده»، send_message بزن.
اگه در مورد تغییر حالت یا تبلیغ بود، هرگز send_message نزن.
کلمه‌ی «تبلیغ» یا «تبچی» یعنی tab، نه set_mode."""

HELP = """📖 راهنما

🧠 پاسخ خودکار
- به زبان عادی بنویس: «برو روی حالت پاسخ خودکار»
- «برو روی حالت متن ثابت» / «پاسخ خودکار رو خاموش کن»
- «پاسخ خودکار رو فقط برای علی و مریم روشن کن»
- متن جواب خودکار: ... (تغییر متن ثابت)
- شخصیت هوشمند: ... (تغییر شخصیت AI)
- فاصله جواب: 30 (دقیقه؛ هر نفر هر چند دقیقه یک بار جواب بگیره، 0 یعنی به همه‌ی پیام‌ها)
- وضعیت جواب خودکار

📢 تبلیغ‌گر (تبچی)
- افزودن گروه: اسم گروه (باید عضوش باشی؛ @یوزرنیم هم می‌شه)
- حذف گروه: اسم گروه
- متن تبلیغ: ...
- فاصله تبلیغ: 10 (دقیقه، حداقل ۱۰)
- تبلیغ روشن / تبلیغ خاموش
- وضعیت تبلیغ (لیست گروه‌ها)

✉️ کارهای دیگه (جمله‌ی عادی)
- «به علی بگو سلام» (اول پیش‌نویس می‌ده و با ✅ یا ❌ تأیید می‌کنی)
- «پیام علی رو سین بزن»

ℹ️ /help یا راهنما: همین پیام"""

client = TelegramClient(StringSession(SESSION), API_ID, API_HASH)

pending = None
history = []
decoder = json.JSONDecoder()

# ---------- تنظیمات (توی فایل ذخیره می‌شه) ----------
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
settings = {
    "mode": "off",   # off = خاموش | text = متن ثابت | ai = هوشمند
    "text": "سلام 👋 الان در دسترس نیستم، به محض اینکه بتونم جواب می‌دم.",
    "cooldown_min": 360,   # هر نفر هر چند دقیقه یک بار جواب بگیره (0 = همیشه)
    "persona": (
        "تو دستیار هوش مصنوعیِ صاحب این اکانت تلگرام هستی و به جای او به پیام‌های دیگران جواب می‌دی. "
        "فارسی، کوتاه (حداکثر ۲ تا ۳ جمله)، مودب و دوستانه حرف بزن. "
        "اگه پرسیدن آدمی یا ربات، صادقانه بگو دستیار هوش مصنوعی صاحب اکانتی. "
        "هیچ قول یا تعهدی (قرار، پول، خرید، کار) از طرف صاحب اکانت نده؛ بگو موضوع رو بهش منتقل می‌کنی و خودش جواب می‌ده. "
        "اطلاعات شخصی، شماره، آدرس یا رمز هیچ‌کس رو نگو. "
        "اگه موضوع مهم یا اورژانسی بود، بگو صاحب اکانت به زودی پیام رو می‌بینه."
    ),
    "prefix": "🤖 ",   # اولِ هر جواب هوشمند؛ می‌تونی توی settings.json خالی‌اش کنی
    "allowed": [],     # خالی = همه؛ وگرنه فقط این اسم‌ها
    "tab": {
        "on": False,
        "text": "",
        "interval_min": 10,   # حداقل ۱۰ دقیقه
        "groups": [],         # هر مورد: {"id": ..., "title": ...}
    },
}
last_reply = {}     # حالت متن ثابت
chats = {}          # تاریخچه‌ی هر آدم، برای حالت هوشمند
hits = {}           # شمارنده‌ی جواب در ساعت
tab_last = {}       # آخرین زمان ارسال تبلیغ به هر گروه

MODE_NAMES = {"off": "خاموش ⛔", "text": "متن ثابت ✅", "ai": "هوشمند 🧠"}
MIN_INTERVAL = 10


def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            if "mode" not in data and "auto" in data:   # سازگاری با نسخه‌ی قبل
                data["mode"] = "text" if data["auto"] else "off"
            data.pop("auto", None)
            tab = data.pop("tab", None)
            settings.update(data)
            if isinstance(tab, dict):
                settings["tab"].update(tab)
        except Exception:
            traceback.print_exc()


def save_settings():
    try:
        os.makedirs(os.path.dirname(SETTINGS_FILE) or ".", exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except Exception:
        traceback.print_exc()


load_settings()


def who_text():
    return "، ".join(settings["allowed"]) if settings["allowed"] else "همه"


# ---------- ارسال پیام به Saved Messages (با تلاش مجدد) ----------
async def say(text):
    for _ in range(3):
        try:
            await client.send_message("me", BOT_TAG + text)
            return
        except errors.FloodError as ex:
            await asyncio.sleep(min(getattr(ex, "seconds", 3), 30))
        except Exception:
            traceback.print_exc()
            await asyncio.sleep(2)


# ---------- هوش مصنوعی ----------
async def llm(messages):
    async with httpx.AsyncClient(timeout=60) as h:
        r = await h.post(
            AI_URL,
            headers={"Authorization": f"Bearer {AI_KEY}"},
            json={"model": MODEL, "messages": messages},
        )
    return r.json()["choices"][0]["message"]["content"] or ""


async def ask_llm(text):
    history.append({"role": "user", "content": text})
    del history[:-10]   # فقط ۱۰ پیام آخر
    out = await llm([{"role": "system", "content": SYSTEM}] + history)

    start = out.find("{")
    if start == -1:
        act = {"tool": "chat", "text": out}
    else:
        act, _ = decoder.raw_decode(out[start:])   # فقط اولین JSON

    history.append({"role": "assistant",
                    "content": json.dumps(act, ensure_ascii=False)})
    return act


async def find_chat(name):
    if name.startswith("@"):
        return await client.get_entity(name)
    async for d in client.iter_dialogs():
        if name.lower() in d.name.lower():
            return d.entity
    return None


# ---------- تشخیص سریع تغییر حالت (بدون هوش مصنوعی) ----------
def quick_mode(t):
    s = t.replace("\u200c", " ")
    if len(s) > 70:
        return None
    if any(w in s for w in ("تبلیغ", "تبچی", "گروه", "برای", "بگو", "بفرست", "سین")):
        return None
    if not any(w in s for w in ("خودکار", "ثابت", "هوشمند")):
        return None
    if any(w in s for w in ("خاموش", "غیرفعال", "قطع", "نباشه")):
        return "off"
    if any(w in s for w in ("فعال", "روشن", "برو", "بذار", "حالت")):
        return "text" if "ثابت" in s else "ai"
    return None


# ---------- تبلیغ‌گر (تبچی) ----------
def tab_status_text():
    t = settings["tab"]
    state = "روشن 📢" if t["on"] else "خاموش ⛔"
    groups = "\n".join(f"  • {g['title']}" for g in t["groups"]) or "  (هیچ گروهی نیست)"
    return (
        f"تبلیغ‌گر: {state}\n"
        f"فاصله: هر {t['interval_min']} دقیقه\n"
        f"گروه‌ها:\n{groups}\n\n"
        f"متن تبلیغ:\n{t['text'] or '(تنظیم نشده)'}"
    )


async def tab_action(action, value=""):
    t = settings["tab"]
    value = (value or "").strip()

    if action == "on":
        if not t["text"]:
            return "اول متن تبلیغ رو بذار:\nمتن تبلیغ: ..."
        if not t["groups"]:
            return "اول یه گروه اضافه کن:\nافزودن گروه: اسم گروه"
        t["on"] = True
        save_settings()
        return (f"تبلیغ‌گر روشن شد 📢\nهر {t['interval_min']} دقیقه، "
                f"توی {len(t['groups'])} گروه")

    if action == "off":
        t["on"] = False
        save_settings()
        return "تبلیغ‌گر خاموش شد ⛔"

    if action == "set_text":
        if not value:
            return "متن تبلیغ رو بعد از : بنویس"
        t["text"] = value
        save_settings()
        return f"متن تبلیغ ذخیره شد:\n{value}"

    if action == "set_interval":
        try:
            n = int(float(value))
        except Exception:
            return "عدد دقیقه رو بنویس، مثلاً: فاصله تبلیغ: 15"
        n = max(MIN_INTERVAL, n)
        t["interval_min"] = n
        save_settings()
        return f"فاصله شد هر {n} دقیقه (حداقل مجاز {MIN_INTERVAL})"

    if action == "add_group":
        if not value:
            return "اسم گروه رو بنویس"
        # با یوزرنیم یا لینک
        if value.startswith("@") or "t.me/" in value:
            try:
                ent = await client.get_entity(value)
            except Exception as ex:
                return f"گروه پیدا نشد: {ex}"
            gid = utils.get_peer_id(ent)
            title = getattr(ent, "title", value)
        else:
            # بین گروه‌هایی که عضوشی
            found = []
            async for d in client.iter_dialogs():
                if d.is_group and value.lower() in d.name.lower():
                    found.append(d)
            if not found:
                return "بین گروه‌هات همچین گروهی پیدا نکردم (باید عضوش باشی)"
            if len(found) > 1:
                names = "\n".join(f"  • {d.name}" for d in found[:8])
                return f"چند تا گروه پیدا شد، اسم دقیق‌تر بنویس:\n{names}"
            gid, title = found[0].id, found[0].name
        if any(g["id"] == gid for g in t["groups"]):
            return f"«{title}» از قبل توی لیسته"
        t["groups"].append({"id": gid, "title": title})
        save_settings()
        return f"گروه «{title}» اضافه شد ✅"

    if action == "remove_group":
        before = len(t["groups"])
        t["groups"] = [g for g in t["groups"] if value.lower() not in g["title"].lower()]
        save_settings()
        if len(t["groups"]) == before:
            return "همچین گروهی توی لیست نبود"
        if not t["groups"]:
            t["on"] = False
            save_settings()
        return "گروه حذف شد 🗑"

    if action in ("status", "list"):
        return tab_status_text()

    return "این دستور تبلیغ‌گر رو نفهمیدم"


async def tab_loop():
    while True:
        try:
            await asyncio.sleep(20)
            t = settings["tab"]
            if not t["on"] or not t["text"] or not t["groups"]:
                continue
            for g in list(t["groups"]):
                now = time.time()
                if now - tab_last.get(g["id"], 0) < t["interval_min"] * 60:
                    continue
                try:
                    await client.send_message(g["id"], t["text"])
                    tab_last[g["id"]] = now
                except errors.FloodError as ex:
                    wait = getattr(ex, "seconds", 60)
                    tab_last[g["id"]] = now + wait
                    await say(f"⏳ تلگرام محدودیت زمانی داد برای «{g['title']}»، {wait} ثانیه صبر می‌کنم")
                except (errors.ChatWriteForbiddenError,
                        errors.UserBannedInChannelError,
                        errors.ChatAdminRequiredError,
                        errors.ChannelPrivateError):
                    t["groups"] = [x for x in t["groups"] if x["id"] != g["id"]]
                    if not t["groups"]:
                        t["on"] = False
                    save_settings()
                    await say(f"🚫 توی «{g['title']}» اجازه‌ی نوشتن ندارم (بن، محدود یا خارج شدم). از لیست حذفش کردم.")
                except Exception as ex:
                    tab_last[g["id"]] = now
                    await say(f"خطا در تبلیغ «{g['title']}»: {ex}")
                await asyncio.sleep(3)
        except Exception:
            traceback.print_exc()
            await asyncio.sleep(10)


# ---------- جواب خودکار: وقتی کسی بهت پیام خصوصی می‌ده (همیشه فعال) ----------
@client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
async def auto_reply(e):
    try:
        mode = settings["mode"]
        if mode == "off":
            return

        sender = await e.get_sender()
        if not sender or getattr(sender, "bot", False) or sender.id == 777000:
            return   # بات‌ها و پیام‌های سرویس تلگرام رو جواب نده

        name = " ".join(filter(None, [
            getattr(sender, "first_name", None),
            getattr(sender, "last_name", None),
            getattr(sender, "username", None),
        ]))
        allowed = settings["allowed"]
        if allowed and not any(a.lower() in name.lower() for a in allowed):
            return

        now = time.time()

        # حالت متن ثابت
        if mode == "text":
            cd = settings["cooldown_min"] * 60
            if cd and now - last_reply.get(sender.id, 0) < cd:
                return
            last_reply[sender.id] = now
            return await client.send_message(e.chat_id, settings["text"])

        # حالت هوشمند
        if not e.raw_text:
            return   # عکس، ویس و... رو جواب نده

        stamps = [x for x in hits.get(sender.id, []) if now - x < 3600]
        if len(stamps) >= 15:
            return   # سقف جواب در ساعت
        stamps.append(now)
        hits[sender.id] = stamps

        h = chats.setdefault(sender.id, [])
        h.append({"role": "user", "content": e.raw_text})
        del h[:-10]

        async with client.action(e.chat_id, "typing"):
            reply = await llm([{"role": "system", "content": settings["persona"]}] + h)

        reply = reply.strip()
        if not reply:
            return
        h.append({"role": "assistant", "content": reply})
        await client.send_message(e.chat_id, settings["prefix"] + reply)
        await say(f"💬 {name}: {e.raw_text}\n↩️ {reply}")
    except Exception as ex:
        traceback.print_exc()
        await say(f"خطا در پاسخ خودکار: {ex}")


# ---------- دستورهای تو توی Saved Messages ----------
async def process(e):
    global pending
    text = e.raw_text or ""
    t = text.strip()

    if not t or text.startswith(BOT_TAG):
        return

    # --- راهنما ---
    if t.lower() in ("/help", "help", "راهنما", "/راهنما"):
        return await say(HELP)

    # --- دستورهای ثابت پاسخ خودکار ---
    if t.startswith("متن جواب خودکار:"):
        new_text = t.split(":", 1)[1].strip()
        if not new_text:
            return await say("بعد از : متن رو بنویس")
        settings["text"] = new_text
        save_settings()
        return await say(f"متن جدید ذخیره شد:\n{new_text}")

    if t.startswith("شخصیت هوشمند:"):
        new_p = t.split(":", 1)[1].strip()
        if not new_p:
            return await say("بعد از : شخصیت و دستورها رو بنویس")
        settings["persona"] = new_p
        save_settings()
        return await say("شخصیت جدید ذخیره شد ✅")

    if t.startswith("فاصله جواب:"):
        try:
            n = max(0, int(float(t.split(":", 1)[1])))
        except Exception:
            return await say("عدد دقیقه رو بنویس، مثلاً: فاصله جواب: 30")
        settings["cooldown_min"] = n
        save_settings()
        if n == 0:
            return await say("حالا به همه‌ی پیام‌ها (متن ثابت) جواب می‌دم")
        return await say(f"حالا هر نفر هر {n} دقیقه یک بار جواب می‌گیره")

    if t == "وضعیت جواب خودکار":
        return await say(
            f"حالت: {MODE_NAMES[settings['mode']]}\nبرای: {who_text()}\n"
            f"فاصله‌ی جواب: {settings['cooldown_min']} دقیقه\n\n"
            f"متن ثابت:\n{settings['text']}\n\nشخصیت هوشمند:\n{settings['persona']}"
        )

    # --- دستورهای ثابت تبلیغ‌گر ---
    if t in ("تبلیغ روشن", "تبچی روشن"):
        return await say(await tab_action("on"))
    if t in ("تبلیغ خاموش", "تبچی خاموش"):
        return await say(await tab_action("off"))
    if t in ("وضعیت تبلیغ", "لیست گروه‌ها", "لیست گروه ها"):
        return await say(await tab_action("status"))
    if t.startswith("افزودن گروه:"):
        return await say(await tab_action("add_group", t.split(":", 1)[1]))
    if t.startswith("حذف گروه:"):
        return await say(await tab_action("remove_group", t.split(":", 1)[1]))
    if t.startswith("متن تبلیغ:"):
        return await say(await tab_action("set_text", t.split(":", 1)[1]))
    if t.startswith("فاصله تبلیغ:"):
        return await say(await tab_action("set_interval", t.split(":", 1)[1]))

    # --- تغییر سریع حالت پاسخ خودکار (بدون هوش مصنوعی) ---
    qm = quick_mode(t)
    if qm:
        settings["mode"] = qm
        if qm != "off":
            settings["allowed"] = []
        save_settings()
        extra = f"\nبرای: {who_text()}" if qm != "off" else ""
        return await say(f"حالت پاسخ خودکار: {MODE_NAMES[qm]}{extra}")

    # --- تایید یا لغو ارسال ---
    if pending and t in ("✅", "بله", "y"):
        ent = await find_chat(pending["to"])
        await client.send_message(ent, pending["text"])
        pending = None
        return await say("فرستاده شد ✅")

    if pending and t in ("❌", "نه", "n"):
        pending = None
        return await say("لغو شد")

    # --- بقیه‌ی پیام‌ها می‌رن پیش هوش مصنوعی ---
    try:
        act = await ask_llm(text)
    except Exception as ex:
        return await say(f"خطا: {ex}")

    tool = act.get("tool")

    if tool == "send_message":
        ent = await find_chat(act["to"])
        if not ent:
            return await say("همچین مخاطبی پیدا نکردم")
        pending = act
        await say(f"به «{act['to']}» این رو بفرستم؟\n\n{act['text']}\n\n✅ / ❌")

    elif tool == "mark_read":
        ent = await find_chat(act["to"])
        if not ent:
            return await say("همچین مخاطبی پیدا نکردم")
        await client.send_read_acknowledge(ent)
        await say("سین شد 👀")

    elif tool == "set_mode":
        mode = act.get("mode")
        if mode not in MODE_NAMES:
            return await say("نفهمیدم کدوم حالت رو می‌خوای (خاموش، متن ثابت یا هوشمند)")
        settings["mode"] = mode
        names = act.get("names")
        if isinstance(names, list):
            settings["allowed"] = [str(n).strip() for n in names if str(n).strip()]
        save_settings()
        extra = f"\nبرای: {who_text()}" if mode != "off" else ""
        await say(f"حالت پاسخ خودکار: {MODE_NAMES[mode]}{extra}")

    elif tool == "set_text":
        new_text = (act.get("text") or "").strip()
        if not new_text:
            return await say("متن جدید رو نفهمیدم")
        settings["text"] = new_text
        save_settings()
        await say(f"متن ثابت ذخیره شد:\n{new_text}")

    elif tool == "tab":
        await say(await tab_action(act.get("action", ""), str(act.get("value", ""))))

    else:
        await say(act.get("text", "؟"))


@client.on(events.NewMessage(chats="me", outgoing=True))
async def handler(e):
    try:
        await process(e)
    except Exception as ex:
        traceback.print_exc()
        await say(f"خطای داخلی: {ex}")


client.start()
client.loop.run_until_complete(say("ربات روشن شد ✅"))
client.loop.create_task(tab_loop())
client.run_until_disconnected()
