import logging
from struct import pack
import re
import base64
from pyrogram.file_id import FileId
from pymongo.errors import DuplicateKeyError, OperationFailure
from umongo import Instance, Document, fields
from motor.motor_asyncio import AsyncIOMotorClient
from marshmallow.exceptions import ValidationError
import urllib.parse
from info import (
    CAPTION_LANGUAGES, DATABASE_URIS, DATABASE_NAME, COLLECTION_NAME,
    USE_CAPTION_FILTER, MAX_B_TN, MOVIE_UPDATE_CHANNEL,
    UPDATE_CHANNEL_HEADER, BOT_USERNAME, BOT_TOKEN,
)
from utils import get_settings, save_group_settings, temp, get_status
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def _make_media_model(inst, name):
    """Factory: register a Media document on *inst*."""
    @inst.register
    class _Media(Document):
        file_id = fields.StrField(attribute='_id')
        file_ref = fields.StrField(allow_none=True)
        file_name = fields.StrField(required=True)
        file_size = fields.IntField(required=True)
        file_type = fields.StrField(allow_none=True)
        mime_type = fields.StrField(allow_none=True)
        caption = fields.StrField(allow_none=True)
        raw_file_id = fields.StrField(allow_none=True)

        class Meta:
            indexes = ('$file_name', )
            collection_name = COLLECTION_NAME

    _Media.__name__ = name
    _Media.__qualname__ = name
    return _Media


media_clients = []
media_dbs = []
media_models = []

for _i, _uri in enumerate(DATABASE_URIS):
    _client = AsyncIOMotorClient(_uri)
    _db = _client[DATABASE_NAME]
    _inst = Instance.from_db(_db)
    _model = _make_media_model(_inst, f"Media{_i}")
    media_clients.append(_client)
    media_dbs.append(_db)
    media_models.append(_model)

_full_dbs: set = set()
_all_full_logged = False


async def ensure_all_indexes():
    """Build text indexes on every media DB. Never abort startup on error."""
    for i, model in enumerate(media_models):
        try:
            await model.ensure_indexes()
            logger.info("Media DB %d: indexes ensured", i)
        except Exception as e:
            logger.error("Media DB %d: failed to ensure indexes: %s", i, e)


async def save_file(bot, media):
    """Save file — tries each media DB; skips full/unreachable DBs."""
    global _all_full_logged

    raw_file_id = media.file_id
    file_id, file_ref = unpack_new_file_id(raw_file_id)
    file_name = re.sub(r"(_|\-|\.|\+)", " ", str(media.file_name))

    # Duplicate check across ALL media DBs
    for model in media_models:
        try:
            if await model.count_documents({'file_id': file_id}, limit=1):
                logger.warning('%s is already saved in database', file_name)
                return False, 0
        except Exception:
            pass  # skip unreachable/full DBs for dup-check

    # Write to first DB with space
    for idx, model in enumerate(media_models):
        if idx in _full_dbs:
            continue
        try:
            file = model(
                file_id=file_id, file_ref=file_ref, file_name=file_name,
                file_size=media.file_size, file_type=media.file_type,
                mime_type=media.mime_type,
                caption=media.caption.html if media.caption else None,
                raw_file_id=raw_file_id,
            )
        except ValidationError:
            logger.exception('Validation error building media document')
            return False, 2

        try:
            await file.commit()
        except DuplicateKeyError:
            logger.warning('%s already in media DB %d', file_name, idx)
            existing = await model.find_one({'file_id': file_id})
            if existing and not getattr(existing, 'raw_file_id', None):
                existing.raw_file_id = raw_file_id
                await existing.commit()
            return False, 0
        except OperationFailure as e:
            if e.code == 8000:
                logger.warning("Media DB %d over quota (Atlas 8000). Trying next.", idx)
                _full_dbs.add(idx)
                continue
            logger.exception('OperationFailure saving to DB %d', idx)
            return False, 2
        except Exception as e:
            logger.error("Media DB %d unreachable or error: %s. Trying next.", idx, e)
            _full_dbs.add(idx)
            continue

        # Success
        _all_full_logged = False
        logger.info('%s saved to media DB %d', file_name, idx)
        try:
            bot_id = getattr(getattr(bot, 'me', None), 'id', None) or int(BOT_TOKEN.split(":")[0])
            if await get_status(bot_id):
                await send_msg(bot, file.file_name, file.caption)
        except Exception as exc:
            logger.error("Error triggering send_msg: %s", exc)
        return True, 1

    # All DBs full
    if not _all_full_logged:
        logger.error("ALL media databases are over quota — cannot save new files!")
        _all_full_logged = True
    return False, 2


