import os
import re
import sys

# Load .env file if python-dotenv is installed (never overrides existing env vars).
try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
    pass

from Script import script

ENV = os.environ

TRUE_VALUES = {"true", "yes", "1", "enable", "enabled", "on", "y"}
FALSE_VALUES = {"false", "no", "0", "disable", "disabled", "off", "n"}

# Kept for older modules that import or reuse this pattern.
id_pattern = re.compile(r"^-?\d+$")


def env_str(name, default=""):
    return str(ENV.get(name, default))


def env_int(name, default=0):
    try:
        return int(ENV.get(name, default))
    except (TypeError, ValueError):
        return int(default)


def env_float(name, default=0.0, minimum=None):
    try:
        value = float(ENV.get(name, default))
    except (TypeError, ValueError):
        value = float(default)
    return max(minimum, value) if minimum is not None else value


def env_bool(name, default=False):
    value = ENV.get(name)
    if value is None:
        return default
    value = str(value).strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    return default


def is_enabled(value, default):
    value = str(value).strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    return default


def get_float_env(name, default):
    return env_float(name, default, minimum=0.0)


def parse_id(value):
    value = str(value).strip()
    return int(value) if id_pattern.fullmatch(value) else value


def env_id(name, default=None):
    value = ENV.get(name, default)
    if value in (None, ""):
        return None
    return parse_id(value)


def env_id_list(name, default=""):
    return [parse_id(item) for item in env_str(name, default).split() if item]


def env_int_list(name, default=""):
    return [int(item) for item in env_str(name, default).split() if id_pattern.fullmatch(item)]


def build_url():
    scheme = "https" if HAS_SSL else "http"
    return f"{scheme}://{FQDN}/"


# Core bot credentials
SESSION = env_str("SESSION")
API_ID = env_int("API_ID")
API_HASH = env_str("API_HASH")
BOT_TOKEN = env_str("BOT_TOKEN")
BOT_USERNAME = env_str("BOT_USERNAME", "VeloraMoviesBot")
SESSION_NAME = env_str("SESSION_NAME", "VeloraFilms")

# Images and media
DEFAULT_IMAGE = "https://pictr.com/images/2026/08/06/xRsLXZ.jpg"
PICS = env_str("PICS", DEFAULT_IMAGE).split()
NOR_IMG = env_str("NOR_IMG", DEFAULT_IMAGE)
MELCOW_VID = env_str("MELCOW_VID", DEFAULT_IMAGE)
SPELL_IMG = env_str("SPELL_IMG", DEFAULT_IMAGE)
FSUB_PICS = env_str("FSUB_PICS", DEFAULT_IMAGE).split()
SUBSCRIPTION = env_str("SUBSCRIPTION", "https://pictr.com/images/2026/08/06/xRsLXZ.jpg")

# Admins, users, and channels
ADMINS = env_id_list("ADMINS", "6093410646")
auth_users = env_id_list("AUTH_USERS")
AUTH_USERS = auth_users + ADMINS if auth_users else []
PREMIUM_USER = env_id_list("PREMIUM_USER")

CHANNELS = env_id_list("CHANNELS", "-1003816028004")
LOG_CHANNEL = env_int("LOG_CHANNEL", -1003908851955)
BIN_CHANNEL = env_int("BIN_CHANNEL", -1003908851955)
MOVIE_UPDATE_CHANNEL = env_int("MOVIE_UPDATE_CHANNEL", -1003924674887)
PREMIUM_LOGS = env_int("PREMIUM_LOGS", -1003908851955)
VERIFIED_LOG = env_int("VERIFIED_LOG", -1003949787884)
DELETE_CHANNELS = env_id_list("DELETE_CHANNELS")
FILE_STORE_CHANNEL = env_int_list("FILE_STORE_CHANNEL")

auth_channel = env_str("AUTH_CHANNEL", "-1003930642871")
auth_grp = ENV.get("AUTH_GROUP")
support_chat_id = env_str("SUPPORT_CHAT_ID", "-1003924674887")
reqst_channel = env_str("REQST_CHANNEL_ID", "-1003924674887")

AUTH_CHANNEL = env_id("AUTH_CHANNEL", "-1003930642871")
AUTH_GROUPS = env_int_list("AUTH_GROUP", "-1003645361732") if auth_grp else None
MULTI_FSUB = env_int_list("MULTI_FSUB", "-1003930642871")
REQST_CHANNEL = env_id("REQST_CHANNEL_ID", "-1003924674887")
SUPPORT_CHAT_ID = env_id("SUPPORT_CHAT_ID", "-1003924674887")

