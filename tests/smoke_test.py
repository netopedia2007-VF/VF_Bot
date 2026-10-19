"""Offline smoke test for the Kurigram 2.2.26 migration.

Run from the project root:  .venv\\Scripts\\python.exe tests\\smoke_test.py
No Telegram or MongoDB connection is made.
"""
import ast
import asyncio
import importlib
import importlib.metadata
import inspect
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

failures = []


def check(cond, label):
    print(("PASS  " if cond else "FAIL  ") + label)
    if not cond:
        failures.append(label)


import pyrogram  # noqa: E402

providers = importlib.metadata.packages_distributions().get("pyrogram")
check(providers == ["Kurigram"], f"only Kurigram provides `pyrogram` (found {providers})")
check(pyrogram.__version__ == "2.2.26", f"pyrogram.__version__ == 2.2.26 (found {pyrogram.__version__})")

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

# Same import order as bot.py: pyromod must patch Client before LucyBot.Bot builds the clients.
import pyromod.listen  # noqa: E402,F401
from pyrogram import Client, enums, types  # noqa: E402
from pyrogram.handlers import MessageHandler  # noqa: E402

check(hasattr(Client, "ask") and hasattr(Client, "listen"), "pyromod added Client.ask / Client.listen")
check(hasattr(MessageHandler, "resolve_listener"), "pyromod patched MessageHandler")

modules = ["info", "Script", "utils"]
for package in ("database", "LucyBot", "plugins"):
    for path in sorted((ROOT / package).rglob("*.py")):
        rel = path.relative_to(ROOT).with_suffix("")
        modules.append(".".join(p for p in rel.parts if p != "__init__"))
modules.append("bot")

for name in modules:
    try:
        importlib.import_module(name)
        check(True, f"import {name}")
    except Exception as e:  # noqa: BLE001
        check(False, f"import {name} -> {type(e).__name__}: {e}")

from LucyBot.Bot import Codeflix, User  # noqa: E402

check(Codeflix.loop is loop, "bot client uses the running event loop")
check(pyromod.listen.listen.loop is loop, "pyromod futures are created on the same event loop")
check(hasattr(Codeflix, "listening") and hasattr(User, "listening"), "clients were created after the pyromod patch")
check(Codeflix.storage.session_string is None and User.storage.in_memory, "bot uses a session file, user client uses session_string in memory")


def expected_handler_count():
    count = 0
    for path in (ROOT / "plugins").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in node.decorator_list:
                    f = d.func if isinstance(d, ast.Call) else d
                    if isinstance(f, ast.Attribute) and f.attr.startswith("on_") and \
                            isinstance(f.value, ast.Name) and f.value.id == "Client":
                        count += 1
    return count


async def load_plugins():
    Codeflix.load_plugins()
    await asyncio.sleep(0.1)
    return sum(len(h) for h in Codeflix.dispatcher.groups.values())


registered = loop.run_until_complete(load_plugins())
expected = expected_handler_count()
check(registered == expected, f"all plugin handlers registered ({registered}/{expected})")


def accepts(func, *names):
    params = inspect.signature(func).parameters
    return all(n in params for n in names)


check(accepts(types.Message.reply, "link_preview_options"), "Message.reply(link_preview_options=)")
check(accepts(types.Message.edit_text, "link_preview_options"), "Message.edit_text(link_preview_options=)")
check(accepts(Client.send_message, "message_thread_id", "link_preview_options"), "Client.send_message(message_thread_id=, link_preview_options=)")
check(accepts(Client.send_cached_media, "message_thread_id", "reply_to_message_id"), "Client.send_cached_media(message_thread_id=, reply_to_message_id=)")
check(accepts(Client.get_session, "dc_id", "is_media"), "Client.get_session(dc_id, is_media=) used by custom_dl.py")
check(isinstance(Codeflix.media_sessions, dict), "Client.media_sessions exists")
check(types.LinkPreviewOptions(is_disabled=True).is_disabled is True, "LinkPreviewOptions(is_disabled=True)")
check(hasattr(types.Message, "forward_from_chat") and hasattr(types.Message, "forward_from_message_id"),
      "Message.forward_from_chat / forward_from_message_id still exist (plugins/index.py)")


