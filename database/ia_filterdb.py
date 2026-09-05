import logging
from struct import pack
import re
import base64
from pyrogram.file_id import FileId
from pymongo.errors import DuplicateKeyError
from umongo import Instance, Document, fields
from motor.motor_asyncio import AsyncIOMotorClient
from marshmallow.exceptions import ValidationError
import urllib.parse
from info import CAPTION_LANGUAGES, DATABASE_URI, DATABASE_URI2, DATABASE_NAME, COLLECTION_NAME, USE_CAPTION_FILTER, MAX_B_TN, MOVIE_UPDATE_CHANNEL, OWNERID, UPDATE_CHANNEL_HEADER, BOT_USERNAME
from utils import get_settings, save_group_settings, temp, get_status
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
#---------------------------------------------------------
# Some basic variables needed
tempDict = {'indexDB': DATABASE_URI}

# Primary DB
client = AsyncIOMotorClient(DATABASE_URI)
db = client[DATABASE_NAME]
instance = Instance.from_db(db)

#secondary db
client2 = AsyncIOMotorClient(DATABASE_URI2)
db2 = client2[DATABASE_NAME]
instance2 = Instance.from_db(db2)


# Primary DB Model
@instance.register
class Media(Document):
    file_id = fields.StrField(attribute='_id')
    file_ref = fields.StrField(allow_none=True)
    file_name = fields.StrField(required=True)
    file_size = fields.IntField(required=True)
    file_type = fields.StrField(allow_none=True)
    mime_type = fields.StrField(allow_none=True)
    caption = fields.StrField(allow_none=True)
    raw_file_id = fields.StrField(allow_none=True)  # Original Telegram file_id for send_cached_media

    class Meta:
        indexes = ('$file_name', )
        collection_name = COLLECTION_NAME

@instance2.register
class Media2(Document):
    file_id = fields.StrField(attribute='_id')
    file_ref = fields.StrField(allow_none=True)
    file_name = fields.StrField(required=True)
    file_size = fields.IntField(required=True)
    file_type = fields.StrField(allow_none=True)
    mime_type = fields.StrField(allow_none=True)
    caption = fields.StrField(allow_none=True)
    raw_file_id = fields.StrField(allow_none=True)  # Original Telegram file_id for send_cached_media

    class Meta:
        indexes = ('$file_name', )
        collection_name = COLLECTION_NAME

async def choose_mediaDB():
    """This Function chooses which database to use based on the value of indexDB key in the dict tempDict."""
    global saveMedia
    if tempDict['indexDB'] == DATABASE_URI:
        logger.info("Using first db (Media)")
        saveMedia = Media
    else:
        logger.info("Using second db (Media2)")
        saveMedia = Media2

async def save_file(bot, media):
  """Save file in database"""
  global saveMedia
  raw_file_id = media.file_id  # Preserve original Telegram file_id for send_cached_media
  file_id, file_ref = unpack_new_file_id(raw_file_id)
  file_name = re.sub(r"(_|\-|\.|\+)", " ", str(media.file_name))
  try:
    if saveMedia == Media2: 
        if await Media.count_documents({'file_id': file_id}, limit=1):
            logger.warning(f'{file_name} is already saved in primary database!')
            return False, 0
    file = saveMedia(
        file_id=file_id,
        file_ref=file_ref,
        file_name=file_name,
        file_size=media.file_size,
        file_type=media.file_type,
        mime_type=media.mime_type,
        caption=media.caption.html if media.caption else None,
        raw_file_id=raw_file_id,
    )
  except ValidationError:
    logger.exception('Error occurred while saving file in database')
    return False, 2
  else:
    try:
      await file.commit()
    except DuplicateKeyError:
      logger.warning(f'{getattr(media, "file_name", "NO_FILE")} is already saved in database')
      # Patch existing record with raw_file_id so re-indexing fixes broken files
      existing = await saveMedia.find_one({'file_id': file_id})
      if existing and not getattr(existing, 'raw_file_id', None):
          existing.raw_file_id = raw_file_id
          await existing.commit()
          logger.info(f'Updated existing record {file_name} with raw_file_id')
      return False, 0
    else:
        logger.info(f'{getattr(media, "file_name", "NO_FILE")} is saved to database')
        try:
            bot_id = getattr(getattr(bot, 'me', None), 'id', None) or int(BOT_TOKEN.split(":")[0])
            if await get_status(bot_id):
                await send_msg(bot, file.file_name, file.caption)
        except Exception as e:
            logger.error(f"Error triggering send_msg: {e}")
        return True, 1

