"""
Warmup module — anti-detection system.

Sends empty reactions to incoming messages so the account appears "active"
(similar to sora-on-rust warmup feature).

Modes:
  - "off":    disabled
  - "normal": react once when a non-command message arrives
  - "high":   react on arrival + periodically re-react to last messages
"""

import asyncio
import logging
from dataclasses import dataclass

from neonize.aioze.client import NewAClient
from neonize.proto.Neonize_pb2 import JID

from bot import config

logger = logging.getLogger(__name__)


@dataclass
class LastMessage:
    """Stores the last message info per chat for periodic re-warmup."""
    chat_jid: JID
    sender_jid: JID
    msg_id: str


class WarmupManager:
    """Manages warmup reactions across chats."""

    def __init__(self):
        # chat_user -> LastMessage  (keyed by chat User string for dedup)
        self._last_messages: dict[str, LastMessage] = {}
        self._running = False

    # ---- Public API ----

    async def send_warmup(
        self,
        client: NewAClient,
        chat_jid: JID,
        sender_jid: JID,
        msg_id: str,
    ) -> bool:
        """Send an empty reaction as warmup for a single message."""
        if config.warmup_mode == "off":
            return False

        try:
            reaction_msg = await client.build_reaction(
                chat_jid,
                sender_jid,
                msg_id,
                "",  # empty reaction = invisible warmup
            )
            await client.send_message(chat_jid, reaction_msg)
            logger.debug(f"[Warmup] Reacted to {msg_id} in {chat_jid.User}")
            return True
        except Exception as e:
            logger.warning(f"[Warmup] Failed to react: {e}")
            return False

    def track_message(
        self,
        chat_jid: JID,
        sender_jid: JID,
        msg_id: str,
    ):
        """Store message info for periodic high-mode re-warmup."""
        if config.warmup_mode != "high":
            return

        self._last_messages[chat_jid.User] = LastMessage(
            chat_jid=chat_jid,
            sender_jid=sender_jid,
            msg_id=msg_id,
        )

    async def run_periodic_warmup(self, client: NewAClient):
        """
        Background loop for 'high' mode: periodically re-react
        to all tracked last messages.
        """
        if config.warmup_mode != "high":
            return

        self._running = True
        interval = max(config.warmup_interval, 10)  # minimum 10s

        logger.info(
            f"[Warmup] High mode started — periodic warmup every {interval}s"
        )

        while self._running:
            try:
                await asyncio.sleep(interval)

                if not self._last_messages:
                    continue

                count = len(self._last_messages)
                logger.debug(f"[Warmup] Running periodic warmup for {count} chats...")

                tasks = []
                for lm in self._last_messages.values():
                    tasks.append(
                        self.send_warmup(
                            client,
                            lm.chat_jid,
                            lm.sender_jid,
                            lm.msg_id,
                        )
                    )

                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[Warmup] Error in periodic warmup: {e}")
                await asyncio.sleep(5)

        logger.info("[Warmup] Periodic warmup stopped.")

    def stop(self):
        """Stop the periodic warmup loop."""
        self._running = False

    @property
    def tracked_count(self) -> int:
        return len(self._last_messages)


# Singleton
warmup_manager = WarmupManager()
