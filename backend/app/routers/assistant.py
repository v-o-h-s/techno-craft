import json
import logging
import queue
import threading

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.security import CurrentMember
from app.services import assistant

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
log = logging.getLogger("spectral.assistant")


class Message(BaseModel):
    role: str
    content: str = Field(max_length=20000)
    # References an earlier answer cited, so follow-up questions keep the same C1, C2…
    sources: dict[str, dict] | None = None


class ChatIn(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=60)
    call_id: str | None = None


@router.post("/chat")
def chat(body: ChatIn, user: dict = CurrentMember):
    """Server-sent events: {"type": "step"} while tools run, then {"type": "answer"} or {"type": "error"}."""
    prior: dict[str, dict] = {}
    for m in body.messages:
        if m.role == "assistant" and m.sources:
            prior.update(m.sources)
    history = [{"role": m.role, "content": m.content} for m in body.messages]

    # The turn runs in a thread so the stream can send keep-alive comments while the model
    # thinks; otherwise proxies drop a connection that stays silent for a minute or more.
    out: queue.Queue = queue.Queue()

    def work():
        try:
            for event in assistant.chat(user, history, body.call_id, prior):
                out.put(event)
        except assistant.AssistantError as e:
            out.put({"type": "error", "message": str(e)})
        except Exception:
            log.exception("assistant turn failed")
            out.put({"type": "error", "message": "The assistant hit an unexpected error."})
        out.put(None)

    def events():
        threading.Thread(target=work, daemon=True).start()
        yield f"data: {json.dumps({'type': 'start'})}\n\n"
        while True:
            try:
                event = out.get(timeout=10)
            except queue.Empty:
                yield ": ping\n\n"
                continue
            if event is None:
                return
            yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