async def get_search_results(chat_id, query, file_type=None, max_results=10, offset=0, filter=False):
    """For given query return (results, next_offset)"""
    if chat_id is not None:
        settings = await get_settings(int(chat_id))
        try:
            if settings['max_btn']:
                max_results = 10
            else:
                max_results = int(MAX_B_TN)
        except KeyError:
            await save_group_settings(int(chat_id), 'max_btn', False)
            settings = await get_settings(int(chat_id))
            if settings['max_btn']:
                max_results = 10
            else:
                max_results = int(MAX_B_TN)
    query = query.strip()
    if not query:
        raw_pattern = '.'
    elif ' ' not in query:
        raw_pattern = r'(\b|[\.\+\-_])' + query + r'(\b|[\.\+\-_])'
    else:
        raw_pattern = query.replace(' ', r'.*[\s\.\+\-_()]')
    
    try:
        regex = re.compile(raw_pattern, flags=re.IGNORECASE)
    except:
        return []

    if USE_CAPTION_FILTER:
        filter = {'$or': [{'file_name': regex}, {'caption': regex}]}
    else:
        filter = {'file_name': regex}

    if file_type:
        filter['file_type'] = file_type

    total_results = ((await Media.count_documents(filter))+(await Media2.count_documents(filter)))

    #verifies max_results is an even number or not
    if max_results%2 != 0: 
        logger.info(f"Since max_results is an odd number ({max_results}), bot will use {max_results+1} as max_results to make it even.")
        max_results += 1

    cursor = Media.find(filter)
    cursor2 = Media2.find(filter)

    cursor.sort('$natural', -1)
    cursor2.sort('$natural', -1)

    cursor2.skip(offset).limit(max_results)

    fileList2 = await cursor2.to_list(length=max_results)
    if len(fileList2)<max_results:
        next_offset = offset+len(fileList2)
        cursorSkipper = (next_offset-(await Media2.count_documents(filter)))
        cursor.skip(cursorSkipper if cursorSkipper>=0 else 0).limit(max_results-len(fileList2))
        fileList1 = await cursor.to_list(length=(max_results-len(fileList2)))
        files = fileList2+fileList1
        next_offset = next_offset + len(fileList1)
    else:
        files = fileList2
        next_offset = offset + max_results
    if next_offset >= total_results:
        next_offset = ''
    return files, next_offset, total_results


async def get_bad_files(query, file_type=None, filter=False):
    """For given query return (results, next_offset)"""
    query = query.strip()
    if not query:
        raw_pattern = '.'
    elif ' ' not in query:
        raw_pattern = r'(\b|[\.\+\-_])' + query + r'(\b|[\.\+\-_])'
    else:
        raw_pattern = query.replace(' ', r'.*[\s\.\+\-_()]')
    
    try:
        regex = re.compile(raw_pattern, flags=re.IGNORECASE)
    except:
        return []

    if USE_CAPTION_FILTER:
        filter = {'$or': [{'file_name': regex}, {'caption': regex}]}
    else:
        filter = {'file_name': regex}

    if file_type:
        filter['file_type'] = file_type

    cursor = Media.find(filter)
    cursor2 = Media2.find(filter)

    cursor.sort('$natural', -1)
    cursor2.sort('$natural', -1)

    files = ((await cursor2.to_list(length=(await Media2.count_documents(filter))))+(await cursor.to_list(length=(await Media.count_documents(filter)))))

    total_results = len(files)

    return files, total_results

def get_sendable_file_id(file_doc):
    """Reconstruct a complete Pyrogram file_id with file_reference embedded.

    The DB stores two fields:
      - file_id  : compact form (no file_reference) used as MongoDB _id
      - file_ref : base64-encoded file_reference bytes

    send_cached_media needs the file_reference for files the bot hasn't cached.
    We inject it back using FileId.decode + FileId.encode.
    Falls back to the compact file_id if anything goes wrong (works for old files).
    """
    # Prefer raw_file_id if it was stored (new indexing after code update)
    raw = getattr(file_doc, 'raw_file_id', None)
    if raw:
        return raw

    # Reconstruct from compact file_id + file_ref
    file_ref = getattr(file_doc, 'file_ref', None)
    if file_ref:
        try:
            decoded = FileId.decode(file_doc.file_id)
            decoded.file_reference = base64.urlsafe_b64decode(file_ref + '==')
            return decoded.encode()
        except Exception:
            pass

    # Fallback: compact file_id (works for old bot-indexed files)
    return file_doc.file_id


