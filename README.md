# Multi Agent Studio

A standalone local MCP and HTTP API server with four specialist tools:

- `coding_agent`: coding, review, debugging, and technical planning
- `conversation_agent`: everyday chat, explanations, and brainstorming
- `image_agent`: PNG generation
- `document_agent`: read PDF/DOCX/TXT/MD and create DOCX/MD/TXT
- `office_agent`: vector-route office questions to approved read-only Oracle SQL

It can also expose local HTTP APIs with ChatGPT-style token streaming. See [API.md](./API.md).

For complete installation, model-download, offline-use, and troubleshooting instructions, see [MODEL_SETUP.md](./MODEL_SETUP.md).

For Oracle office-information routing and query-catalog setup, see [OFFICE_AGENT.md](./OFFICE_AGENT.md).

## Requirements

- Python 3.11+
- Enough disk and memory for the selected Hugging Face models

## Run locally

macOS/Linux:

```bash
cd multi-agent-studio
./setup.sh
.venv/bin/python src/multi_agent_studio/server.py
```

Windows Command Prompt:

```bat
cd multi-agent-studio
setup.bat
.venv\Scripts\python.exe src\multi_agent_studio\server.py
```

Windows PowerShell:

```powershell
cd multi-agent-studio
.\setup.ps1
.\.venv\Scripts\python.exe .\src\multi_agent_studio\server.py
```

The process uses MCP's stdio transport, so it waits for an MCP client rather than showing a prompt.

## MCP client configuration

The included `.mcp.json` uses the cross-platform `launch.mjs` launcher. It selects `.venv/bin/python` on macOS/Linux and `.venv\Scripts\python.exe` on Windows. Configure your MCP client to run `node` with the absolute path to `launch.mjs`, or adapt `.mcp.json` to the client's configuration format. Models download from Hugging Face on the first call and are reused from the normal cache afterward.

The default models are public and do not require a Hugging Face account or token. To pre-download them explicitly without authentication, run `python download_models.py` with the project virtual environment. The downloader passes `token=False` and disables Hugging Face telemetry.

Both the MCP server and anonymous downloader load `.env`. Set `USE_PROXY=TRUE` with `PROXY_URL=http://host:port` to route Hugging Face HTTP and HTTPS downloads through a proxy. Set `USE_PROXY=FALSE` to connect directly.

The RTX 4000 Ada defaults are `Qwen/Qwen3-8B` for both coding and chat, and `stabilityai/sdxl-turbo` for images. Change them with `HF_CODE_MODEL`, `HF_CHAT_MODEL`, and `HF_IMAGE_MODEL`. Generated artifacts go to `outputs/`.

## Important distinction

These are four specialist MCP tools, not four long-running autonomous processes. The connected MCP client chooses which tool to call. Persistent memory, agent-to-agent handoffs, or parallel orchestration can be added as a separate coordinator layer.
