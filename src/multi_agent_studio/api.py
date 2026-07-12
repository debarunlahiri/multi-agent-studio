from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from multi_agent_studio.server import (
    CHAT_MODEL,
    CODE_MODEL,
    OUTPUT_DIR,
    _read_document,
    _stream_answer,
    document_agent,
    image_agent,
)
from multi_agent_studio.office_agent import ask_office, rebuild_index

app = FastAPI(title="Multi Agent Studio API", version="0.1.0")


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message]
    model: str = "conversation"
    stream: bool = True


class AgentRequest(BaseModel):
    prompt: str
    context: str = ""
    stream: bool = True


class ImageRequest(BaseModel):
    prompt: str
    filename: str = "generated.png"
    seed: int = 0


class DocumentRequest(BaseModel):
    task: str
    input_path: str = ""
    output_filename: str = ""
    stream: bool = True


class OfficeRequest(BaseModel):
    question: str
    parameters: dict = Field(default_factory=dict)


def specialist(name: str) -> tuple[str, str]:
    if name in {"coding", "code", "coding_agent"}:
        return (
            CODE_MODEL,
            "You are a senior software engineer. Be precise, secure, and test-oriented.",
        )
    if name in {"conversation", "chat", "conversation_agent"}:
        return (
            CHAT_MODEL,
            "You are a thoughtful general assistant. Respond naturally and clearly.",
        )
    if name in {"document", "document_agent"}:
        return (
            CHAT_MODEL,
            "You are a document specialist. Be accurate and never invent missing facts.",
        )
    raise HTTPException(404, f"Unknown specialist: {name}")


def sse(payload: dict | str) -> str:
    value = (
        payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    )
    return f"data: {value}\n\n"


def stream_chunks(name: str, model_id: str, system: str, prompt: str):
    response_id, created = f"chatcmpl-{uuid.uuid4().hex}", int(time.time())
    base = {
        "id": response_id,
        "object": "chat.completion.chunk",
        "created": created,
        "model": name,
    }
    yield sse(
        {
            **base,
            "choices": [
                {"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}
            ],
        }
    )
    for fragment in _stream_answer(model_id, system, prompt):
        yield sse(
            {
                **base,
                "choices": [
                    {"index": 0, "delta": {"content": fragment}, "finish_reason": None}
                ],
            }
        )
    yield sse({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    yield sse("[DONE]")


def complete(name: str, model_id: str, system: str, prompt: str) -> dict:
    content = "".join(_stream_answer(model_id, system, prompt))
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": name,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }


def response(name: str, model_id: str, system: str, prompt: str, stream: bool):
    if not stream:
        return complete(name, model_id, system, prompt)
    return StreamingResponse(
        stream_chunks(name, model_id, system, prompt),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/health")
def health():
    return {"status": "ok", "models_loaded_lazily": True}


@app.post("/v1/chat/completions")
def chat(request: ChatRequest):
    model_id, default_system = specialist(request.model)
    systems = [m.content for m in request.messages if m.role == "system"]
    prompt = "\n".join(
        f"{m.role}: {m.content}" for m in request.messages if m.role != "system"
    )
    return response(
        request.model,
        model_id,
        "\n".join(systems) or default_system,
        prompt,
        request.stream,
    )


@app.post("/v1/agents/{agent_name}")
def agent(agent_name: str, request: AgentRequest):
    model_id, system = specialist(agent_name)
    prompt = (
        f"{request.prompt}\n\nContext:\n{request.context}"
        if request.context
        else request.prompt
    )
    return response(agent_name, model_id, system, prompt, request.stream)


@app.post("/v1/images/generations")
def image(request: ImageRequest):
    result = image_agent(request.prompt, request.filename, request.seed)
    path = OUTPUT_DIR / Path(request.filename).name
    return {
        "created": int(time.time()),
        "data": [{"path": str(path), "url": f"/v1/files/{path.name}"}],
        "message": result,
    }


@app.get("/v1/files/{filename}")
def file(filename: str):
    path = OUTPUT_DIR / Path(filename).name
    if not path.is_file():
        raise HTTPException(404, "Output file not found")
    return FileResponse(path)


@app.post("/v1/documents")
def document(request: DocumentRequest):
    if request.output_filename:
        return {
            "result": document_agent(
                request.task, request.input_path, request.output_filename
            )
        }
    source = _read_document(request.input_path)[:60_000] if request.input_path else ""
    prompt = (
        f"Task:\n{request.task}\n\nDocument content:\n{source}"
        if source
        else request.task
    )
    model_id, system = specialist("document")
    return response("document", model_id, system, prompt, request.stream)


@app.post("/v1/office/query")
def office_query(request: OfficeRequest):
    return ask_office(request.question, request.parameters)


@app.post("/v1/office/rebuild-index")
def office_rebuild_index():
    return {"indexed_queries": rebuild_index()}