async def get_file_details(query):
    filter = {'file_id': query}
    cursor = Media.find(filter)
    filedetails = await cursor.to_list(length=1)
    if not filedetails:
        cursor2 = Media2.find(filter)
        filedetails = await cursor2.to_list(length=1)
    return filedetails


def encode_file_id(s: bytes) -> str:
    r = b""
    n = 0

    for i in s + bytes([22]) + bytes([4]):
        if i == 0:
            n += 1
        else:
            if n:
                r += b"\x00" + bytes([n])
                n = 0

            r += bytes([i])

    return base64.urlsafe_b64encode(r).decode().rstrip("=")

def encode_file_ref(file_ref: bytes) -> str:
    return base64.urlsafe_b64encode(file_ref).decode().rstrip("=")

def unpack_new_file_id(new_file_id):
    """Return file_id, file_ref"""
    decoded = FileId.decode(new_file_id)
    file_id = encode_file_id(
        pack(
            "<iiqq",
            int(decoded.file_type),
            decoded.dc_id,
            decoded.media_id,
            decoded.access_hash
        )
    )
    file_ref = encode_file_ref(decoded.file_reference)
    return file_id, file_ref


GENRE_LIST = [
    "Action", "Adventure", "Animation", "Biography", "Comedy", "Crime",
    "Documentary", "Drama", "Family", "Fantasy", "Film-Noir", "Game-Show",
    "History", "Horror", "Music", "Musical", "Mystery", "News", "Reality-TV",
    "Romance", "Sci-Fi", "Short", "Sport", "Talk-Show", "Thriller", "War", "Western"
]

def extract_languages(text):
    if not text:
        return ""
    found = []
    text_lower = text.lower()
    for lang in CAPTION_LANGUAGES:
        pattern = r'\b' + re.escape(lang.lower()) + r'\b'
        if re.search(pattern, text_lower):
            found.append(lang)
    if "hin" in text_lower and "Hindi" not in found:
        found.append("Hindi")
    if "eng" in text_lower and "English" not in found:
        found.append("English")
    if "kor" in text_lower and "Korean" not in found:
        found.append("Korean")
    if "tam" in text_lower and "Tamil" not in found:
        found.append("Tamil")
    if "tel" in text_lower and "Telugu" not in found:
        found.append("Telugu")
    if not found:
        if "dual" in text_lower:
            found.append("Dual Audio")
        elif "multi" in text_lower:
            found.append("Multi Audio")
    return ", ".join(found)

def extract_genres(text):
    if not text:
        return ""
    found = []
    text_lower = text.lower()
    for g in GENRE_LIST:
        if re.search(r'\b' + re.escape(g.lower()) + r'\b', text_lower):
            found.append(g)
    return ", ".join(found)