# Build every pyrogram.types object the project constructs, with the arguments as written.
# Keyboards and commands are also serialised to TL, because Kurigram reads some fields only
# in write() (e.g. a positional 2nd arg of InlineKeyboardButton is icon_custom_emoji_id and
# fails there with int('reqinfo')).
from pyrogram import raw  # noqa: E402

SERIALISED_TYPES = {"InlineKeyboardButton", "KeyboardButton", "InlineKeyboardMarkup", "ReplyKeyboardMarkup",
                    "ReplyKeyboardRemove", "ForceReply", "BotCommand"}
TYPE_NAMES = {n for n in dir(types) if inspect.isclass(getattr(types, n))}


class OfflineClient:
    """Codeflix without network: resolve_peer (used by user_id/login_url buttons) is stubbed."""

    def __getattr__(self, name):
        return getattr(Codeflix, name)

    async def resolve_peer(self, peer_id):
        return raw.types.InputUser(user_id=peer_id if isinstance(peer_id, int) else 1, access_hash=0)


def placeholder(param):
    name, annotation = param.name, str(param.annotation)
    if name == "inline_keyboard":
        return [[types.InlineKeyboardButton("x", callback_data="x")]]
    if name == "keyboard":
        return [["x"]]
    if name == "web_app":
        return types.WebAppInfo(url="https://t.me/x")
    if name == "reply_markup":
        return types.InlineKeyboardMarkup([[types.InlineKeyboardButton("x", callback_data="x")]])
    if "bool" in annotation:
        return True
    if "int" in annotation and "str" not in annotation:
        return 1
    if name == "url" or name.endswith("_url"):
        return "https://t.me/x"
    return "x"


def type_name(func):
    if isinstance(func, ast.Name) and func.id in TYPE_NAMES:
        return func.id
    if isinstance(func, ast.Attribute) and func.attr in TYPE_NAMES and ast.unparse(func.value) in ("types", "pyrogram.types"):
        return func.attr
    return None