# Database
DATABASE_URI0 = env_str("DATABASE_URI0")          # non-media (required)
DATABASE_URI = env_str("DATABASE_URI")             # legacy media DB1 alias
DATABASE_URI2 = env_str("DATABASE_URI2")           # legacy media DB2 alias

# Media databases: prefer DATABASE_URIS (comma-separated), fall back to legacy vars
_media_uris_raw = env_str("DATABASE_URIS")
if _media_uris_raw:
    DATABASE_URIS = [u.strip() for u in _media_uris_raw.split(",") if u.strip()]
else:
    DATABASE_URIS = [u for u in (DATABASE_URI, DATABASE_URI2) if u]

DATABASE_NAME = env_str("DATABASE_NAME", "Movies")
COLLECTION_NAME = env_str("COLLECTION_NAME", "VF_files")

# ---------- Startup validation ----------
_REQUIRED_STR = {"SESSION": SESSION, "API_HASH": API_HASH, "BOT_TOKEN": BOT_TOKEN, "DATABASE_URI0": DATABASE_URI0}
_missing = [k for k, v in _REQUIRED_STR.items() if not v]
if not ENV.get("API_ID"):
    _missing.append("API_ID")
_sep = ", "
if _missing:
    print(f"FATAL: Missing required env var(s): {_sep.join(sorted(_missing))}", file=sys.stderr)
    sys.exit(1)
if not DATABASE_URIS:
    print("FATAL: No media DB URI. Set DATABASE_URIS or DATABASE_URI/DATABASE_URI2.", file=sys.stderr)
    sys.exit(1)

# Feature switches
CACHE_TIME = env_int("CACHE_TIME", 300)
USE_CAPTION_FILTER = env_bool("USE_CAPTION_FILTER", True)
MOVIE_UPDATE_NOTIFICATION = env_bool("MOVIE_UPDATE_NOTIFICATION", True)
IMAGE_FETCH = env_bool("IMAGE_FETCH", True)
VERIFY = env_bool("VERIFY", True)
IS_SHORTLINK = env_bool("IS_SHORTLINK", False)
IS_TUTORIAL = env_bool("IS_TUTORIAL", True)
NO_RESULTS_MSG = env_bool("NO_RESULTS_MSG", True)
MAX_BTN = env_bool("MAX_BTN", True)
P_TTI_SHOW_OFF = env_bool("P_TTI_SHOW_OFF", False)
IMDB = env_bool("IMDB", False)
TMDB_API_KEY = env_str("TMDB_API_KEY")
AUTO_FFILTER = env_bool("AUTO_FFILTER", True)
AUTO_DELETE = env_bool("AUTO_DELETE", True)
SINGLE_BUTTON = env_bool("SINGLE_BUTTON", False)
LONG_IMDB_DESCRIPTION = env_bool("LONG_IMDB_DESCRIPTION", False)
SPELL_CHECK_REPLY = env_bool("SPELL_CHECK_REPLY", True)
MELCOW_NEW_USERS = env_bool("MELCOW_NEW_USERS", False)
PROTECT_CONTENT = env_bool("PROTECT_CONTENT", True)
PUBLIC_FILE_STORE = env_bool("PUBLIC_FILE_STORE", True)
PM_SEARCH = env_bool("PM_SEARCH", True)
EMOJI_MODE = env_bool("EMOJI_MODE", True)
STREAM_MODE = env_bool("STREAM_MODE", False)
NO_PORT = env_bool("NO_PORT", False)
HAS_SSL = env_bool("HAS_SSL", True)

# Timers, limits, and templates
VERIFY_EXPIRE = env_int("VERIFY_EXPIRE", 24)
DELETE_TIME = env_int("DELETE_TIME", 300)
MAX_B_TN = env_str("MAX_B_TN", "5")
MAX_LIST_ELM = ENV.get("MAX_LIST_ELM")
INDEX_INTERVAL = get_float_env("INDEX_INTERVAL", 1.0)
INDEX_REQ_CHANNEL = env_int("INDEX_REQ_CHANNEL", LOG_CHANNEL)
CUSTOM_FILE_CAPTION = ENV.get("CUSTOM_FILE_CAPTION", script.CAPTION)
BATCH_FILE_CAPTION = ENV.get("BATCH_FILE_CAPTION", CUSTOM_FILE_CAPTION)
IMDB_TEMPLATE = ENV.get("IMDB_TEMPLATE", script.IMDB_TEMPLATE_TXT)

