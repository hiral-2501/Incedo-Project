"""RAG Chat and history endpoints (with optional SSE streaming)."""

import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.core.security import UserContext, can_access_collection, get_current_user
from app.rag.pipeline import rag_pipeline
from app.schemas.chat import ChatMessageRecord, ChatRequest, ChatResponse

router = APIRouter(tags=["RAG Chatbot"])


@router.post("/api/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    user: UserContext = Depends(get_current_user),
):
    if req.collection and req.collection != "all" and not can_access_collection(user, req.collection):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User '{user.username}' does not have access to collection '{req.collection}'.",
        )

    result = rag_pipeline.run(
        req=req,
        username=user.username,
        allowed_collections=user.allowed_collections,
    )

    if req.stream:
        def event_stream():
            words = result.answer.split(" ")
            for i in range(0, len(words), 4):
                chunk = " ".join(words[i : i + 4]) + (" " if i + 4 < len(words) else "")
                yield f"data: {json.dumps({'type': 'token', 'content': chunk})}\n\n"
            yield f"data: {json.dumps({'type': 'complete', 'payload': result.model_dump()})}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return result


@router.get("/api/chat/history", response_model=List[ChatMessageRecord])
async def get_chat_history(
    session_id: str = Query(default="default-session"),
    user: UserContext = Depends(get_current_user),
):
    return rag_pipeline.get_history(session_id)


@router.delete("/api/chat/history")
async def clear_chat_history(
    session_id: str = Query(default="default-session"),
    user: UserContext = Depends(get_current_user),
):
    rag_pipeline.clear_history(session_id)
    return {"status": "cleared", "session_id": session_id}
