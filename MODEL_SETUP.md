# Hugging Face Model Setup and Usage

Multi Agent Studio runs models locally. It does not call the OpenAI API or another hosted inference API. Model files are downloaded directly from Hugging Face and stored in the standard Hugging Face cache.

## 1. Included specialist models

The default configuration uses:

| Specialist | Default Hugging Face repository | Purpose |
| --- | --- | --- |
| Coding | `Qwen/Qwen3-8B` | Code generation, review, debugging, reasoning, and explanations |
| Conversation | `Qwen/Qwen3-8B` | General conversation, reasoning, writing, and document analysis |
| Image | `stabilityai/sdxl-turbo` | Local 512×512 image generation |
| Document | Uses the conversation model | Reads PDF, DOCX, TXT, and Markdown; creates DOCX, TXT, and Markdown |

The first use of a specialist downloads its model automatically. Coding, conversation, and document work share one Qwen3 model download and one in-memory runtime by default.

These defaults target the NVIDIA RTX 4000 Ada Generation with 20 GB VRAM. Qwen3-8B fits in BF16 with limited room for context and generation state. SDXL-Turbo also fits, but the server unloads text models before loading the image pipeline and unloads the image pipeline before returning to text. This prevents both workloads from occupying VRAM simultaneously.

`Qwen/Qwen3-Coder-Next` is newer and more specialized, but its full checkpoint has 80B total parameters and is not a practical Transformers default for a single 20 GB RTX 4000 Ada. Qwen3-8B is the balanced local choice for this hardware.

## 2. Hardware and storage expectations

The 1.5B text models are intended as relatively lightweight local defaults. Actual memory use varies by operating system, PyTorch version, precision, prompt length, and generated response length.

Plan for:

- Python 3.11 or newer.
- At least 32 GB system memory for comfortable use of the updated defaults; 64 GB is preferable when models must be loaded repeatedly.
- Approximately 20 GB or more of free disk space for the Qwen3-8B model and cache overhead.
- More than 10 GB of free disk space for SD-Turbo and its supporting components.
- Additional free space while downloads are incomplete or being updated.
- A CUDA GPU, Apple Silicon GPU, or CPU. CPU execution works but can be slow, especially for images.

The server deliberately keeps either the text runtime or the image runtime on the accelerator, not both. Switching between text and image specialists takes longer because weights must be moved out of memory and loaded again, but downloaded files remain cached on disk.

## 3. Install the Python environment

Run the setup command once. It installs PyTorch, Transformers, Diffusers, the MCP SDK, and document libraries. It does not download the AI models during setup.

### Windows Command Prompt

```bat
cd C:\path\to\multi-agent-studio
setup.bat
```

### Windows PowerShell

```powershell
cd C:\path\to\multi-agent-studio
.\setup.ps1
```

