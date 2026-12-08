from uuid import UUID

from sqlalchemy import ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .records import Record


class Conversation(Record, Base):
    __tablename__ = "conversations"
    title: Mapped[str] = mapped_column(String(100), default="New conversation")


class Message(Record, Base):
    __tablename__ = "chat_messages"
    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
