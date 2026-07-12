"""Download the default public models without Hugging Face authentication."""

import os
import socket
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def configure_proxy() -> None:
    use_proxy = os.getenv("USE_PROXY", "FALSE").strip().upper() in {"TRUE", "1", "YES", "ON"}
    if not use_proxy:
        return
    proxy_url = os.getenv("PROXY_URL", "").strip()
    if not proxy_url:
        raise RuntimeError("USE_PROXY is TRUE but PROXY_URL is empty.")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ[name] = proxy_url


configure_proxy()

from huggingface_hub import HfApi, snapshot_download
from tqdm.auto import tqdm


MODELS = (
    os.getenv("HF_CODE_MODEL", "Qwen/Qwen3-8B"),
    os.getenv("HF_CHAT_MODEL", "Qwen/Qwen3-8B"),
    os.getenv("HF_IMAGE_MODEL", "stabilityai/sdxl-turbo"),
)


def env_true(name: str, default: str = "FALSE") -> bool:
    return os.getenv(name, default).strip().upper() in {"TRUE", "1", "YES", "ON"}


def check_proxy() -> None:
    if not env_true("USE_PROXY"):
        print("Proxy: disabled", flush=True)
        return
    proxy_url = os.getenv("PROXY_URL", "").strip()
    parsed = urlparse(proxy_url)
    if not parsed.hostname or not parsed.port:
        raise RuntimeError("PROXY_URL must include a hostname and port, for example http://proxy.company:8080")
    timeout = float(os.getenv("PROXY_CONNECT_TIMEOUT", "5"))
    print(f"Proxy: testing {parsed.hostname}:{parsed.port} ({timeout:g}s timeout)...", flush=True)
    try:
        with socket.create_connection((parsed.hostname, parsed.port), timeout=timeout):
            pass
    except OSError as error:
        raise RuntimeError(
            f"Cannot connect to proxy {parsed.hostname}:{parsed.port}: {error}. "
            "Confirm the proxy address, connect to the company VPN/network, or set USE_PROXY=FALSE for a direct connection."
        ) from error
    print("Proxy TCP connection: OK", flush=True)


def main() -> None:
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.pop("HF_HUB_DISABLE_PROGRESS_BARS", None)
    download_root_text = os.getenv("MODEL_DOWNLOAD_DIR", "").strip()
    download_root = Path(download_root_text).expanduser().resolve() if download_root_text else None
    if download_root:
        download_root.mkdir(parents=True, exist_ok=True)
    models = tuple(dict.fromkeys(MODELS))
    print(f"Preparing to download {len(models)} unique model repository/repositories.", flush=True)
    print("Authentication: anonymous (token=False)", flush=True)
    destination = f"normal folders under {download_root}" if download_root else "default Hugging Face cache"
    print(f"Destination: {destination}", flush=True)
    check_proxy()

    api = HfApi(token=False)
    for index, model_id in enumerate(models, start=1):
        if not env_true("SKIP_MODEL_INSPECTION"):
            print(f"\n[{index}/{len(models)}] Inspecting {model_id}...", flush=True)
            try:
                info = api.model_info(
                    model_id,
                    files_metadata=True,
                    token=False,
                    timeout=float(os.getenv("HF_METADATA_TIMEOUT", "15")),
                )
                files = info.siblings or []
                total_bytes = sum(item.size for item in files if getattr(item, "size", None))
                size_text = f"{total_bytes / (1024 ** 3):.2f} GiB" if total_bytes else "unknown"
                print(f"Files listed: {len(files)}", flush=True)
                print(f"Estimated repository size: {size_text}", flush=True)
            except Exception as error:
                print(f"Inspection unavailable: {type(error).__name__}: {error}", flush=True)
                print("Continuing directly to the download...", flush=True)
        else:
            print(f"\n[{index}/{len(models)}] Skipping inspection for {model_id}.", flush=True)
        local_dir = download_root / model_id.replace("/", "--") if download_root else None
        print(f"Target: {local_dir or 'default Hugging Face cache'}", flush=True)
        print("Starting download; cached files will be reused.", flush=True)
        started = time.monotonic()
        saved_path = snapshot_download(
            repo_id=model_id,
            token=False,
            local_dir=local_dir,
            max_workers=int(os.getenv("HF_DOWNLOAD_WORKERS", "4")),
            tqdm_class=tqdm,
        )
        elapsed = time.monotonic() - started
        print(f"Completed in {elapsed / 60:.1f} minute(s).", flush=True)
        print(f"Saved at: {saved_path}", flush=True)
    print("\nAll configured models are downloaded and ready.", flush=True)
    if download_root:
        print("Set HF_CODE_MODEL, HF_CHAT_MODEL, and HF_IMAGE_MODEL to the printed local paths.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDownload cancelled. Partial files can be resumed later.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        print(f"\nDownload failed: {error}", file=sys.stderr)
        print("No login is required; this failure is related to connectivity, proxy, disk, or model access.", file=sys.stderr)
        raise SystemExit(1)
