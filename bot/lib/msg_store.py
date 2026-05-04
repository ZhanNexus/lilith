import asyncio
import json
import threading
import os
from dataclasses import dataclass, field
from datetime import datetime as dt
from typing import List, Dict, Optional, Any
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import bot.config as config
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    LargeBinary,
    DateTime,
    Boolean,
    Index,
    or_,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql import func

# =========================
# SQLAlchemy Setup
# =========================

Base = declarative_base()


class MessageModel(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(String, nullable=False, index=True)
    message_id = Column(String, nullable=False, unique=True, index=True)
    sender_id = Column(String, nullable=False, index=True)
    sender_id_alt = Column(String, index=True)
    content = Column(String)
    message_type = Column(String, index=True)
    timestamp = Column(DateTime, default=func.now(), index=True)
    is_group = Column(Boolean, default=False, index=True)
    quoted_message = Column(String)
    mentioned_jids = Column(String)
    raw_data = Column(LargeBinary)
    album_id = Column(String, index=True)

    __table_args__ = (
        Index("idx_chat_timestamp", "chat_id", "timestamp"),
        Index("idx_album_id", "album_id"),
        Index("idx_sender_timestamp", "sender_id", "timestamp"),
    )


def load_proto(data: bytes):
    if not data:
        return None
    try:
        from neonize.proto.Neonize_pb2 import Message as BaseMessage

        msg = BaseMessage()
        msg.ParseFromString(data)
        return msg
    except Exception:
        return None


# =========================
# Data Model
# =========================


@dataclass
class StoredMessage:
    chat_id: str
    message_id: str
    sender_id: str
    sender_id_alt: str
    content: str
    message_type: str
    timestamp: int
    is_group: bool = False
    quoted_message: Optional[Dict] = None
    mentioned_jids: List[str] = field(default_factory=list)
    raw_data: bytes = b""
    album_id: Optional[str] = None
    proto: Any = None

    def to_model(self) -> MessageModel:
        safe_timestamp = max(0, min(self.timestamp, 253402300799))
        return MessageModel(
            chat_id=self.chat_id,
            message_id=self.message_id,
            sender_id=self.sender_id,
            sender_id_alt=self.sender_id_alt,
            content=self.content,
            message_type=self.message_type,
            timestamp=dt.fromtimestamp(safe_timestamp),
            is_group=self.is_group,
            quoted_message=json.dumps(self.quoted_message)
            if self.quoted_message
            else None,
            mentioned_jids=json.dumps(self.mentioned_jids)
            if self.mentioned_jids
            else None,
            raw_data=self.raw_data,
            album_id=self.album_id,
        )

    @classmethod
    def from_model(cls, model: MessageModel) -> "StoredMessage":
        msg = cls(
            chat_id=model.chat_id,
            message_id=model.message_id,
            sender_id=model.sender_id,
            sender_id_alt=model.sender_id_alt,
            content=model.content,
            message_type=model.message_type,
            timestamp=int(model.timestamp.timestamp()),
            is_group=bool(model.is_group),
            quoted_message=json.loads(model.quoted_message)
            if model.quoted_message
            else None,
            mentioned_jids=json.loads(model.mentioned_jids)
            if model.mentioned_jids
            else [],
            raw_data=model.raw_data,
            album_id=model.album_id,
        )
        msg.proto = load_proto(msg.raw_data)
        return msg


# =========================
# In-Memory Store
# =========================


class InMemoryStore:
    def __init__(self, max_limit=2000):
        self._messages: Dict[str, "StoredMessage"] = {}
        self._messages_list = deque(maxlen=max_limit)
        self._lock = threading.Lock()

    def add_message(self, stored_msg: "StoredMessage"):
        with self._lock:
            if stored_msg.message_id in self._messages:
                return
            if len(self._messages_list) == self._messages_list.maxlen:
                oldest_msg = self._messages_list[0]
                self._messages.pop(oldest_msg.message_id, None)

            self._messages[stored_msg.message_id] = stored_msg
            self._messages_list.append(stored_msg)

    def get_message(self, message_id: str) -> Optional["StoredMessage"]:
        return self._messages.get(message_id)

    # Memakai gaya List Comprehension yang jauh lebih cepat dari loop biasa
    def get_messages_by_chat_id(
        self, chat_id: str, limit: int = 100
    ) -> List["StoredMessage"]:
        return [msg for msg in reversed(self._messages_list) if msg.chat_id == chat_id][
            :limit
        ]

    def get_messages_by_album_id(
        self, chat_id: str, album_id: str, limit: int = 100
    ) -> List["StoredMessage"]:
        return [
            msg
            for msg in reversed(self._messages_list)
            if msg.chat_id == chat_id and msg.album_id == album_id
        ][:limit]

    def get_all_messages(self) -> List["StoredMessage"]:
        return list(self._messages_list)

    def clear(self):
        with self._lock:
            self._messages.clear()
            self._messages_list.clear()


# =========================
# Database Manager
# =========================


class DatabaseManager:
    def __init__(self, db_path: str = "./bot/database/msg_db.sqlite3"):
        self.db_path = db_path

        # Support Postgres & SQLite
        if db_path.startswith("postgresql"):
            self.engine = create_engine(
                db_path, pool_size=5, max_overflow=10, echo=False
            )
        else:
            db_dir = os.path.dirname(os.path.abspath(db_path))
            if not os.path.exists(db_dir):
                os.makedirs(db_dir, exist_ok=True)
            self.engine = create_engine(
                f"sqlite+pysqlite:///{db_path}",
                echo=False,
                connect_args={"check_same_thread": False},
            )

        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )

    def save_message(self, stored_msg: StoredMessage):
        with self.SessionLocal() as db:
            try:
                db.merge(stored_msg.to_model())  # Sihir Upsert
                db.commit()
            except Exception as e:
                db.rollback()
                raise e

    def save_messages_batch(self, stored_messages: List[StoredMessage]):
        with self.SessionLocal() as db:
            try:
                for msg in stored_messages:
                    db.merge(msg.to_model())
                db.commit()
            except Exception as e:
                db.rollback()
                raise e

    def get_message_by_id(self, message_id: str) -> Optional[StoredMessage]:
        with self.SessionLocal() as db:
            model = (
                db.query(MessageModel)
                .filter(MessageModel.message_id == message_id)
                .first()
            )
            return StoredMessage.from_model(model) if model else None

    def get_messages_by_user(
        self, chat_id: str, user_id: str, limit: int = 10
    ) -> List[StoredMessage]:
        with self.SessionLocal() as db:
            models = (
                db.query(MessageModel)
                .filter(
                    MessageModel.chat_id == chat_id,
                    or_(
                        MessageModel.sender_id == user_id,
                        MessageModel.sender_id_alt == user_id,
                    ),
                )
                .order_by(MessageModel.timestamp.desc())
                .limit(limit)
                .all()
            )
            return [StoredMessage.from_model(m) for m in models]

    def get_messages_by_chat_id(
        self, chat_id: str, limit: int = 100
    ) -> List[StoredMessage]:
        with self.SessionLocal() as db:
            models = (
                db.query(MessageModel)
                .filter(MessageModel.chat_id == chat_id)
                .order_by(MessageModel.timestamp.desc())
                .limit(limit)
                .all()
            )
            return [StoredMessage.from_model(model) for model in models]

    def get_messages_by_album_id(
        self, chat_id: str, album_id: str, limit: int = 100
    ) -> List[StoredMessage]:
        with self.SessionLocal() as db:
            models = (
                db.query(MessageModel)
                .filter(
                    MessageModel.chat_id == chat_id, MessageModel.album_id == album_id
                )
                .order_by(MessageModel.timestamp.desc())
                .limit(limit)
                .all()
            )
            return [StoredMessage.from_model(model) for model in models]

    def get_messages_by_ids(self, message_ids: List[str]) -> List[StoredMessage]:
        """Fungsi baru: Ambil banyak data sekaligus pakai metode 'IN'"""
        with self.SessionLocal() as db:
            models = (
                db.query(MessageModel)
                .filter(MessageModel.message_id.in_(message_ids))
                .all()
            )
            return [StoredMessage.from_model(model) for model in models]


