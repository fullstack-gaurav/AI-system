from datetime import datetime
import pytz

import anyio

import events
from apps.api.dependencies import ApplicationDependenciesDep
from apps.api.schemas import ChatRequest, ChatResponse, ConversationResponse, SessionResponse
from common.security import token_validation
from events.event_types import AgentStartedEvent
from fastapi import APIRouter, Depends, HTTPException, status
from infrastructure.database.client import save_session, save_conversation, fetch_session, fetch_conversation_by_sessionid
from utils.utils import create_uuid
from common.logging import get_logger

logger = get_logger(__name__)

conversation_router = APIRouter(prefix="/v1", tags=["Conversation"])

@conversation_router.post("/conversations", response_model=ChatResponse)
def conversations(
    request: ChatRequest,
    dependencies: ApplicationDependenciesDep,
    _: None = Depends(token_validation),
) -> ChatResponse:

    # Checking session
    session_id, existing_session_flag = create_session(request.user_id)
    conversation_id, existing_conversation_flag = create_conversation(request.user_id, session_id)

    logger.info("session_id and conversation_id are created")    

    # Checking request type
    session_request_type = get_session_request_type(existing_session_flag, request.user_id)
    conversation_request_type = get_conversation_request_type(existing_conversation_flag, request.user_id)            

    # Saving session
    if not existing_session_flag:
        logger.info(f"existing_session_flag: {existing_session_flag}")

        session_payload = SessionResponse(
            user_id=request.user_id,
            session_id=session_id,
            request_type=session_request_type,
            metadata=request.prompt,
            created_at=datetime.now(pytz.timezone("Asia/Kolkata")),
        )
        if not save_session(session_payload):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="session is not saved",
            )
        anyio.run(
            events.event_bus.publish,
            AgentStartedEvent(
                session_id=session_id,
                user_id=request.user_id,
                prompt=request.prompt,
                conversation_id=conversation_id,
                metadata={"request_type": session_request_type},
            ),
        )
        logger.info("session is saved")

    else:
        logger.info("session is already running")

    # Saving conversation    
    if not existing_conversation_flag:
        logger.info(f"existing_conversation_flag: {existing_conversation_flag}")

        conversation_payload = ConversationResponse(
        user_id=request.user_id,
        session_id=session_id,
        conversation_id=conversation_id,
        request_type=conversation_request_type,
        metadata=request.prompt,
        created_at=datetime.now(pytz.timezone("Asia/Kolkata")),
        )
        if not save_conversation(conversation_payload):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="conversation is not saved",
            )
        dependencies.redis_connection.add_stream_event(
        {
            "session_id":  conversation_payload.session_id,
            "conversation_id": conversation_payload.conversation_id,
            "request_type": session_request_type,
            "created_at": conversation_payload.created_at,
            "prompt": request.prompt,
        })

        dependencies.mongo_connection.add_data(
        {
            "user_id": conversation_payload.user_id,
            "session_id": conversation_payload.session_id,
            "conversation_id": conversation_payload.conversation_id,
            "created_at": conversation_payload.created_at,
            "prompt": request.prompt,
            "response": None,
        })
    
    else:
        logger.info("conversation is already running")
        
    return ChatResponse(user_id=request.user_id,
                        message = "Request is created",
                        status = status.HTTP_200_OK)


def create_session(user_id: int):
    result = fetch_session(user_id)
    logger.info(f"result: {result}")

    if not result:
        return create_uuid(), False
    return result._mapping["session_id"], True


def create_conversation(user_id: int, session_id: str):
    result = fetch_conversation_by_sessionid(user_id, session_id)

    if not result:
        return create_uuid(), False
    return create_uuid(), False



def get_session_request_type(existing_session: bool, user_id: int):
    return 'queued'

def get_conversation_request_type(existing_session: bool, user_id: int):
    return 'question'