# Links and external services
SHORTLINK_URL = env_str("SHORTLINK_URL", "shortxlinks.com/")
SHORTLINK_API = env_str("SHORTLINK_API")
TUTORIAL = env_str("TUTORIAL", "https://t.me/Infinix_Tutorial/14")
HOW_TO_VERIFY = env_str("HOW_TO_VERIFY", "https://t.me/Infinix_Tutorial/14")
SUPPORT_CHAT = env_str("SUPPORT_CHAT", "https://t.me/Infinix_Support")
GRP_LNK = env_str("GRP_LNK", "https://t.me/VeloraFilms")
CHNL_LNK = env_str("CHNL_LNK", "https://t.me/VeloraFilms")
OWNER_LNK = env_str("OWNER_LNK", "https://t.me/DmSukunaa")
MOVIE_UPDATE_CHANNEL_LNK = env_str("MOVIE_UPDATE_CHANNEL_LNK", "https://t.me/VeloraFilms")
UPDATE_CHANNEL_HEADER = env_str("UPDATE_CHANNEL_HEADER", "VeloraFilms")

# Payments and ownership
QR_CODE = env_str("QR_CODE", "https://envs.sh/Wdj.jpg")
OWNER_UPI_ID = env_str("OWNER_UPI_ID", "imsourav@fam")
OWNERID = env_int("OWNERID", 8376881510)

# Auto approve
CHAT_ID = env_id_list("CHAT_ID", "-1003856324938")
TEXT = ENV.get("APPROVED_WELCOME_TEXT", "<b>{mention},\n\nʏᴏᴜʀ ʀᴇǫᴜᴇsᴛ ᴛᴏ ᴊᴏɪɴ {title} ɪs ᴀᴘᴘʀᴏᴠᴇᴅ.\n\‣ ᴘᴏᴡᴇʀᴇᴅ ʙʏ @Infinix_Syndicate</b>")
APPROVED = env_str("APPROVED_WELCOME", "on").lower()

# Web server and client runtime
PORT = env_str("PORT", "8080")
ON_HEROKU = "DYNO" in ENV
APP_NAME = env_str("APP_NAME") if ON_HEROKU else None
BIND_ADRESS = env_str("WEB_SERVER_BIND_ADDRESS", "0.0.0.0")
FQDN = env_str("FQDN", BIND_ADRESS) if not ON_HEROKU or ENV.get("FQDN") else f"{APP_NAME}.herokuapp.com"
URL = build_url()
SLEEP_THRESHOLD = env_int("SLEEP_THRESHOLD", 60)
WORKERS = env_int("WORKERS", 4)
MULTI_CLIENT = False
name = env_str("name", "Deendayal")
PING_INTERVAL = env_int("PING_INTERVAL", 1200)

# Search and display metadata
MSG_ALRT = env_str("MSG_ALRT", "sʜᴀʀᴇ ᴀɴᴅ sᴜᴘᴘᴏʀᴛ ᴜs")
CAPTION_LANGUAGES = [
    "Bhojpuri", "Hindi", "Bengali", "Tamil", "English", "Bangla", "Telugu",
    "Malayalam", "Kannada", "Marathi", "Punjabi", "Bengoli", "Gujrati",
    "Korean", "Gujarati", "Spanish", "French", "German", "Chinese", "Arabic",
    "Portuguese", "Russian", "Japanese", "Odia", "Assamese", "Urdu",
]
LANGUAGES = ["malayalam", "", "tamil", "", "english", "", "hindi", "", "telugu", "", "kannada", "", "gujarati", "", "marathi", "", "punjabi", ""]
QUALITIES = ["360P", "", "480P", "", "720P", "", "1080P", "", "1440P", "", "2160P", ""]
SEASONS = [f"season {season}" for season in range(1, 11)]
REACTIONS = [
    "😱", "✍️", "🤗", "🫣",
    "☃️", "🎇", "🤪", "🗿", "🆒", "💘", "🙉",
    "🦄", "😘", "💊", "🙈", "😎", "👾", "🤷‍♂️",
    "🤷", "🤷‍♀️", "😡",

    "❤️", "👍", "👎", "🔥", "🥰", "👏", "😁",
    "🤔", "🤯", "🤬", "😔", "🎉", "🤩",
    "🤢", "💩", "🙏", "👌", "🕊️", "🤡", "😯",
    "😌", "😍", "🐳", "❤️‍🔥", "🌚", "🌭", "💯",
    "😂", "⚡️", "🍌", "🏆", "💔", "😏", "😐",
    "🍓", "🍾", "💋", "🖕", "😈", "😪", "😭",
    "🤓", "👻", "👱‍♀️", "👀", "🎃", "🙊", "😴"
]