# =========================
# Message Store Manager
# =========================


class MessageStore:
    def __init__(self, db_path: str = "./bot/database/msg_db.sqlite3"):
        self.in_memory_store = InMemoryStore()
        self.db_manager = DatabaseManager(db_path)
        self.save_lock = threading.Lock()

        # SIHIR BARU: Bikin Executor (Jalur Khusus) untuk Database
        # Biar nggak tabrakan sama proses client.get_me() atau neonize
        self.executor = ThreadPoolExecutor(max_workers=5)

    # --- ASYNC METHODS (Untuk load banyak ke DB) ---

    async def save_message(self, stored_msg: StoredMessage):
        self.in_memory_store.add_message(stored_msg)
        loop = asyncio.get_running_loop()
        # Pakai self.executor bukannya None
        await loop.run_in_executor(self.executor, self._save_to_db, stored_msg)

    async def save_messages_batch(self, stored_messages: List[StoredMessage]):
        for msg in stored_messages:
            self.in_memory_store.add_message(msg)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            self.executor, self.db_manager.save_messages_batch, stored_messages
        )

    async def get_messages_by_chat_id(
        self, chat_id: str, limit: int = 100
    ) -> List[StoredMessage]:
        mem_messages = self.in_memory_store.get_messages_by_chat_id(chat_id, limit)
        if len(mem_messages) >= limit:
            return mem_messages[:limit]

        needed = limit - len(mem_messages)
        loop = asyncio.get_running_loop()
        db_messages = await loop.run_in_executor(
            self.executor, self.db_manager.get_messages_by_chat_id, chat_id, needed
        )
        return mem_messages + db_messages

    async def get_messages_by_user(
        self, chat_id: str, user_id: str, limit: int = 10
    ) -> List[StoredMessage]:
        mem_messages = [
            msg
            for msg in self.in_memory_store.get_messages_by_chat_id(chat_id, 100)
            if msg.sender_id == user_id or msg.sender_id_alt == user_id
        ]
        if len(mem_messages) >= limit:
            return mem_messages[:limit]

        needed = limit - len(mem_messages)
        loop = asyncio.get_running_loop()
        db_messages = await loop.run_in_executor(
            self.executor,
            self.db_manager.get_messages_by_user,
            chat_id,
            user_id,
            needed,
        )
        return mem_messages + db_messages

    async def get_messages_by_album_id(
        self, chat_id: str, album_id: str, limit: int = 100
    ) -> List[StoredMessage]:
        mem_messages = self.in_memory_store.get_messages_by_album_id(
            chat_id, album_id, limit
        )
        if len(mem_messages) >= limit:
            return mem_messages[:limit]

        needed = limit - len(mem_messages)
        loop = asyncio.get_running_loop()
        db_messages = await loop.run_in_executor(
            self.executor,
            self.db_manager.get_messages_by_album_id,
            chat_id,
            album_id,
            needed,
        )
        return mem_messages + db_messages

    async def save_store_to_file(self):
        all_messages = self.in_memory_store.get_all_messages()
        if not all_messages:
            return
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            self.executor, self.db_manager.save_messages_batch, all_messages
        )

    # --- SYNC METHODS (Untuk akses ringan / tunggal) ---

    def get_message(self, message_id: str) -> Optional[StoredMessage]:
        msg = self.in_memory_store.get_message(message_id)
        if msg:
            return msg
        return self.db_manager.get_message_by_id(message_id)

    def get_messages(self, msg_ids: List[str]) -> List[StoredMessage]:
        found_msgs = []
        missing_ids = []

        for mid in msg_ids:
            msg = self.in_memory_store.get_message(mid)
            if msg:
                found_msgs.append(msg)
            else:
                missing_ids.append(mid)

        if missing_ids:
            db_msgs = self.db_manager.get_messages_by_ids(missing_ids)
            found_msgs.extend(db_msgs)

        return found_msgs

    def _save_to_db(self, stored_msg: StoredMessage):
        with self.save_lock:
            self.db_manager.save_message(stored_msg)