If PowerShell blocks the script, allow it for the current PowerShell process only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup.ps1
```

### macOS or Linux

```bash
cd /path/to/multi-agent-studio
./setup.sh
```

The resulting virtual environment is located at:

- Windows: `.venv\Scripts\python.exe`
- macOS/Linux: `.venv/bin/python`

## 4. Automatic model download

The simplest approach is to start the MCP server and call a tool. Its model downloads on the first call.

### Start manually on Windows

Command Prompt:

```bat
.venv\Scripts\python.exe src\multi_agent_studio\server.py
```

PowerShell:

```powershell
.\.venv\Scripts\python.exe .\src\multi_agent_studio\server.py
```

### Start manually on macOS or Linux

```bash
.venv/bin/python src/multi_agent_studio/server.py
```

The server uses MCP's standard-input/standard-output transport. It will appear to wait without displaying a chat prompt. This is expected: an MCP client must send requests to it.

An MCP client can run `launch.mjs`. The launcher automatically selects the correct virtual-environment Python executable for the current operating system.

Model download behavior by tool:

- Calling `coding_agent` downloads the coding model.
- Calling `conversation_agent` downloads the chat model.
- Calling `document_agent` downloads the chat model if it is not already cached.
- Calling `image_agent` downloads the diffusion model.

Do not close the MCP client or terminate the server during the initial download. Large Hugging Face files can take considerable time depending on the connection.

## 5. Download models before starting the server

Pre-downloading is useful for deployment, slow connections, and offline use. Use the Hugging Face CLI installed inside the project environment.

### Recommended anonymous downloader

The included `download_models.py` downloads every configured model with `token=False`. It does not read or require a Hugging Face login.

It displays repository inspection status, file count, estimated size, destination, per-file progress bars, elapsed time, and the final saved path. Existing cached files are reused. Set `HF_DOWNLOAD_WORKERS=4` in `.env` to control parallel file downloads.

Before contacting Hugging Face, it tests whether the configured proxy host and port accept a TCP connection. Configure the checks with:

```dotenv
PROXY_CONNECT_TIMEOUT=5
HF_METADATA_TIMEOUT=15
SKIP_MODEL_INSPECTION=FALSE
```

Set `SKIP_MODEL_INSPECTION=TRUE` to omit the optional file-count and estimated-size request. This does not bypass the proxy and does not fix an unreachable proxy; the actual model download still requires working HTTPS access to Hugging Face.

Windows Command Prompt:

```bat
.venv\Scripts\python.exe download_models.py
```

Windows PowerShell:

```powershell
& .\.venv\Scripts\python.exe .\download_models.py
```

macOS/Linux:

```bash
.venv/bin/python download_models.py
```

The selected defaults—`Qwen/Qwen3-8B` and `stabilityai/sdxl-turbo`—are public, non-gated repositories. No Hugging Face account, login, or access token is needed for them.

### Windows Command Prompt

```bat
.venv\Scripts\huggingface-cli.exe download Qwen/Qwen3-8B
.venv\Scripts\huggingface-cli.exe download stabilityai/sdxl-turbo
```

If `huggingface-cli.exe` is unavailable, use the module command:

```bat
.venv\Scripts\python.exe -m huggingface_hub.commands.huggingface_cli download Qwen/Qwen2.5-Coder-1.5B-Instruct
```

### Windows PowerShell

```powershell
& .\.venv\Scripts\huggingface-cli.exe download Qwen/Qwen3-8B
& .\.venv\Scripts\huggingface-cli.exe download stabilityai/sdxl-turbo
```

### macOS or Linux

```bash
.venv/bin/huggingface-cli download Qwen/Qwen3-8B
.venv/bin/huggingface-cli download stabilityai/sdxl-turbo
```

The server automatically finds these cached snapshots when their repository IDs match the configured model IDs.

## 6. Hugging Face authentication

Authentication is not required for the included defaults. Do not run `hf auth login` or `huggingface-cli login` on the company network for this configuration.

Authentication is relevant only if you deliberately replace a default with a private or gated repository. Such a repository is unsuitable for a no-login company installation.

For a gated model:

1. Open its Hugging Face repository page.
2. Read and accept the repository license or access conditions.
3. Create a read token in your Hugging Face account settings.
4. Authenticate the project environment.

Windows:

```bat
.venv\Scripts\huggingface-cli.exe login
```

macOS/Linux:

```bash
.venv/bin/huggingface-cli login
```

Paste the token when requested. Do not put the token in source control.

If company policy forbids Hugging Face login, do not use gated or private replacement models. Choose only repositories that allow anonymous file downloads.

### Company-network limitation

Anonymous access still requires HTTPS connectivity to these hosts:

- `huggingface.co`
- `cdn-lfs.huggingface.co`
- Hugging Face Xet/CAS download hosts used for large model files

No code change can bypass a corporate firewall or proxy that blocks those hosts. In that situation, download the public models on an approved network, copy the Hugging Face cache to the company computer, and enable offline mode as described below. This still requires no Hugging Face login.

For automated environments, set `HF_TOKEN` in the process that launches the server:

Windows PowerShell:

```powershell
$env:HF_TOKEN = "hf_your_token"
```

macOS/Linux:

```bash
export HF_TOKEN="hf_your_token"
```

## 7. Where models are stored

The default Hugging Face cache locations are typically:

- Windows: `%USERPROFILE%\.cache\huggingface\hub`
- macOS: `~/.cache/huggingface/hub`
- Linux: `~/.cache/huggingface/hub`

To store models on another drive, set `HF_HOME` before starting the server or downloading models.

Windows PowerShell:

```powershell
$env:HF_HOME = "D:\HuggingFace"
```

Windows Command Prompt:

```bat
set HF_HOME=D:\HuggingFace
```

macOS/Linux:

```bash
export HF_HOME="/mnt/models/huggingface"
```

Use the same `HF_HOME` value when downloading models and when launching the server. Otherwise, the server may not see the previously downloaded cache.

### Download to another drive or custom location

There are two supported ways to keep model files outside the default user-profile cache.

#### Option A: Move the complete Hugging Face cache

This is the recommended method. Set `HF_HOME` in `.env` to a directory on the desired drive:

Windows:

```dotenv
HF_HOME=D:\AIModels\HuggingFace
```

macOS/Linux:

```dotenv
HF_HOME=/mnt/ai-models/huggingface
```

Then run the anonymous downloader:

Windows PowerShell:

```powershell
& .\.venv\Scripts\python.exe .\download_models.py
```

macOS/Linux:

```bash
.venv/bin/python download_models.py
```

Because the downloader and server both load the same `.env`, the server automatically finds models under `HF_HOME`. The `HF_CODE_MODEL`, `HF_CHAT_MODEL`, and `HF_IMAGE_MODEL` values can remain as Hugging Face repository IDs.

Example:

```dotenv
HF_HOME=D:\AIModels\HuggingFace
HF_CODE_MODEL=Qwen/Qwen3-8B
HF_CHAT_MODEL=Qwen/Qwen3-8B
HF_IMAGE_MODEL=stabilityai/sdxl-turbo
```

#### Option B: Download each repository into a normal directory

Set `MODEL_DOWNLOAD_DIR` when you want ordinary, directly visible model folders instead of Hugging Face's cache structure.

Windows `.env` example:

```dotenv
MODEL_DOWNLOAD_DIR=D:\AIModels\MultiAgentStudio
```

macOS/Linux `.env` example:

```dotenv
MODEL_DOWNLOAD_DIR=/mnt/ai-models/multi-agent-studio
```

Run `download_models.py`. It creates directories resembling:

```text
D:\AIModels\MultiAgentStudio\Qwen--Qwen3-8B
D:\AIModels\MultiAgentStudio\stabilityai--sdxl-turbo
```

After the download, change the model variables in `.env` from repository IDs to those local paths.

Windows:

```dotenv
MODEL_DOWNLOAD_DIR=D:\AIModels\MultiAgentStudio
HF_CODE_MODEL=D:\AIModels\MultiAgentStudio\Qwen--Qwen3-8B
HF_CHAT_MODEL=D:\AIModels\MultiAgentStudio\Qwen--Qwen3-8B
HF_IMAGE_MODEL=D:\AIModels\MultiAgentStudio\stabilityai--sdxl-turbo
```

macOS/Linux:

```dotenv
MODEL_DOWNLOAD_DIR=/mnt/ai-models/multi-agent-studio
HF_CODE_MODEL=/mnt/ai-models/multi-agent-studio/Qwen--Qwen3-8B
HF_CHAT_MODEL=/mnt/ai-models/multi-agent-studio/Qwen--Qwen3-8B
HF_IMAGE_MODEL=/mnt/ai-models/multi-agent-studio/stabilityai--sdxl-turbo
```

Transformers and Diffusers accept these local directory paths directly. After a complete download, the server can load them without contacting Hugging Face.

Important Windows notes:

- Use an absolute path with a drive letter.
- A `.env` value does not require doubled backslashes; `D:\AIModels\Models` is valid as written.
- Ensure the account running the MCP or API server has read access to the model folders.
- Ensure the target drive has enough free space before downloading.
- Do not place model folders inside the Git repository.

### Copy models from another computer

If the company network blocks model downloads entirely:

1. Configure `MODEL_DOWNLOAD_DIR` on a computer with approved internet access.
2. Run `download_models.py` without logging into Hugging Face.
3. Copy the resulting `Qwen--Qwen3-8B` and `stabilityai--sdxl-turbo` folders to the company computer using an approved transfer method.
4. Set all three model variables to their absolute local paths.
5. Enable offline mode:

```dotenv
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1
```

With complete local model folders, no Hugging Face connection or login is required at runtime.

## Proxy configuration

The MCP server and `download_models.py` load configuration from the plugin's `.env` file before importing Hugging Face, Transformers, or Diffusers libraries.

Enable the configured company proxy:

```dotenv
USE_PROXY=TRUE
PROXY_URL=http://107.100.6.30:8080
```

Disable proxy usage:

```dotenv
USE_PROXY=FALSE
PROXY_URL=http://107.100.6.30:8080
```

When enabled, the application sets `HTTP_PROXY`, `HTTPS_PROXY`, `http_proxy`, and `https_proxy` for its own process. This covers Hugging Face metadata requests and model-file downloads made by the Python libraries.

Accepted true values are `TRUE`, `1`, `YES`, and `ON`, ignoring letter case. Every other value disables the proxy. If proxy use is enabled while `PROXY_URL` is empty, the server stops with a clear configuration error.

The proxy must support HTTPS tunneling to Hugging Face download domains. If it requires a username and password, use a URL in the form `http://username:password@host:port`, percent-encoding special characters. Treat an authenticated proxy URL as a secret because `.env` contains credentials; `.env` is already excluded by `.gitignore`.