# Command admin
commands = [
    """• /system - <code>sʏsᴛᴇᴍ ɪɴғᴏʀᴍᴀᴛɪᴏɴ</code>
• /del_msg - <code>ʀᴇᴍᴏᴠᴇ ғɪʟᴇ ɴᴀᴍᴇ ᴄᴏʟʟᴇᴄᴛɪᴏɴ ɴᴏтɪғɪᴄᴀᴛɪᴏн...</code>
• /movie_update - <code>ᴏɴ ᴏғғ ᴀᴄᴄᴏʀᴅɪɴɢ ʏᴏᴜʀ ɴᴇᴇᴅᴇᴅ...</code>
• /pm_search - <code>ᴘᴍ sᴇᴀʀᴄʜ ᴏɴ ᴏғғ ᴀᴄᴄᴏʀᴅɪɴɢ ʏᴏᴜʀ ɴᴇᴇᴅᴇᴅ...</code>
• /logs - <code>ɢᴇᴛ ᴛʜᴇ ʀᴇᴄᴇɴᴛ ᴇʀʀᴏʀꜱ.</code>
• /delete - <code>ᴅᴇʟᴇᴛᴇ ᴀ ꜱᴘᴇᴄɪꜰɪᴄ ꜰɪʟᴇ ꜰʀᴏᴍ ᴅʙ.</code>
• /users - <code>ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴍʏ ᴜꜱᴇʀꜱ ᴀɴᴅ ɪᴅꜱ.</code>
• /chats - <code>ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴍʏ ᴄʜᴀᴛꜱ ᴀɴᴅ ɪᴅꜱ.</code>
• /leave  - <code>ʟᴇᴀᴠᴇ ꜰʀᴏᴍ ᴀ ᴄʜᴀᴛ.</code>
• /disable  -  <code>ᴅɪꜱᴀʙʟᴇ ᴀ ᴄʜᴀᴛ.</code>""",

    """• /ban  - <code>ʙᴀɴ ᴀ ᴜꜱᴇʀ.</code>
• /unban  - <code>ᴜɴʙᴀɴ ᴀ ᴜꜱᴇʀ.</code>
• /channel - <code>ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴛᴏᴛᴀʟ ᴄᴏɴɴᴇᴄᴛᴇᴅ ɢʀᴏᴜᴘꜱ.</code>
• /broadcast - <code>ʙʀᴏᴀᴅᴄᴀꜱᴛ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴀʟʟ ᴜꜱᴇʀꜱ.</code>
• /grp_broadcast - <code>Bʀᴏᴀᴅᴄᴀsᴛ ᴀ ᴍᴇssᴀɢᴇ ᴛᴏ ᴀʟʟ ᴄᴏɴɴᴇᴄᴛᴇᴅ ɢʀᴏᴜᴘs</code>
• /clear_junk -  <code> ᴄʟᴇᴀʀ ᴜsᴇʀ ᴊᴜɴᴋ  </code>
• /junk_group -  <code> ᴄʟᴇᴀʀ ɢʀᴏᴜᴘ ᴊᴜɴᴋ  </code>
• /gfilter - <code>ᴀᴅᴅ ɢʟᴏʙᴀʟ ғɪʟᴛᴇʀs.</code>
• /gfilters - <code>ᴠɪᴇᴡ ʟɪsᴛ ᴏғ ᴀʟʟ ɢʟᴏʙᴀʟ ғɪʟᴛᴇʀs.</code>
• /delg - <code>ᴅᴇʟᴇᴛᴇ ᴀ sᴘᴇᴄɪғɪᴄ ɢʟᴏʙᴀʟ ғɪʟᴛᴇʀ.</code>
• /delallg - <code>ᴅᴇʟᴇᴛᴇ ᴀʟʟ Gғɪʟᴛᴇʀs ғʀᴏᴍ ᴛʜᴇ ʙᴏᴛ's ᴅᴀᴛᴀʙᴀsᴇ.</code>
• /deletefiles - <code>ᴅᴇʟᴇᴛᴇ CᴀᴍRɪᴘ ᴀɴᴅ PʀᴇDVD ғɪʟᴇs ғʀᴏᴍ ᴛʜᴇ ʙᴏᴛ's ᴅᴀᴛᴀʙᴀsᴇ.</code>
• /send - <code>ꜱᴇɴᴅ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴀ ᴘᴀʀᴛɪᴄᴜʟᴀʀ ᴜꜱᴇʀ.</code>""",

    """• /add_premium - <code>ᴀᴅᴅ ᴀɴʏ ᴜꜱᴇʀ ᴛᴏ ᴘʀᴇᴍɪᴜᴍ.</code>
• /remove_premium - <code>ʀᴇᴍᴏᴠᴇ ᴀɴʏ ᴜꜱᴇʀ ꜰʀᴏᴍ ᴘʀᴇᴍɪᴜᴍ.</code>
• /premium_users - <code>ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴘʀᴇᴍɪᴜᴍ ᴜꜱᴇʀꜱ.</code>
• /get_premium - <code>ɢᴇᴛ ɪɴꜰᴏ ᴏꜰ ᴀɴʏ ᴘʀᴇᴍɪᴜᴍ ᴜꜱᴇʀ.</code>
• /restart - <code>ʀᴇꜱᴛᴀʀᴛ ᴛʜᴇ ʙᴏᴛ.</code>"""
]

