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
        try:
            return await self.resolve_peer(chat_id)
        except PeerIdInvalid:
            pass
        logging.info("Channel not in dialogs. Fetching dialogs...")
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
        await self.force_resolve(chat_id)
        
        current = offset
        while True:
            batch_size = min(100, limit - current + 1)
            if batch_size <= 0:
                return
            
            while True:
                try:
                    messages = await self.get_messages(chat_id, list(range(current, current + batch_size)))
                    break
                except FloodWait as e:
                    wait_time = getattr(e, "value", getattr(e, "x", 0)) + 2
                    logging.warning("User FloodWait while fetching messages. Sleeping for %s seconds.", wait_time)
                    await asyncio.sleep(wait_time)
                except ChannelPrivate:
                    logging.warning("Hit ChannelPrivate. Likely soft-flood limit. Backing off for 10 seconds...")
                    await self.force_resolve(chat_id)
                    await asyncio.sleep(10)
                except Exception as e:
                    logging.error(f"Error fetching messages in User Client: {e}")
                    raise
                    
            for message in messages:
                yield message
                current += 1
                
            # MANDATORY SLEEP BETWEEN CHUNKS TO AVOID SOFT-FLOOD (CHANNEL_PRIVATE)
            await asyncio.sleep(2.0)

User = UserScraperBot()

multi_clients = {}
work_loads = {}