def parse_media_info(filename, caption=""):
    raw = filename or ""
    cap = caption or ""
    clean = re.sub(r'https?://\S+|www\.\S+', '', raw)
    clean = re.sub(r'\(\@\S+\)|\[\@\S+\]|\b@\S+', '', clean)
    clean = re.sub(r'\[.*?\]|\(.*?\)', ' ', clean)
    clean = re.sub(r'[_.\-+]', ' ', clean)
    clean = re.sub(r'\s+', ' ', clean).strip()

    # Season / Episode / Year detection
    se_pattern = r'(?i)\bs\s*0*(\d{1,2})\s*e\s*0*(\d{1,3})\b'
    season_pattern = r'(?i)\b(?:s|season)\s*0*(\d{1,2})\b'
    ep_pattern = r'(?i)\b(?:e|ep|episode)\s*0*(\d{1,3})\b'
    year_pattern = r'\b(19\d\d|20\d\d)\b'

    se_match = re.search(se_pattern, clean)
    season_match = re.search(season_pattern, clean)
    episode_match = re.search(ep_pattern, clean)
    year_match = re.search(year_pattern, clean)

    is_series = bool(se_match or season_match or episode_match or "series" in (raw + " " + cap).lower() or "season" in (raw + " " + cap).lower())

    season_num = None
    if se_match:
        season_num = int(se_match.group(1))
        title_part = clean[:se_match.start()]
    elif season_match:
        season_num = int(season_match.group(1))
        title_part = clean[:season_match.start()]
    elif episode_match:
        title_part = clean[:episode_match.start()]
    elif year_match:
        title_part = clean[:year_match.start()]
    else:
        title_part = clean

    year_val = year_match.group(1) if year_match else None

    junk_terms = [
        r'\b\d{3,4}p\b', r'\b4k\b', r'\b2k\b', r'\bhdrip\b', r'\bweb-?dl\b', r'\bwebrip\b',
        r'\bbluray\b', r'\bdvdrip\b', r'\bhevc\b', r'\bx264\b', r'\bx265\b', r'\b10bit\b',
        r'\baac(?:\d(?:\.\d)?)?\b', r'\bdual audio\b', r'\bmulti audio\b', r'\besub\b', r'\bmkv\b', r'\bmp4\b',
        r'\bavi\b', r'\bcomplete\b', r'\ball episodes\b', r'\bhindi\b', r'\benglish\b',
        r'\btamil\b', r'\btelugu\b', r'\bkorean\b', r'\bhdcam\b', r'\bpredvd\b', r'\bdts\b',
        r'\bhdtv\b', r'\bseries\b', r'\bseason\b'
    ]
    for term in junk_terms:
        title_part = re.sub(term, '', title_part, flags=re.IGNORECASE)

    title = re.sub(r'\s+', ' ', title_part).strip(' -_.:')
    if not title:
        title = raw.rsplit('.', 1)[0]

    if is_series:
        s_tag = f"S{season_num:02d}" if season_num else "S01"
        display_title = f"{title} {s_tag}"
        tag = "#SERIES"
        dedup_key = f"{title.lower()}_{s_tag.lower()}"
        search_query = f"{title} {s_tag}"
    else:
        display_title = f"{title} ({year_val})" if year_val else title
        tag = "#MOVIE"
        dedup_key = f"{title.lower()}_{year_val or ''}"
        search_query = f"{title} {year_val}" if year_val else title

    combined_text = f"{raw} {cap}"
    langs = extract_languages(combined_text)
    if not langs:
        langs = "Hindi, English"

    genres = extract_genres(combined_text)
    if not genres:
        genres = "Crime, Drama, Mystery" if is_series else "Action, Drama"

    encoded_q = urllib.parse.quote(search_query)
    imdb_link = f"https://www.imdb.com/find/?q={encoded_q}"
    tmdb_link = f"https://www.themoviedb.org/search?query={encoded_q}"

    clean_btn_query = re.sub(r'[^a-zA-Z0-9]+', '-', search_query).strip('-')
    header = UPDATE_CHANNEL_HEADER or "VeloraFilms"

    msg = (
        f"<b>{header} #PREMIUM</b>\n"
        f"<b>✅ {display_title} {tag}</b>\n\n"
        f"<blockquote><b>🎙 {langs} ❞</b></blockquote>\n\n"
        f"<b><a href=\"{imdb_link}\">⭐ IMDb</a> | <a href=\"{tmdb_link}\">🎭 TMDB</a></b>\n"
        f"<b>🎬 Genre: {genres}</b>"
    )
    return {
        "text": msg,
        "dedup_key": dedup_key,
        "search_query": search_query,
        "clean_btn_query": clean_btn_query
    }

async def send_msg(bot, filename, caption):
    if not MOVIE_UPDATE_CHANNEL:
        return
    try:
        parsed = parse_media_info(filename, caption)
        text = parsed["text"]
        btn_query = parsed["clean_btn_query"]
        bot_username = getattr(temp, "U_NAME", None) or getattr(bot, "username", None) or getattr(getattr(bot, "me", None), "username", None) or BOT_USERNAME or "VeloraMoviesBot"
        if bot_username.startswith('@'):
            bot_username = bot_username[1:]
        btn = [[InlineKeyboardButton('🔍 Tap To Search ↗', url=f"https://t.me/{bot_username}?start=getfile-{btn_query}")]]

        await bot.send_message(
            chat_id=MOVIE_UPDATE_CHANNEL,
            text=text,
            reply_markup=InlineKeyboardMarkup(btn),
            disable_web_page_preview=True
        )
        logger.info(f"Successfully posted update notification for '{filename}' in {MOVIE_UPDATE_CHANNEL}")
    except Exception as e:
        logger.exception(f"Failed to send movie update to {MOVIE_UPDATE_CHANNEL}: {e}")