def build(name, call):
    cls = getattr(types, name)
    if any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
        raise TypeError("*args/**kwargs cannot be checked statically")
    params = list(inspect.signature(cls).parameters.values())
    positional = [p for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    if len(call.args) > len(positional):
        raise TypeError(f"{len(call.args)} positional args, signature takes {len(positional)}")
    by_name = {p.name: p for p in params}

    def value(node, param):
        if param.name == "style" and isinstance(node, ast.Attribute):
            return getattr(enums.ButtonStyle, node.attr)
        try:
            return ast.literal_eval(node)
        except (ValueError, SyntaxError, TypeError):
            return placeholder(param)

    args = [value(node, positional[i]) for i, node in enumerate(call.args)]
    kwargs = {}
    for k in call.keywords:
        if k.arg not in by_name:
            raise TypeError(f"unexpected keyword argument {k.arg!r}")
        kwargs[k.arg] = value(k.value, by_name[k.arg])
    obj = cls(*args, **kwargs)
    result = None
    if name in SERIALISED_TYPES:
        write = obj.write
        result = write(OfflineClient()) if inspect.signature(write).parameters else write()
        if inspect.isawaitable(result):
            result = loop.run_until_complete(result)
        result.write()
    return obj, result


def build_source(name, source):
    return build(name, ast.parse(source, mode="eval").body)


try:
    build_source("InlineKeyboardButton", "InlineKeyboardButton('x', 'reqinfo')")
    check(False, "self-test: positional callback_data on InlineKeyboardButton is detected")
except ValueError:
    check(True, "self-test: positional callback_data on InlineKeyboardButton is detected")

sites, bad, wrong_colour, green = {}, [], [], 0
user_id_buttons = []
for path in sorted(ROOT.rglob("*.py")):
    if ".venv" in path.parts or "tests" in path.parts:
        continue
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and (name := type_name(node.func)):
            sites[name] = sites.get(name, 0) + 1
            where = f"{path.relative_to(ROOT)}:{node.lineno}"
            try:
                obj, result = build(name, node)
            except Exception as e:  # noqa: BLE001
                bad.append((name, where, f"{type(e).__name__}: {e}"))
                continue
            if name == "InlineKeyboardButton":
                if obj.user_id is not None:
                    user_id_buttons.append(where)
                # Colour scheme from bot.py: blue everywhere, green only for the 'reqinfo' button.
                if obj.callback_data == "reqinfo":
                    expected, flag = enums.ButtonStyle.SUCCESS, "bg_success"
                    green += 1
                else:
                    expected, flag = enums.ButtonStyle.PRIMARY, "bg_primary"
                if obj.style is not expected or not (result.style and getattr(result.style, flag)):
                    wrong_colour.append(f"{where}  style={obj.style}")

for name, count in sorted(sites.items()):
    errors = [b for b in bad if b[0] == name]
    action = "build and serialise" if name in SERIALISED_TYPES else "build"
    check(not errors, f"{name}: {count - len(errors)}/{count} call sites {action}")
    for _, where, err in errors:
        print(f"      {where}  {err}")

check(not user_id_buttons, f"no InlineKeyboardButton uses user_id= (needs resolve_peer on a user the bot may never have met): {user_id_buttons}")
check(not wrong_colour and green == 9,
      f"InlineKeyboardButton colours: {green} green 'reqinfo' (expected 9), the rest blue, {len(wrong_colour)} wrong")
for line in wrong_colour:
    print(f"      {line}")
check(build_source("InlineKeyboardButton", "InlineKeyboardButton('x', callback_data='x', style=enums.ButtonStyle.DEFAULT)")[0].style
      is enums.ButtonStyle.DEFAULT, "an explicit style= is not overridden by the blue default")
check(build_source("InlineKeyboardButton", "InlineKeyboardButton('x', None, enums.ButtonStyle.DANGER, callback_data='x')")[0].style
      is enums.ButtonStyle.DANGER, "a positional style is not overridden by the blue default")
try:
    build_source("InlineKeyboardButton", "InlineKeyboardButton('x', url='https://t.me/x', style=enums.ButtonStyle.LINK)")
    check(False, "ButtonStyle.LINK on an inline button is detected")
except ValueError:
    check(True, "ButtonStyle.LINK on an inline button is detected")


# Handler exceptions are only reported through the `pyrogram.dispatcher` logger.
import logging  # noqa: E402

disabled = sorted(n for n, lg in logging.root.manager.loggerDict.items() if isinstance(lg, logging.Logger) and lg.disabled)
check(not disabled, f"no logger is disabled by logging.config.fileConfig (disabled: {disabled[:5]})")


# User.iter_messages must walk oldest -> newest. The stub follows Kurigram's documented
# get_chat_history contract: min_id/max_id inclusive (0 = unbounded), reverse=True ascending.
from types import SimpleNamespace  # noqa: E402

existing = [i for i in range(1, 451) if not 100 <= i <= 109]
history_calls = []


async def fake_history(chat_id, limit=0, offset=0, offset_id=None, offset_date=None, min_id=0, max_id=0, reverse=False):
    history_calls.append(reverse)
    if len(history_calls) > 50:
        raise RuntimeError("iter_messages did not stop")
    selected = [i for i in existing if (not min_id or i >= min_id) and (not max_id or i <= max_id)
                and (reverse or not offset_id or i < offset_id)]
    for i in (selected if reverse else selected[::-1])[:limit or None]:
        yield SimpleNamespace(id=i)


async def fake_resolve(chat_id):
    return None


async def no_sleep(*_):
    return None


async def collect(limit, offset):
    return [m.id async for m in User.iter_messages(-100123, limit, offset)]


User.get_chat_history, User.force_resolve = fake_history, fake_resolve
real_sleep, asyncio.sleep = asyncio.sleep, no_sleep
try:
    for last, skip, expected in ((430, 7, [i for i in existing if 7 <= i <= 430]), (25, 0, list(range(1, 26)))):
        history_calls.clear()
        try:
            got = loop.run_until_complete(collect(last, skip))
        except RuntimeError as e:
            got = [str(e)]
        check(got == expected, f"User.iter_messages(last={last}, skip={skip}) yields ascending IDs {expected[0]}..{expected[-1]} "
                               f"(got {got[:3]} ... {got[-3:]})")
finally:
    asyncio.sleep = real_sleep
    del User.get_chat_history, User.force_resolve


# Kurigram treats numeric strings as phone numbers in resolve_peer, so ids parsed from text
# (deep links, callback_data, command arguments) must be converted with int() before use.
PEER_CALLS = {"get_users", "get_chat", "get_chat_member", "send_message", "send_cached_media", "send_photo",
              "send_document", "copy_message", "forward_messages", "get_messages", "resolve_peer", "leave_chat",
              "ban_chat_member", "unban_chat_member", "create_chat_invite_link", "check_token", "get_token"}


def is_int(value):
    return isinstance(value, ast.Call) and getattr(value.func, "id", "") == "int"


def parsed_from_text(value):
    if is_int(value):
        return False
    source = ast.unparse(value)
    return ".split(" in source or "message.command[" in source or ".group(" in source


string_ids = []
for path in sorted(ROOT.rglob("*.py")):
    if ".venv" in path.parts or "tests" in path.parts:
        continue
    for fn in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assigned = {}
        for node in ast.walk(fn):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    for name in ast.walk(target):
                        if isinstance(name, ast.Name):
                            assigned.setdefault(name.id, []).append((node.lineno, node.value))
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if called not in PEER_CALLS:
                continue
            arg = node.args[1] if called in ("check_token", "get_token") and len(node.args) > 1 else \
                node.args[0] if node.args else next((k.value for k in node.keywords if k.arg in ("chat_id", "user_ids")), None)
            if not isinstance(arg, ast.Name):
                continue
            earlier = [(line, v) for line, v in assigned.get(arg.id, []) if line < node.lineno]
            text_lines = [line for line, v in earlier if parsed_from_text(v)]
            if text_lines and not any(line > max(text_lines) and is_int(v) for line, v in earlier):
                string_ids.append(f"{path.relative_to(ROOT)}:{node.lineno} {called}({arg.id})")
check(not string_ids, f"ids parsed from text are converted with int() before peer calls: {string_ids}")


class KurigramLikeBot:
    async def get_users(self, user_ids):
        if isinstance(user_ids, str):
            raise KeyError(f"Phone number not found: {user_ids}")
        raise RuntimeError("unexpected int lookup in this test")


import utils as project_utils  # noqa: E402

try:
    result = loop.run_until_complete(project_utils.check_token(KurigramLikeBot(), "6093410646", "tok"))
    check(result == "error", f"check_token returns 'error' instead of raising when get_users fails (got {result!r})")
except Exception as e:  # noqa: BLE001
    check(False, f"check_token returns 'error' instead of raising when get_users fails ({type(e).__name__}: {e})")


unguarded_reactions = []
for path in sorted(ROOT.rglob("*.py")):
    if ".venv" in path.parts or "tests" in path.parts:
        continue
    tree = ast.parse(path.read_text(encoding="utf-8"))
    guarded = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any("ReactionInvalid" in ast.unparse(h.type) for h in node.handlers if h.type):
            guarded.update(id(n) for stmt in node.body for n in ast.walk(stmt))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("react", "send_reaction") \
                and id(node) not in guarded:
            unguarded_reactions.append(f"{path.relative_to(ROOT)}:{node.lineno}")
check(not unguarded_reactions, f"every reaction call handles ReactionInvalid: {unguarded_reactions}")

loop.close()
print(f"\n{len(failures)} failure(s)")
sys.exit(1 if failures else 0)