## 8. Select different Hugging Face models

The server reads these environment variables:

| Variable | Default |
| --- | --- |
| `HF_CODE_MODEL` | `Qwen/Qwen3-8B` |
| `HF_CHAT_MODEL` | `Qwen/Qwen3-8B` |
| `HF_IMAGE_MODEL` | `stabilityai/sdxl-turbo` |
| `HF_MAX_NEW_TOKENS` | `1024` |
| `MULTI_AGENT_OUTPUT_DIR` | Plugin `outputs` directory through `.mcp.json` |

Example on Windows PowerShell:

```powershell
$env:HF_CODE_MODEL = "organization/coding-model"
$env:HF_CHAT_MODEL = "organization/instruction-model"
$env:HF_IMAGE_MODEL = "organization/diffusers-model"
$env:HF_MAX_NEW_TOKENS = "512"
```

Example on macOS/Linux:

```bash
export HF_CODE_MODEL="organization/coding-model"
export HF_CHAT_MODEL="organization/instruction-model"
export HF_IMAGE_MODEL="organization/diffusers-model"
export HF_MAX_NEW_TOKENS="512"
```

Start the MCP client or API server from the same terminal so it inherits these variables.

Replacement text models must be compatible with `AutoModelForCausalLM` and should provide a chat template. Replacement image models must be compatible with Diffusers `AutoPipelineForText2Image`. A random Hugging Face repository will not necessarily satisfy these requirements.

