"""Start GreenFlow with one command:  python run.py

Builds the React app when it is missing or older than its sources (needs Node.js), then serves
app + API on http://localhost:8000.

    python run.py --tunnel        also opens a public HTTPS link (Cloudflare quick tunnel, needs cloudflared)
    python run.py --port 8001     another port
    python run.py --no-browser    don't open a browser tab
"""
import argparse
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
DIST_INDEX = APP / "dist" / "index.html"


def frontend_is_stale() -> bool:
    if not DIST_INDEX.exists():
        return True
    built = DIST_INDEX.stat().st_mtime
    sources = [APP / "index.html", APP / "package.json", *(APP / "src").rglob("*"), *(APP / "public").rglob("*")]
    return any(p.is_file() and p.stat().st_mtime > built for p in sources)


def build_frontend(port: int) -> None:
    if not (APP / "package.json").exists() or not frontend_is_stale():
        return
    npm = shutil.which("npm")
    if npm is None:
        print(f"Node.js not found: starting the API only (http://localhost:{port}/docs).")
        return
    if not (APP / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=APP, check=True)
    subprocess.run([npm, "run", "build"], cwd=APP, check=True)


def start_tunnel(port: int) -> subprocess.Popen | None:
    """Start a Cloudflare quick tunnel and print its public URL when it appears."""
    cloudflared = shutil.which("cloudflared")
    if cloudflared is None:
        print("cloudflared not found: install it with  winget install --id Cloudflare.cloudflared")
        return None
    proc = subprocess.Popen(
        [cloudflared, "tunnel", "--no-autoupdate", "--url", f"http://localhost:{port}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
    )

    log = proc.stderr
    assert log is not None

    def watch() -> None:
        shown = False
        for line in log:  # cloudflared logs to stderr; keep draining it so it never blocks
            match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if match and not shown:
                shown = True
                bar = "=" * 64
                print(f"\n{bar}\n  Public link: {match.group(0)}\n  Anyone with it can use the app (and your Gemini key's quota).\n{bar}\n", flush=True)

    threading.Thread(target=watch, daemon=True).start()
    return proc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run GreenFlow (app + API).")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--tunnel", action="store_true", help="share a public HTTPS link via a Cloudflare quick tunnel")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    build_frontend(args.port)
    sys.path.insert(0, str(ROOT / "src"))
    import uvicorn

    tunnel = start_tunnel(args.port) if args.tunnel else None
    if not args.no_browser:
        webbrowser.open(f"http://localhost:{args.port}")
    try:
        uvicorn.run("mindshift.api:app", port=args.port)
    finally:
        if tunnel is not None:
            tunnel.terminate()
