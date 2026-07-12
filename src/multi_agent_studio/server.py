from __future__ import annotations

import os
import gc
import json
import threading
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PLUGIN_ROOT / ".env")


def _configure_proxy() -> None:
    use_proxy = os.getenv("USE_PROXY", "FALSE").strip().upper() in {
        "TRUE",
        "1",
        "YES",
        "ON",
    }
    if not use_proxy:
        return
    proxy_url = os.getenv("PROXY_URL", "").strip()
    if not proxy_url:
        raise RuntimeError("USE_PROXY is TRUE but PROXY_URL is empty.")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ[name] = proxy_url


_configure_proxy()

import torch
from diffusers import AutoPipelineForText2Image
from docx import Document
from mcp.server.fastmcp import FastMCP
from pypdf import PdfReader
from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer

try:
    from .office_agent import ask_office, rebuild_index
except ImportError:
    from office_agent import ask_office, rebuild_index


mcp = FastMCP("Multi Agent Studio")

CODE_MODEL = os.getenv("HF_CODE_MODEL", "Qwen/Qwen3-8B")
CHAT_MODEL = os.getenv("HF_CHAT_MODEL", "Qwen/Qwen3-8B")
IMAGE_MODEL = os.getenv("HF_IMAGE_MODEL", "stabilityai/sdxl-turbo")
OUTPUT_DIR = (
    Path(os.getenv("MULTI_AGENT_OUTPUT_DIR", str(PLUGIN_ROOT / "outputs")))
    .expanduser()
    .resolve()
)
MAX_NEW_TOKENS = int(os.getenv("HF_MAX_NEW_TOKENS", "1024"))
INFERENCE_LOCK = threading.RLock()


def _device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _dtype() -> torch.dtype:
    if _device() == "cuda":
        return torch.bfloat16
    if _device() == "mps":
        return torch.float16
    return torch.float32


def _clear_device_cache() -> None:
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    elif torch.backends.mps.is_available():
        torch.mps.empty_cache()


def _unload_image_model() -> None:
    if _image_runtime.cache_info().currsize:
        _image_runtime.cache_clear()
        _clear_device_cache()


def _unload_text_models() -> None:
    if _text_runtime.cache_info().currsize:
        _text_runtime.cache_clear()
        _clear_device_cache()


@lru_cache(maxsize=2)
def _text_runtime(model_id: str):
    """Download a Hugging Face text model once, then keep it loaded."""
    _unload_image_model()
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=_dtype())
    model.to(_device())
    model.eval()
    return tokenizer, model


@lru_cache(maxsize=1)
def _image_runtime():
    """Download the Hugging Face image model once, then keep it loaded."""
    _unload_text_models()
    pipeline = AutoPipelineForText2Image.from_pretrained(
        IMAGE_MODEL, torch_dtype=_dtype()
    )
    pipeline.to(_device())
    return pipeline


def _answer(model_id: str, system: str, prompt: str) -> str:
    return "".join(_stream_answer(model_id, system, prompt))


def _stream_answer(model_id: str, system: str, prompt: str):
    """Yield decoded fragments as the local model generates them."""
    with INFERENCE_LOCK:
        tokenizer, model = _text_runtime(model_id)
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        rendered = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = tokenizer(rendered, return_tensors="pt").to(_device())
        streamer = TextIteratorStreamer(
            tokenizer, skip_prompt=True, skip_special_tokens=True
        )
        kwargs = {
            **inputs,
            "streamer": streamer,
            "max_new_tokens": MAX_NEW_TOKENS,
            "do_sample": True,
            "temperature": 0.7,
            "top_p": 0.9,
            "pad_token_id": tokenizer.eos_token_id,
        }
        worker = threading.Thread(target=model.generate, kwargs=kwargs, daemon=True)
        worker.start()
        for fragment in streamer:
            if fragment:
                yield fragment
        worker.join()


def _safe_output_path(filename: str, allowed_suffixes: set[str]) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / Path(filename).name
    if path.suffix.lower() not in allowed_suffixes:
        raise ValueError(
            f"Output file must use one of: {', '.join(sorted(allowed_suffixes))}"
        )
    return path


def _read_document(path_text: str) -> str:
    path = Path(path_text).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")
    if path.suffix.lower() == ".pdf":
        return "\n\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    if path.suffix.lower() == ".docx":
        doc = Document(path)
        body = [p.text for p in doc.paragraphs]
        body += [
            "\t".join(c.text for c in row.cells)
            for table in doc.tables
            for row in table.rows
        ]
        return "\n".join(body)
    if path.suffix.lower() in {".txt", ".md"}:
        return path.read_text(encoding="utf-8")
    raise ValueError("Supported inputs are PDF, DOCX, TXT, and Markdown.")


@mcp.tool()
def coding_agent(task: str, context: str = "") -> str:
    """Run a locally downloaded Hugging Face coding model."""
    prompt = f"Task:\n{task}\n\nContext:\n{context}" if context else task
    return _answer(
        CODE_MODEL,
        "You are a senior software engineer. Be precise, secure, and test-oriented.",
        prompt,
    )


@mcp.tool()
def conversation_agent(message: str, context: str = "") -> str:
    """Run a locally downloaded Hugging Face conversational model."""
    prompt = f"Message:\n{message}\n\nContext:\n{context}" if context else message
    return _answer(
        CHAT_MODEL,
        "You are a thoughtful general assistant. Respond naturally and clearly.",
        prompt,
    )


@mcp.tool()
def image_agent(prompt: str, filename: str = "generated.png", seed: int = 0) -> str:
    """Generate a 512x512 PNG locally with a downloaded Hugging Face diffusion model."""
    path = _safe_output_path(filename, {".png"})
    generator_device = "cuda" if _device() == "cuda" else "cpu"
    generator = torch.Generator(device=generator_device).manual_seed(seed)
    with INFERENCE_LOCK:
        image = _image_runtime()(
            prompt=prompt,
            num_inference_steps=2,
            guidance_scale=0.0,
            height=512,
            width=512,
            generator=generator,
        ).images[0]
        image.save(path)
    return f"Image saved to {path}"


@mcp.tool()
def document_agent(task: str, input_path: str = "", output_filename: str = "") -> str:
    """Read or create documents using the local Hugging Face chat model."""
    source = _read_document(input_path) if input_path else ""
    source = source[:60_000]
    prompt = f"Task:\n{task}\n\nDocument content:\n{source}" if source else task
    content = _answer(
        CHAT_MODEL,
        "You are a document specialist. Be accurate, structured, and never invent missing facts.",
        prompt,
    )
    if not output_filename:
        return content
    path = _safe_output_path(output_filename, {".docx", ".md", ".txt"})
    if path.suffix.lower() == ".docx":
        doc = Document()
        for block in content.split("\n\n"):
            doc.add_paragraph(block)
        doc.save(path)
    else:
        path.write_text(content, encoding="utf-8")
    return f"Document saved to {path}\n\n{content}"


@mcp.tool()
def office_agent(question: str, parameters_json: str = "{}") -> str:
    """Answer office questions by vector-routing to approved read-only Oracle SQL."""
    parameters = json.loads(parameters_json)
    return json.dumps(ask_office(question, parameters), default=str, ensure_ascii=False)


@mcp.tool()
def rebuild_office_vector_index() -> str:
    """Rebuild the local vector index after the approved Oracle query catalog changes."""
    return f"Indexed {rebuild_index()} approved office queries."


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
