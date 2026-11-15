from datetime import datetime
from typing import Literal, TypeAlias
from pydantic import BaseModel


class AuthRequest(BaseModel):
    user_id: int
    cretead_at: datetime


class UserLoginRequest(BaseModel):
    user_id: int
    role: Literal["admin", "interviewer", "candidate"]


class UserLoginResponse(BaseModel):
    user_id: int
    message: str
    status: int


class UserLoginError(Exception):
    pass



SessionType: TypeAlias  = Literal['queued', 'started', 'completed' ,'cancelled']
ConversationType: TypeAlias  = Literal['question','answer']

class ChatRequest(BaseModel):
    user_id: int    
    prompt: str

class ChatResponse(BaseModel):
    user_id: int    
    message: str
    status: int

class SessionResponse(BaseModel):
    user_id: int
    session_id: str
    request_type: SessionType
    metadata: str | None = None    
    created_at: datetime

class ConversationResponse(BaseModel):
    user_id: int
    session_id: str
    conversation_id: str
    request_type: ConversationType
    metadata: str | None = None    
    created_at: datetime

class AgentError(Exception):
    pass


