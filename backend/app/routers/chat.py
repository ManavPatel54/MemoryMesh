from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlalchemy import delete, select

from .api import Database
from ..models.chat import Conversation, Message
from ..schemas.records import Input
from ..services.chat import SECRET, reply

router=APIRouter(prefix="/api")


class ChatRequest(Input):
    conversation_id: UUID | None=None
    message: str=Field(min_length=1,max_length=1500,pattern=r"\S")


class Rename(Input):
    title: str=Field(min_length=1,max_length=100,pattern=r"\S")


def require_conversation(db,id):
    row=db.get(Conversation,id)
    if not row:
        raise HTTPException(404,"Conversation not found.")
    return row


def new(db):
    row=Conversation(title="New conversation")
    db.add(row)
    db.commit()
    return row


def message_view(m):
    return dict(id=m.id,role=m.role,content=m.content,created_at=m.created_at,**m.details)


@router.post("/conversations")
def create(db:Database):
    row=new(db)
    return dict(id=row.id,title=row.title)


@router.get("/conversations")
def conversations(db:Database):
    return [dict(id=c.id,title=c.title) for c in db.scalars(select(Conversation).order_by(Conversation.created_at.desc()))]


@router.get("/conversations/{id}")
def history(id:UUID,db:Database):
    c=require_conversation(db,id)
    return dict(id=id,title=c.title,messages=[message_view(m) for m in db.scalars(select(Message)
                .where(Message.conversation_id==id).order_by(Message.created_at,Message.id))])


@router.patch("/conversations/{id}")
def rename(id:UUID,data:Rename,db:Database):
    c=require_conversation(db,id)
    c.title=data.title.strip()
    db.commit()
    return dict(id=id,title=c.title)


@router.delete("/conversations/{id}")
def remove(id:UUID,db:Database):
    c=require_conversation(db,id)
    db.execute(delete(Message).where(Message.conversation_id==id))
    db.delete(c)
    db.commit()
    return dict(deleted=id)


@router.post("/chat")
def chat(data:ChatRequest,request:Request,db:Database):
    if SECRET.search(data.message):
        raise HTTPException(422,"Remove credentials before sending. This message was not saved.")
    c=require_conversation(db,data.conversation_id) if data.conversation_id else new(db)
    if c.title=="New conversation":
        c.title=data.message[:80]
    user=Message(conversation_id=c.id,role="user",content=data.message)
    db.add(user)
    db.commit()
    content,details=reply(db,request.app.state,c,data.message)
    assistant=Message(conversation_id=c.id,role="assistant",content=content,details=details)
    db.add(assistant)
    db.commit()
    return dict(conversation_id=c.id,title=c.title,user=message_view(user),assistant=message_view(assistant))
