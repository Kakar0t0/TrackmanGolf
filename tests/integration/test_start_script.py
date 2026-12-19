"""Verify Windows startup against occupied loopback ports without touching the player's data."""

import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell launcher")
ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def local_service(title):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            if self.path == "/api/health":
                self.send_header("Content-Type", "application/json")
                body = b'{"status":"ok","version":"0.3.0","media":{"ffmpeg":true,"ffprobe":true}}'
            else:
                self.send_header("Content-Type", "text/html")
                body = f"<html><title>{title}</title></html>".encode()
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


def start(tmp_path, api, web):
    shell = shutil.which("pwsh.exe") or "powershell.exe"
    result = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-File", str(ROOT / "scripts/start.ps1"),
         "-ApiPort", str(api), "-WebPort", str(web)],
        cwd=ROOT, timeout=15, capture_output=True, errors="replace",
        env={**os.environ, "GOLF_DATA_DIR": str(tmp_path / "data")},
    )
    assert not (tmp_path / "data").exists()
    return result


def test_second_launch_reuses_the_running_practice(tmp_path):
    with local_service("API") as api, local_service("Ligne de jeu") as web:
        result = start(tmp_path, api, web)
        assert result.returncode == 0, result.stderr
        assert f"fonctionne deja. Ouvrez http://127.0.0.1:{web}/practice" in result.stdout
        assert "Ctrl+C" not in result.stdout


def test_conflicting_service_is_not_mistaken_for_practice(tmp_path):
    with local_service("API") as api, local_service("Another app") as web:
        result = start(tmp_path, api, web)
        assert result.returncode != 0
        assert "indisponibles" in result.stderr and str(web) in result.stderr
        assert "Ouvrez" not in result.stdout
