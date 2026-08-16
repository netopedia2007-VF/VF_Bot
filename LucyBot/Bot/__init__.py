import logging
import logging.config
import asyncio
logging.config.fileConfig('logging.conf')
logging.getLogger().setLevel(logging.INFO)
logging.getLogger("pyrogram").setLevel(logging.ERROR)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logging.getLogger("aiohttp").setLevel(logging.ERROR)
logging.getLogger("aiohttp.web").setLevel(logging.ERROR)

from pyrogram import Client
from pyrogram.errors import FloodWait, ChannelPrivate, PeerIdInvalid
from database.ia_filterdb import Media
from info import *
from utils import temp
from typing import Union, Optional, AsyncGenerator
from pyrogram import types
from aiohttp import web

from pyrogram import Client
from info import *


class CodeflixBot(Client):

    def __init__(self):
        super().__init__(
            name=SESSION_NAME,
            api_id=API_ID,
            api_hash=API_HASH,
            bot_token=BOT_TOKEN,
            workers=150,
            plugins={"root": "plugins"},
            sleep_threshold=5,
        )
    async def iter_messages(
        self,
        chat_id: Union[int, str],
        limit: int,
        offset: int = 0,
    ) -> Optional[AsyncGenerator["types.Message", None]]:
        """Iterate through a chat sequentially.
        This convenience method does the same as repeatedly calling :meth:`~pyrogram.Client.get_messages` in a loop, thus saving
        you from the hassle of setting up boilerplate code. It is useful for getting the whole chat messages with a
        single call.
        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the target chat.
                For your personal cloud (Saved Messages) you can simply use "me" or "self".
                For a contact that exists in your Telegram address book you can use his phone number (str).
                
            limit (``int``):
                Identifier of the last message to be returned.
                
            offset (``int``, *optional*):
                Identifier of the first message to be returned.
                Defaults to 0.
        Returns:
            ``Generator``: A generator yielding :obj:`~pyrogram.types.Message` objects.
        Example:
            .. code-block:: python
                for message in app.iter_messages("pyrogram", 1, 15000):
                    print(message.text)
        """
        current = offset
        while True:
            batch_size = min(200, limit - current + 1)
            if batch_size <= 0:
                return
            while True:
                try:
                    messages = await self.get_messages(chat_id, list(range(current, current + batch_size)))
                    break
                except FloodWait as e:
                    wait_time = getattr(e, "value", getattr(e, "x", 0)) + 1
                    logging.warning("FloodWait while fetching messages. Sleeping for %s seconds.", wait_time)
                    await asyncio.sleep(wait_time)
            for message in messages:
                yield message
                current += 1
      
Codeflix = CodeflixBot()

class UserScraperBot(Client):
    def __init__(self):
        super().__init__(
            name="UserScraper",
            session_string=SESSION,
            api_id=API_ID,
            api_hash=API_HASH,
            plugins=None,
            no_updates=True,
        )
        
    async def force_resolve(self, chat_id: Union[int, str]):
        """Force Pyrogram to load the channel's access_hash into its peer cache."""
        try:
            peer = await self.resolve_peer(chat_id)
            if getattr(peer, "access_hash", 0) != 0:
                return peer
        except PeerIdInvalid:
            pass
        # access_hash missing — force a full channel fetch which populates the cache
        logging.info("Peer cache miss or zero access_hash. Fetching channel directly...")
        try:
            await self.get_chat(chat_id)
        except Exception as e:
            logging.error(f"get_chat failed: {e}. Falling back to get_dialogs scan...")
            async for _ in self.get_dialogs():
                pass
        return await self.resolve_peer(chat_id)

    async def iter_messages(
        self,
        chat_id: Union[int, str],
        limit: int,
        offset: int = 0,
    ) -> Optional[AsyncGenerator["types.Message", None]]:
        
        logging.info("Forcing peer resolution before iteration...")
        peer = await self.force_resolve(chat_id)
        logging.info(f"Peer resolved: {peer}")

        # Walk history forward using offset_id pagination (works on pyrofork 2.3.45)
        # get_chat_history returns messages newest→oldest, so we walk backward from
        # a high offset_id and stop when message.id < offset.
        # To index forward from `offset`, we start at offset_id=0 (end of history)
        # and collect everything, OR we walk from limit downward if offset > 1.
        #
        # Simplest correct approach: use get_chat_history from limit downward.
        # offset_id = limit+1 means "give me msgs before ID limit+1" = up to `limit`.
        # We stop when we reach a message with id < offset.

        consecutive_private = 0
        offset_id = limit + 1  # fetch messages with id <= limit

        while True:
            try:
                batch = []
                async for msg in self.get_chat_history(chat_id, limit=200, offset_id=offset_id):
                    batch.append(msg)
                    if msg.id <= offset:
                        break

                if not batch:
                    return

                consecutive_private = 0

                for message in batch:
                    if message.id < offset:
                        return  # gone past our start, done
                    yield message
                
                # Next page: start before the oldest message we just got
                offset_id = batch[-1].id
                if offset_id <= offset:
                    return  # fully iterated

                # Pace ourselves: 3-4s between batches as recommended by Mira AI
                await asyncio.sleep(3.0)

            except FloodWait as e:
                # Honor Telegram's exact wait time
                wait_time = getattr(e, "value", getattr(e, "x", 0)) + 5
                logging.warning("FloodWait: sleeping for %s seconds as instructed by Telegram.", wait_time)
                await asyncio.sleep(wait_time)

            except ChannelPrivate:
                consecutive_private += 1
                if consecutive_private >= 3:
                    logging.warning(
                        "Hit CHANNEL_PRIVATE %d times in a row. Hard throttle detected! "
                        "Backing off for 60 seconds and re-resolving peer...", consecutive_private
                    )
                    await asyncio.sleep(60)
                    peer = await self.force_resolve(chat_id)
                    logging.info(f"Re-resolved peer after hard backoff: {peer}")
                    consecutive_private = 0
                else:
                    logging.warning(
                        "Hit CHANNEL_PRIVATE (%d/3). Soft-flood. Backing off 15s...", consecutive_private
                    )
                    await asyncio.sleep(15)

            except Exception as e:
                logging.error(f"Unexpected error in User Client iter_messages: {e}")
                raise

User = UserScraperBot()

multi_clients = {}
work_loads = {}
