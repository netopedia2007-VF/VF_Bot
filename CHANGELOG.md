# Changelog

## Migration: Pyrofork 2.3.45 to Kurigram 2.2.26

Baseline commit: `0493768 backup before kurigram migration`.

Kurigram and Pyrofork both install the `pyrogram` module, so only one of them may be installed.
Previously `pyromod` (unpinned) also pulled in the original `Pyrogram 2.0.106`, which overwrote
the same `pyrogram/` folder depending on install order.

### Dependencies

| File | Change | Why |
|---|---|---|
| `requirements.txt` | `pyrofork==2.3.45` replaced by `kurigram==2.2.26` | Target library, pinned exactly |
| `requirements.txt` | `pyromod` removed | Its metadata depends on `pyrogram`, which pulled in `Pyrogram 2.0.106` |
| `requirements.txt` | `PyLeaves==1.0.2`, `Telethroid==0.0.10` removed | Never imported. Telethroid cannot even be imported on Python 3.11 and pulled in the obsolete `asyncio 3.4.3` backport |
| `Dockerfile` | Adds `pip install --no-deps pyromod==1.5` after `requirements.txt`; VPS notes updated | Kurigram has no `ask()`/`listen()`; `--no-deps` stops pyromod from installing `pyrogram`. Heroku builds from this Dockerfile (`heroku.yml`) |
| `.gitignore` | Adds `.venv/` | Local virtualenv |