Larger models generally need more RAM or GPU memory. Change one model at a time and verify its model card before downloading it.

## 9. Run fully offline

First download every configured model while online. Then set offline flags before launching the server.

Windows PowerShell:

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
```

macOS/Linux:

```bash
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
```

If a required file is missing from the cache, offline startup will fail instead of downloading it. Temporarily remove the offline variables, download the complete repository, and try again.

## 10. Using the four tools through an MCP client

After connecting the server, ask your MCP client to use a specific specialist. Example requests:

```text
Use the coding agent to explain the authentication code in this project.
```

```text
Use the conversation agent to help me plan a three-day study schedule.
```

```text
Use the image agent to create a cinematic illustration of a futuristic Kolkata street.
```

```text
Use the document agent to summarize C:\Users\me\Documents\report.pdf.
```

```text
Use the document agent to create meeting-notes.docx from this text.
```

Images and created documents are written to the configured output directory. Input document paths must be accessible on the same computer where the MCP server runs.

## 11. Important operating details

- The specialists are MCP tools, not four independent background services.
- Models load lazily. Starting the server does not immediately load all models into memory.
- The first call is slower because files must be downloaded and model weights loaded.
- Later calls reuse the downloaded cache and keep recently used runtimes in memory.
- Restarting the MCP server clears models from RAM but does not delete downloaded files.
- Deleting the Hugging Face cache forces the models to download again.
- Document extraction happens locally before the extracted text is passed to the local chat model.
- PDF text extraction works for text-based PDFs. Scanned image-only PDFs need OCR, which is not included yet.

## 12. Troubleshooting

### Virtual environment not found

Run the setup script for the operating system. The MCP launcher expects `.venv` inside the plugin directory.

### `python` or `py` is not recognized on Windows

Install Python 3.11 or newer from Python's official Windows installer and enable “Add Python to PATH,” then open a new terminal.

### Download returns 401 or 403

The repository may be gated or private. Accept its license on Hugging Face and authenticate with a token that has read access.

### Model download repeatedly restarts

Check free disk space, network stability, antivirus interference, and write access to `HF_HOME`. Hugging Face normally resumes incomplete cached downloads.

### Out-of-memory error

- Close other memory-heavy applications.
- Use smaller text or image models.
- Reduce `HF_MAX_NEW_TOKENS`.
- Restart the MCP or API server to unload all model runtimes.
- Avoid calling coding, chat, and image specialists in the same server session on low-memory systems.

### Apple Silicon MPS error

Some model operations may not be implemented by the installed PyTorch MPS backend. Set this before launching the server to allow CPU fallback:

```bash
export PYTORCH_ENABLE_MPS_FALLBACK=1
```

### Image generation is very slow

CPU image generation can be slow. SD-Turbo uses one inference step in this project, but a supported GPU is still strongly preferred.

### The MCP client does not show the tools

Confirm that:

1. The operating-system setup script completed successfully.
2. The `.venv` directory exists inside the plugin.
3. Node.js is available to run `launch.mjs`.
4. The plugin is installed and enabled.
5. The MCP client has been restarted after server configuration changes.

### A replacement model fails to load

Check the model card. Text models need Transformers causal-language-model compatibility and a usable chat template. Image models need a supported Diffusers text-to-image pipeline. Some repositories require custom code, additional libraries, authentication, or a specific Transformers version.
