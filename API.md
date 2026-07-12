# Local HTTP and Realtime API

Multi Agent Studio can run as an HTTP API in addition to MCP. Coding, conversation, and document answers use Server-Sent Events (SSE), so clients can display generated text progressively.

## Start the API

Windows PowerShell:

```powershell
& .\.venv\Scripts\python.exe .\run_api.py
```

Windows Command Prompt:

```bat
.venv\Scripts\python.exe run_api.py
```

macOS/Linux:

```bash
.venv/bin/python run_api.py
```

Defaults from `.env`:

```dotenv
API_HOST=127.0.0.1
API_PORT=8000
```



## Completions streaming

Send `POST /v1/chat/completions`:

```json
{
  "model": "coding",
  "stream": true,
  "messages": [
    {"role": "system", "content": "Keep responses concise."},
    {"role": "user", "content": "Write a Python binary search function."}
  ]
}
```

Valid model aliases are `coding`, `conversation`, and `document`. With `stream: true`, the content type is `text/event-stream`. Each event contains an `chat.completion.chunk`; completion ends with:

```text
data: [DONE]
```

PowerShell streaming example:

```powershell
$body = @{
  model = "coding"
  stream = $true
  messages = @(@{role="user"; content="Explain dependency injection."})
} | ConvertTo-Json -Depth 5

curl.exe -N -H "Content-Type: application/json" -d $body `
  http://127.0.0.1:8000/v1/chat/completions
```

Set `stream: false` to receive one JSON response after generation finishes.

## Simple specialist API

Send `POST /v1/agents/coding`, `/v1/agents/conversation`, or `/v1/agents/document`:

```json
{
  "prompt": "Explain dependency injection.",
  "context": "The reader knows basic Python.",
  "stream": true
}
```

## Image API

Send `POST /v1/images/generations`:

```json
{
  "prompt": "A futuristic Kolkata street at night",
  "filename": "kolkata.png",
  "seed": 42
}
```

Image generation returns after the file is created. The response includes its local path and a `/v1/files/{filename}` URL.

## Document API

Send `POST /v1/documents` to stream an analysis:

```json
{
  "task": "Summarize this report and list action items.",
  "input_path": "C:\\Users\\me\\Documents\\report.pdf",
  "stream": true
}
```

To create a file, provide `output_filename` and use `stream: false`:

```json
{
  "task": "Create structured meeting notes.",
  "input_path": "C:\\Users\\me\\Documents\\transcript.txt",
  "output_filename": "meeting-notes.docx",
  "stream": false
}
```

## Endpoints

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/health` | Health check without loading models |
| POST | `/v1/chat/completions` | Streaming or complete text response |
| POST | `/v1/agents/{name}` | Simple specialist interface |
| POST | `/v1/images/generations` | Generate a local image |
| POST | `/v1/documents` | Analyze or create a document |
| POST | `/v1/office/query` | Vector-route and execute approved Oracle SQL |
| POST | `/v1/office/rebuild-index` | Rebuild the approved-query vector index |
| GET | `/v1/files/{filename}` | Retrieve a generated artifact |

## Concurrency and security

Inference is serialized with one lock to avoid exceeding the RTX 4000 Ada's 20 GB VRAM. Text and image model families unload each other when switching workloads.

The API has no authentication and is intended for trusted localhost use. Before network exposure, add authentication, TLS, rate limits, request-size limits, audit logging, and stricter file-path authorization.
