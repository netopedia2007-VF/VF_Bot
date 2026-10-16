"""Dry run of indexing with the user session: prints the message IDs that /index would process,
in order, without saving anything to MongoDB.

Run from the project root (needs SESSION, API_ID, API_HASH like the bot):
    .venv\\Scripts\\python.exe tests\\index_dry_run.py <chat_id> <skip> <last_message_id>
Example:
    .venv\\Scripts\\python.exe tests\\index_dry_run.py -1003996441761 78280 78291
"""
import asyncio
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

if len(sys.argv) != 4:
    sys.exit(__doc__)
chat = int(sys.argv[1]) if sys.argv[1].lstrip("-").isdigit() else sys.argv[1]
skip, last = int(sys.argv[2]), int(sys.argv[3])

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from LucyBot.Bot import User  # noqa: E402


async def main():
    ids = []
    async with User:
        async for message in User.iter_messages(chat, last, skip):
            ids.append(message.id)
            print(message.id, message.media.value if message.media else "no media")
    print(f"\n{len(ids)} messages, first {ids[:1]}, last {ids[-1:]}, ascending: {ids == sorted(ids)}")


loop.run_until_complete(main())