# ============================
# Command Bot
# ============================
Bot_cmds = {
    "start": "Sᴛᴀʀᴛ Mᴇ Bᴀʙʏ",
    "alive": " Cʜᴇᴄᴋ Bᴏᴛ Aʟɪᴠᴇ ᴏʀ Nᴏᴛ ",
    "settings": "ᴄʜᴀɴɢᴇ sᴇᴛᴛɪɴɢs",
    "id": "ɢᴇᴛ ɪᴅ ᴛᴇʟᴇɢʀᴀᴍ ",
    "info": "Gᴇᴛ Usᴇʀ ɪɴғᴏ ",
    "system": "sʏsᴛᴇᴍ ɪɴғᴏʀᴍᴀᴛɪᴏɴ",
    "del_msg": "ʀᴇᴍᴏᴠᴇ ғɪʟᴇ ɴᴀᴍᴇ ᴄᴏʟʟᴇᴄᴛɪᴏɴ ɴᴏтɪғɪᴄᴀᴛɪᴏɴ...",
    "movie_update": "ᴏɴ ᴏғғ ᴀᴄᴄᴏʀᴅɪɴɢ ʏᴏᴜʀ ɴᴇᴇᴅᴇᴅ...",
    "pm_search": "ᴘᴍ sᴇᴀʀᴄʜ ᴏɴ ᴏғғ ᴀᴄᴄᴏʀᴅɪɴɢ ʏᴏᴜʀ ɴᴇᴇᴅᴇᴅ...",
    "trendlist": "Gᴇᴛ Tᴏᴘ Tʀᴀɴᴅɪɴɢ Sᴇᴀʀᴄʜ Lɪsᴛ",
    "logs": "ɢᴇᴛ ᴛʜᴇ ʀᴇᴄᴇɴᴛ ᴇʀʀᴏʀꜱ.",
    "delete": "ᴅᴇʟᴇᴛᴇ ᴀ ꜱᴘᴇᴄɪꜰɪᴄ ꜰɪʟᴇ ꜰʀᴏᴍ ᴅʙ.",
    "users": "ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴍʏ ᴜꜱᴇʀꜱ ᴀɴᴅ ɪᴅꜱ.",
    "chats": "ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴍʏ ᴄʜᴀᴛꜱ ᴀɴᴅ ɪᴅꜱ.",
    "leave": "ʟᴇᴀᴠᴇ ꜰʀᴏᴍ ᴀ ᴄʜᴀᴛ.",
    "disable": "ᴅɪꜱᴀʙʟᴇ ᴀ ᴄʜᴀᴛ.",
    "ban": "ʙᴀɴ ᴀ ᴜꜱᴇʀ.",
    "unban": "ᴜɴʙᴀɴ ᴀ ᴜꜱᴇʀ.",
    "channel": "ɢᴇᴛ ʟɪꜱᴛ ᴏғ ᴛᴏᴛᴀʟ ᴄᴏɴɴᴇᴄᴛᴇᴅ ɢʀᴏᴜᴘꜱ.",
    "broadcast": "ʙʀᴏᴀᴅᴄᴀꜱᴛ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴀʟʟ ᴜꜱᴇʀꜱ.",
    "grp_broadcast": "ʙʀᴏᴀᴅᴄᴀsᴛ ᴀ ᴍᴇssᴀɢᴇ ᴛᴏ ᴀʟʟ ᴄᴏɴɴᴇᴄᴛᴇᴅ ɢʀᴏᴜᴘs",
    "clear_junk": "ᴄʟᴇᴀʀ ᴜsᴇʀ ᴊᴜɴᴋ",
    "junk_group": "ᴄʟᴇᴀʀ ɢʀᴏᴜᴘ ᴊᴜɴᴋ",
    "gfilter": "ᴀᴅᴅ ɢʟᴏʙᴀʟ ғɪʟᴛᴇʀs.",
    "gfilters": "ᴠɪᴇᴡ ʟɪsᴛ ᴏғ ᴀʟʟ ɢʟᴏʙᴀʟ ғɪʟᴛᴇʀs.",
    "delg": "ᴅᴇʟᴇᴛᴇ ᴀ sᴘᴇᴄɪғɪᴄ ɢʟᴏʙᴀʟ ғɪʟᴛᴇʀ.",
    "delallg": "ᴅᴇʟᴇᴛᴇ ᴀʟʟ Gғɪʟᴛᴇʀs ғʀᴏᴍ ᴛʜᴇ ʙᴏᴛ's ᴅᴀᴛᴀʙᴀsᴇ.",
    "deletefiles": "ᴅᴇʟᴇᴛᴇ CᴀᴍRɪᴘ ᴀɴᴅ PʀᴇDVD ғɪʟᴇs ғʀᴏᴍ ᴛʜᴇ ʙᴏᴛ's ᴅᴀᴛᴀʙᴀsᴇ.",
    "send": "ꜱᴇɴᴅ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴀ ᴘᴀʀᴛɪᴄᴜʟᴀʀ ᴜꜱᴇʀ.",
    "add_premium": "ᴀᴅᴅ ᴀɴʏ ᴜꜱᴇʀ ᴛᴏ ᴘʀᴇᴍɪᴜᴍ.",
    "remove_premium": "ʀᴇᴍᴏᴠᴇ ᴀɴʏ ᴜꜱᴇʀ ꜰʀᴏᴍ ᴘʀᴇᴍɪᴜᴍ.",
    "premium_users": "ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴘʀᴇᴍɪᴜᴍ ᴜꜱᴇʀꜱ.",
    "get_premium": "ɢᴇᴛ ɪɴꜰᴏ ᴏꜰ ᴀɴʏ ᴘʀᴇᴍɪᴜᴍ ᴜꜱᴇʀ.",
    "restart": "ʀᴇꜱᴛᴀʀᴛ ᴛʜᴇ ʙᴏᴛ."
}




