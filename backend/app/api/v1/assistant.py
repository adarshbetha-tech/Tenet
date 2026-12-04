from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.services.ai import (
    AGENT_NAMES,
    SUGGESTED_QUESTIONS_BY_WORKSPACE,
    TOOL_DEFINITIONS,
    WORKSPACE_GREETINGS,
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantStatusResponse,
    CreateConversationRequest,
    archive_conversation,
    create_conversation,
    delete_conversation,
    gemini_provider,
    get_conversation_detail,
    list_conversations,
    process_assistant_chat,
)

router = APIRouter(prefix="/assistant", tags=["AI Financial Assistant"])


@router.get("/status", response_model=AssistantStatusResponse)
async def get_assistant_status(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    available, msg = await gemini_provider.check_availability()
    return AssistantStatusResponse(
        configured=gemini_provider.is_configured,
        available=available,
        provider="google-genai" if gemini_provider.is_configured else "deterministic_fallback",
        model=gemini_provider.model_name if gemini_provider.is_configured else None,
        read_only=True,
        supported_workspaces=["personal", "minor", "parent", "business"],
        agents_count=len(AGENT_NAMES),
        tools_count=len(TOOL_DEFINITIONS),
        message=msg,
    )


@router.get("/suggestions")
async def get_assistant_suggestions(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    ws_type = ctx.workspace.workspace_type
    return {
        "workspace_id": ctx.workspace.id,
        "workspace_type": ws_type,
        "greeting": WORKSPACE_GREETINGS.get(ws_type, WORKSPACE_GREETINGS["personal"]),
        "suggestions": SUGGESTED_QUESTIONS_BY_WORKSPACE.get(ws_type, SUGGESTED_QUESTIONS_BY_WORKSPACE["personal"]),
    }


@router.get("/conversations")
async def list_assistant_conversations(
    include_archived: bool = Query(False),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return {
        "conversations": [
            c.model_dump()
            for c in await list_conversations(
                db,
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                include_archived=include_archived,
            )
        ]
    }


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def create_assistant_conversation(
    req: CreateConversationRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return {
        "conversation": (
            await create_conversation(
                db,
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                title=req.title,
            )
        ).model_dump()
    }


@router.get("/conversations/{conversation_id}")
async def get_assistant_conversation_detail(
    conversation_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await get_conversation_detail(
            db,
            conversation_id=conversation_id,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/conversations/{conversation_id}/archive")
async def archive_assistant_conversation(
    conversation_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    try:
        return {
            "conversation": (
                await archive_conversation(
                    db,
                    conversation_id=conversation_id,
                    workspace_id=ctx.workspace.id,
                    user_id=ctx.user.id,
                )
            ).model_dump()
        }
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/conversations/{conversation_id}")
async def delete_assistant_conversation(
    conversation_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    try:
        await delete_conversation(
            db,
            conversation_id=conversation_id,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
        )
        return {"success": True}
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/chat", response_model=AssistantChatResponse)
async def post_assistant_chat(
    req: AssistantChatRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await process_assistant_chat(
            db,
            ctx=ctx,
            message=req.message,
            conversation_id=req.conversation_id,
            allow_external_ai=req.allow_external_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