# =========================
# GLOBAL INSTANCE & EVENT HELPER
# =========================

store = MessageStore(config.namedb)


async def save_message_to_store(client, message_ev):
    """
    Simpan message event ke store (memory + database)
    """
    try:
        from .serialize import Mess
        from neonize.utils import get_message_type

        m = Mess(client, message_ev)

        try:
            raw_type = get_message_type(message_ev.Message)
            message_type = str(
                raw_type.__name__
                if hasattr(raw_type, "__name__")
                else type(raw_type).__name__
            )
        except Exception:
            message_type = "unknown"

        album_id = None
        if hasattr(message_ev, "Message"):
            proto_msg = message_ev.Message
            if proto_msg.ListFields():
                for _, field_val in proto_msg.ListFields():
                    if hasattr(field_val, "messageAssociation"):
                        assoc = field_val.messageAssociation
                        if assoc and assoc.associationType == 1:
                            album_id = assoc.parentMessageKey.ID

        raw_bytes = message_ev.SerializeToString()
        timestamp = message_ev.Info.Timestamp
        if timestamp > 2147483647:
            timestamp = timestamp // 1000

        stored_msg = StoredMessage(
            chat_id=message_ev.Info.MessageSource.Chat.User,
            message_id=message_ev.Info.ID,
            sender_id=m.sender.User,
            sender_id_alt=m.sender_alt.User if m.sender_alt else "",
            content=m.text or "",
            message_type=message_type,
            timestamp=int(timestamp),
            is_group=message_ev.Info.MessageSource.IsGroup,
            raw_data=raw_bytes,
            album_id=album_id,
            proto=message_ev,
        )

        await store.save_message(stored_msg)

    except Exception as e:
        # NOTE: Pertimbangkan untuk pakai modul `logging` seperti yang kita bahas sebelumnya ya!
        print(f"[msg_store] save_message_to_store error: {e}")