# Startup configuration summary
LOG_STR = "\n".join([
    "Current Customized Configurations are:-",
    "IMDB Results are enabled, Bot will be showing imdb details for your queries." if IMDB else "IMDB Results are disabled.",
    "P_TTI_SHOW_OFF found, Users will be redirected to send /start to Bot PM instead of sending file directly." if P_TTI_SHOW_OFF else "P_TTI_SHOW_OFF is disabled, files will be sent in PM instead of starting the bot.",
    "SINGLE_BUTTON is found, filename and file size will be shown in a single button instead of two separate buttons." if SINGLE_BUTTON else "SINGLE_BUTTON is disabled, filename and file size will be shown as different buttons.",
    f"CUSTOM_FILE_CAPTION enabled with value {CUSTOM_FILE_CAPTION}, your files will be sent along with this customized caption." if CUSTOM_FILE_CAPTION else "No CUSTOM_FILE_CAPTION Found, Default captions of file will be used.",
    "Long IMDB storyline enabled." if LONG_IMDB_DESCRIPTION else "LONG_IMDB_DESCRIPTION is disabled, Plot will be shorter.",
    "Spell Check Mode is enabled, bot will be suggesting related movies if movie name is misspelled." if SPELL_CHECK_REPLY else "Spell Check Mode is disabled.",
])