`tgcrypto` is kept (Kurigram's `fast` extra requires `tgcrypto>=1.2.2`).
Kurigram 2.2.26 declares `Requires-Python: >=3.10`, so Python 3.11.7 (Docker, `runtime.txt`) and 3.11.9 (local) are supported.

### Code

| File | Change | Why |
|---|---|---|
| `bot.py` | `import pyromod.listen` before any project import | Restores `client.ask()` (used by `/stream`). Must run before `LucyBot.Bot` creates the clients and before plugins register handlers |
| `bot.py` | Prints `Telegram library: <distribution> v<version> from <path>` at boot | Confirms which package provides `pyrogram` in every environment. If two packages provide it, both are listed |
| `LucyBot/util/custom_dl.py` | Hand-built media `Session`/`Auth` replaced by `await client.get_session(file_id.dc_id, is_media=True)` | Kurigram changed both constructors: `Auth(client, dc_id, server_address, port, test_mode)` and `Session(client, dc_id, server_address, port, auth_key, test_mode, is_media=False, is_cdn=False)`. `get_session` builds, caches (`client.media_sessions`) and authorizes the media session |
| `plugins/inline.py` | `emoji.FILE_FOLDER` / `emoji.CROSS_MARK` replaced by `"\U0001f4c1"` / `"\u274c"` | `pyrogram.emoji` does not exist in Kurigram. The characters are identical to Pyrofork's constants |
| 13 plugin/database files | `quote=True` removed from `Message.reply*()` calls (60 sites) | Kurigram's `Message.reply*()` has no `quote` and always replies (`ReplyParameters(message_id=self.id)`), which is what `quote=True` did |
| same files | `disable_web_page_preview=X` on `Message` methods replaced by `link_preview_options=LinkPreviewOptions(is_disabled=X)` (21 sites) | Removed from Kurigram's `Message.reply/reply_text/edit/edit_text` |
| `plugins/commands.py`, `plugins/pmfilter.py` | `reply_to_message_id=message.id` removed from `message.reply_text()` (5 sites) | Kurigram already replies to `message.id` |
| `plugins/pmfilter.py` | `message.reply_cached_media(..., reply_to_message_id=reply_id)` replaced by `client.send_cached_media(message.chat.id, ..., message_thread_id=message.message_thread_id, reply_to_message_id=reply_id)` (2 sites) | `reply_id` may be the replied-to message; mirrors Pyrofork 2.3.45's implementation exactly |
| `plugins/pmfilter.py` | `query.message.reply_text(..., quote=False)` replaced by `client.send_message(chat_id=query.message.chat.id, message_thread_id=..., ...)` | Keeps it a non-reply message |
| `plugins/pmfilter.py` | `quote=True` removed from two `query.message.edit_text()` calls | Bug fix: `edit_text` never accepted `quote` (in Pyrofork either), so these error paths raised `TypeError` |
| `plugins/pmfilter.py` | `InlineKeyboardButton("⇈ Sᴇʟᴇᴄᴛ Oᴘᴛɪᴏɴ Hᴇʀᴇ ⇈", 'reqinfo')` changed to `callback_data='reqinfo'` (9 sites) | Kurigram's signature is `InlineKeyboardButton(text, icon_custom_emoji_id=None, style=ButtonStyle.DEFAULT, url=None, callback_data=None, ...)`, so the positional `'reqinfo'` became `icon_custom_emoji_id` and `write()` raised `invalid literal for int() with base 10: 'reqinfo'` on every search result |
| `plugins/pmfilter.py` | `pm_text` error handler also logs `traceback.format_exc()` | Writes the full traceback to `TELEGRAM BOT.LOG` (root file handler, level ERROR); the existing `print` is unchanged |
| `bot.py` | Wraps `InlineKeyboardButton.__init__` so buttons without a style (no 3rd positional, no `style=`) get `enums.ButtonStyle.PRIMARY` | Requested colour scheme: all inline buttons blue. Kurigram documents `PRIMARY` as "dark blue" and `SUCCESS` as "green" (`enums/button_style.py`). Explicit styles are kept; buttons Kurigram parses from incoming messages pass `style=` and are unaffected. `ButtonStyle.LINK` is never used: `InlineKeyboardButton.write()` raises for it |
| `plugins/pmfilter.py` | The 9 `reqinfo` buttons also pass `style=enums.ButtonStyle.SUCCESS` | Requested exception: green |
| `LucyBot/Bot/__init__.py` | Comment no longer mentions pyrofork | Remove pyrofork references |
| `tests/smoke_test.py` | New offline smoke test | Verifies library identity, all imports, pyromod patching, event loop, 99/99 handlers, and the Kurigram signatures relied on. Also builds every `pyrogram.types` object the project constructs (arguments as written, placeholders for non-literals) and serialises every keyboard/`BotCommand` to TL |

Calls on the client (`client.send_message(..., disable_web_page_preview=..., reply_to_message_id=...)`)
are unchanged: Kurigram still accepts those arguments. Some log a deprecation warning, which
`bot.py` hides by setting the `pyrogram` logger to ERROR.

`plugins/index.py` is unchanged: Kurigram keeps `Message.forward_from_chat` and
`Message.forward_from_message_id` as deprecated properties returning `forward_origin.chat` and
`forward_origin.message_id`, which equal Pyrofork 2.3.45's values for channel forwards.

### Breaking changes handled

- `client.ask()` missing in Kurigram: provided by `pyromod 1.5` (installed with `--no-deps`).
- `Auth` / `Session` constructor changes: `custom_dl.py` uses `Client.get_session`.
- `pyrogram.emoji` removed: literal characters.
- `Message.reply*()` / `edit*()` lost `quote`, `reply_to_message_id`, `disable_web_page_preview`: all 83 call sites migrated (the per-class re-check finds none left).
- `__fork_name__` does not exist in Kurigram: the startup check uses `importlib.metadata.packages_distributions()`.
- `InlineKeyboardButton` gained `icon_custom_emoji_id` and `style` as 2nd/3rd parameters: the 9 positional `'reqinfo'` buttons use `callback_data=`.
  An AST audit of all 1350 positional calls to `pyrogram.types` constructors and Client/Message/CallbackQuery/Chat/User methods
  (Pyrofork 2.3.45 vs Kurigram 2.2.26 parameter mapping) finds no other changed mapping in the types, and one in methods: `plugins/commands.py:190`.
- `message.reply_text(user_id, f"You have been successfully invited by ...!")` at `plugins/commands.py:190`: the 2nd positional was
  `quote` in Pyrofork (the f-string was never sent, it only made `quote` truthy) and is `parse_mode` in Kurigram, which raised
  `ValueError: Invalid parse mode` and skipped the rest of the 100-point referral reward. Changed to `message.reply_text(user_id)`,
  which sends exactly what Pyrofork sent (the referrer's ID as a reply; both libraries `str()` the text).

### Accepted behaviour change

- In private chats, `message.reply*()` now sends as a reply. Pyrofork 2.3.45 only did that
  outside private chats (`quote = self.chat.type != enums.ChatType.PRIVATE`). Approved as cosmetic.

### Verification

- Clean `.venv` (Python 3.11.9): `pip install -r requirements.txt` then `pip install --no-deps pyromod==1.5` succeeded.
  Only `Kurigram` provides `pyrogram`; `pip check` reports only the expected `pyromod 1.5 requires pyrogram`.
- `python -m compileall` passes.
- `tests/smoke_test.py`: 0 failures, all modules import, 99/99 plugin handlers registered, and all
  583 `InlineKeyboardButton`, 175 `InlineKeyboardMarkup`, 2 `ReplyKeyboardMarkup`, 1 `BotCommand` calls build and serialise.
  Run against the pre-fix `pmfilter.py`, it fails at all 9 `'reqinfo'` lines with the production error.
  It also checks button colours (9 green `reqinfo`, 574 blue, set both on the object and in the serialised TL), that explicit
  styles are not overridden, and that `ButtonStyle.LINK` is rejected. Without the `bot.py` default it reports 574 wrong colours.
- pyflakes: 862 warnings already existed at the baseline commit. The migration adds only the intentional
  `pyromod.listen` side-effect import.
- The current local `VeloraFilms.session` (schema version 8, Kurigram layout) opens with Kurigram 2.2.26,
  and its storage methods work on a copy.

### Needs manual testing (requires a live Telegram connection)

- `/stream` (`client.ask()` via pyromod) and file streaming/download links (`custom_dl.py`, especially files on another DC).
- Inline search, filters, and global filters (reply and link-preview behaviour).
- Group and PM search results (the `⇈ Sᴇʟᴇᴄᴛ Oᴘᴛɪᴏɴ Hᴇʀᴇ ⇈` / `reqinfo` button) and the referral flow up to 100 points (`plugins/commands.py:190`).
- Indexing order: run `tests/index_dry_run.py <chat_id> <skip> <last_id>` on a small range (e.g. skip 78280, last 78291),
  then `/setskip 78280` and index the same link; afterwards set `/setskip` back before a full index (`temp.CURRENT` is kept).
- `/start` in private chat arrives as a normal (non-reply) message.
- About button: restart the bot, click About, and read `TELEGRAM BOT.LOG` (suspected `PeerIdInvalid` from the
  `user_id=6497757690` Developer button; not confirmed offline).
- Button colours: inline buttons blue, `⇈ Sᴇʟᴇᴄᴛ Oᴘᴛɪᴏɴ Hᴇʀᴇ ⇈` green. The colour is drawn by the Telegram app; check on an
  up-to-date app and an older one (older apps are expected to show plain buttons, but this cannot be verified offline).
- User client login with `SESSION` and channel indexing.
- Kurigram defaults `fetch_replies`, `fetch_topics`, `fetch_stories`, `fetch_stickers` to True. Watch for extra FloodWaits.
- Docker build (`docker build .`, then check `pip list` shows `Kurigram` and no `pyrofork`/`Pyrogram`), and the boot line on Heroku.
- Buildpack deploys (Procfile + `runtime.txt` without Docker) do not run the pyromod step and will fail at boot with `ImportError`.
- A session file written by Pyrofork 2.3.45 (schema version 4) fails Kurigram's upgrade. If one exists on a server, delete it; the bot logs in again with its token.

## Bug fixes (not caused by the migration)

| File | Change | Why |
|---|---|---|
| `LucyBot/Bot/__init__.py` | `UserScraperBot.iter_messages` uses `get_chat_history(chat_id, limit=200, min_id=next_id, max_id=limit, reverse=True)` and pages with `next_id = batch[-1].id + 1` | Indexing with the user session went newest to oldest (`get_chat_history` is reverse chronological by default). Kurigram 2.2.26: `min_id`/`max_id` are inclusive and `reverse=True` returns oldest to newest. Skip number, counters, cancel and FloodWait/CHANNEL_PRIVATE handling are unchanged |
| `plugins/commands.py` | `/start` welcome text, sticker and start photo use `message.answer` / `answer_sticker` / `answer_photo` instead of `reply_*` (6 calls, both start branches) | `/start` is sent as a normal message. `answer_*` are Kurigram's non-reply versions (`reply_parameters=None`); text, photo, caption, buttons and parse mode are unchanged |
| `bot.py`, `LucyBot/Bot/__init__.py` | `logging.config.fileConfig('logging.conf', disable_existing_loggers=False)` | The default disabled every logger created before the call, including `pyrogram.dispatcher`, so exceptions raised inside handlers (e.g. the About button) were never logged. Also re-enables `utils`, `database.ia_filterdb`, aiohttp, pymongo, etc. at the levels already configured |
| `tests/smoke_test.py` | Checks no logger is disabled, and that `User.iter_messages` yields ascending IDs from the skip number (stubbed `get_chat_history`) | Both checks fail on the previous code |
| `tests/index_dry_run.py` | New: prints the message IDs indexing would process, without touching MongoDB | Safe check on a small range before a real index |

### Rollback

1. `git checkout 0493768 -- .` (or `git stash`) to restore code, `requirements.txt`, and `Dockerfile`.
2. Recreate the environment so only Pyrofork provides `pyrogram`: delete `.venv`, create a new one, and run `pip install -r requirements.txt`.
3. Delete `VeloraFilms.session*`. Pyrofork 2.3.45 cannot use the Kurigram layout (its `peers` table expects a `username` column); the bot logs in again with `BOT_TOKEN`. The `SESSION` string works with both libraries.