async def get_search_results(chat_id, query, file_type=None, max_results=10, offset=0, filter=False):
    """For given query return (results, next_offset, total_results)"""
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
        filt = {'$or': [{'file_name': regex}, {'caption': regex}]}
    else:
        filt = {'file_name': regex}
    if file_type:
        filt['file_type'] = file_type

    # Count once per media DB (no async generator inside sum)
    counts = []
    for m in media_models:
        counts.append(await m.count_documents(filt))
    total_results = sum(counts)

    if max_results % 2 != 0:
        max_results += 1

    # Fetch from DBs in reverse order (newest DB first)
    files = []
    remaining = max_results
    global_skip = offset

    for model, count_in_db in reversed(list(zip(media_models, counts))):
        if remaining <= 0:
            break
        if global_skip >= count_in_db:
            global_skip -= count_in_db
            continue
        cursor = model.find(filt).sort('$natural', -1)
        cursor.skip(global_skip).limit(remaining)
        batch = await cursor.to_list(length=remaining)
        files.extend(batch)
        remaining -= len(batch)
        global_skip = 0

    next_offset = offset + len(files)
    if next_offset >= total_results:
        next_offset = ''
    return files, next_offset, total_results


async def get_bad_files(query, file_type=None, filter=False):
    """For given query return (results, total_results)"""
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
        return [], 0
    if USE_CAPTION_FILTER:
        filt = {'$or': [{'file_name': regex}, {'caption': regex}]}
    else:
        filt = {'file_name': regex}
    if file_type:
        filt['file_type'] = file_type

    files = []
    for model in reversed(media_models):
        cnt = await model.count_documents(filt)
        if not cnt:
            continue  # empty media DB: nothing to fetch
        cursor = model.find(filt).sort('$natural', -1)
        files.extend(await cursor.to_list(length=cnt))
    return files, len(files)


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
    filt = {'file_id': query}
    for model in media_models:
        cursor = model.find(filt)
        filedetails = await cursor.to_list(length=1)
        if filedetails:
            return filedetails
    return []


async def delete_media_file(file_id):
    """Delete a file by _id from whichever media DB holds it."""
    for model in media_models:
        result = await model.collection.delete_one({'_id': file_id})
        if result.deleted_count:
            return True
    return False


async def delete_media_files_many(filter_dict):
    """Delete matching files across all media DBs. Returns total deleted."""
    total = 0
    for model in media_models:
        result = await model.collection.delete_many(filter_dict)
        total += result.deleted_count
    return total


async def drop_all_media():
    """Drop the media collection in every media DB."""
    for model in media_models:
        await model.collection.drop()


async def count_all_media(filter_dict=None):
    if filter_dict is None:
        filter_dict = {}
    total = 0
    for m in media_models:
        total += await m.count_documents(filter_dict)
    return total


async def get_media_db_stats():
    """Per-DB stats for /stats command."""
    stats = []
    for i, db in enumerate(media_dbs):
        try:
            st = await db.command('dbStats')
            file_count = await media_models[i].count_documents()
            stats.append({
                'index': i,
                'files': file_count,
                'data_size': st.get('dataSize', 0),
                'index_size': st.get('indexSize', 0),
            })
        except Exception as e:
            logger.error("Media DB %d stats failed: %s", i, e)
            stats.append({
                'index': i,
                'files': 0,
                'data_size': 0,
                'index_size': 0,
            })
    return stats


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
