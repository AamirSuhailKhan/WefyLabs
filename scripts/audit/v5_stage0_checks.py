"""Run bounded Stage 0 checks with no production env or external connections.

Frontend runs from a copy of tracked source without .env files, using installed
dependencies through a temporary junction. Python uses in-memory SQLite and a
memory Celery broker. These are local smoke checks, not provider/pilot proof.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/audit/v5_stage0"


def clean_environment() -> dict[str, str]:
    # Keep OS/tool discovery only. No inherited application credentials or URLs.
    allow = {"systemroot", "windir", "comspec", "path", "pathext", "temp", "tmp",
             "userprofile", "localappdata", "appdata", "programfiles", "programfiles(x86)",
             "programdata", "number_of_processors", "processor_architecture"}
    env = {k: v for k, v in os.environ.items() if k.lower() in allow}
    env.update({"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1",
                "ENV": "testing", "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
                "REDIS_URL": "redis://127.0.0.1:1/0", "CI": "1", "NEXT_TELEMETRY_DISABLED": "1",
                "NEXT_PUBLIC_API_URL": "http://127.0.0.1:1/api/v1",
                "BACKEND_INTERNAL_URL": "http://127.0.0.1:1/api/v1"})
    return env


def python_probe(kind: str) -> None:
    # This executes in its own child interpreter with a deliberately empty ENV_FILE.
    import dotenv
    dotenv.load_dotenv = lambda *args, **kwargs: False
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def guarded(method, sock, address):
        if not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1", "localhost"}:
            raise PermissionError("Stage 0 blocks external network connections")
        return method(sock, address)

    socket.socket.connect = lambda sock, address: guarded(original_connect, sock, address)
    socket.socket.connect_ex = lambda sock, address: guarded(original_connect_ex, sock, address)
    sys.path.insert(0, str(ROOT / "apps/api"))
    if kind == "api":
        from app.main import app
        from fastapi.testclient import TestClient
        with TestClient(app) as client:
            result = client.get("/health/live")
            assert result.status_code == 200, result.status_code
            assert result.json()["status"] == "alive"
        print("AUDIT_RESULT=" + json.dumps({"status_label": "LIVE_VERIFIED", "scope": "ASGI lifespan + GET /health/live only",
                                            "http_status": result.status_code, "db": "in-memory SQLite",
                                            "external_providers": "NOT RUN", "title": app.title}), flush=True)
    elif kind == "worker":
        from app.celery_app import celery_app
        from celery.signals import worker_ready
        celery_app.conf.update(broker_url="memory://", result_backend="cache+memory://",
                               worker_send_task_events=False, worker_enable_remote_control=False,
                               broker_connection_retry_on_startup=False)

        @worker_ready.connect(weak=False)
        def ready(**kwargs):
            print("AUDIT_WORKER_READY memory-broker; no tasks submitted", flush=True)

        celery_app.Worker(pool="solo", concurrency=1, loglevel="INFO", queues=["audit_stage0_empty"],
                          without_gossip=True, without_mingle=True, without_heartbeat=True).start()


def run_check(name: str, args: list[str], cwd: Path, env: dict, timeout: int) -> dict:
    started = time.monotonic()
    process = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace")
    timed_out = False
    try:
        output, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.terminate()
        try:
            output, _ = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate()
    # Child processes receive no secrets; logs contain only this synthetic environment.
    (OUT / f"{name}.log").write_text(output, encoding="utf-8")
    worker_ready = name == "worker" and "AUDIT_WORKER_READY" in output
    result = {"name": name, "command": args, "exit_code": process.returncode,
              "timed_out": timed_out, "duration_seconds": round(time.monotonic() - started, 2),
              "status": "PASS" if worker_ready or process.returncode == 0 and not timed_out else "FAIL",
              "log": f"docs/audit/v5_stage0/{name}.log"}
    if worker_ready:
        result["limitation"] = "Worker reached ready on memory broker; terminated after bounded observation; no Redis/tasks verified."
    print(json.dumps(result), flush=True)
    return result


def frontend_boot(web: Path, env: dict) -> dict:
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    args = ["node", str(web / "node_modules/next/dist/bin/next"), "start", "--hostname", "127.0.0.1", "--port", str(port)]
    result = {"name": "frontend_boot", "command": args, "status": "FAIL",
              "scope": "GET / HTML on local Next server; no browser interactions or backend flow"}
    with (OUT / "frontend_boot.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(args, cwd=web, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 35
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
                        html = response.read().decode("utf-8")
                        if response.status == 200 and "<html" in html.lower():
                            result.update(status="PASS", http_status=response.status, html_bytes=len(html.encode()))
                            break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.3)
        finally:
            process.terminate()
            process.wait(timeout=10)
    print(json.dumps(result), flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", choices=["api", "worker"])
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--frontend-only", action="store_true", help="Retain existing API/worker evidence and rerun frontend checks")
    args = parser.parse_args()
    if args.probe:
        python_probe(args.probe)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    env = clean_environment()
    prior = OUT / "runtime_checks.json"
    checks = ([c for c in json.loads(prior.read_text(encoding="utf-8")) if c["name"] in {"api", "worker"}]
              if args.frontend_only and prior.exists() else [])
    # Keep temp files in the authorized audit directory. Junction cleanup never
    # recurses into the installed dependencies it points to.
    with tempfile.TemporaryDirectory(prefix=".v5-stage0-", dir=ROOT / "scripts/audit") as temporary:
        sandbox = Path(temporary)
        empty_env = sandbox / "empty.env"
        empty_env.write_text("# Intentionally empty audit environment\n", encoding="utf-8")
        env["ENV_FILE"] = str(empty_env)
        for name in (() if args.frontend_only else ("api", "worker")):
            checks.append(run_check(name, [sys.executable, str(Path(__file__).resolve()), "--probe", name],
                                    sandbox, env, 90 if name == "api" else 45))
        web = sandbox / "web"
        web.mkdir()
        paths = subprocess.check_output(["git", "ls-files", "-z", "apps/web"], cwd=ROOT).decode().rstrip("\0").split("\0")
        for name in paths:
            relative = Path(name).relative_to("apps/web")
            if relative.name.startswith(".env") or not (ROOT / name).is_file():
                continue
            destination = web / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)
        # No frontend source can read the original .env through Next's loader.
        target, link = ROOT / "apps/web/node_modules", web / "node_modules"
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        else:
            link.symlink_to(target, target_is_directory=True)
        try:
            guard = sandbox / "no-external-network.cjs"
            guard.write_text("""const net = require('node:net');
const original = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
  const first = args[0];
  const opts = Array.isArray(first) ? first[0] : first;
  const host = typeof opts === 'object' ? opts.host : typeof args[1] === 'string' ? args[1] : undefined;
  if (host && !['localhost', '127.0.0.1', '::1'].includes(host)) {
    throw new Error('Stage 0 blocks external network connections');
  }
  return original.apply(this, args);
};
""", encoding="utf-8")
            # NODE_OPTIONS treats backslashes as escapes, including on Windows.
            web_env = dict(env, NODE_OPTIONS=f'--require "{guard.as_posix()}"')
            npm = "npm.cmd" if sys.platform == "win32" else "npm"
            for name, script, seconds in [("frontend_typecheck", "typecheck", 90),
                                           ("frontend_lint", "lint", 90),
                                           ("frontend_specs", "test", 90)]:
                checks.append(run_check(name, [npm, "run", script], web, web_env, seconds))
            if not args.skip_build:
                checks.append(run_check("frontend_build", [npm, "run", "build"], web, web_env, 240))
                if checks[-1]["status"] == "PASS":
                    checks.append(frontend_boot(web, web_env))
        finally:
            if sys.platform == "win32":
                os.rmdir(link)
            else:
                link.unlink()
    (OUT / "runtime_checks.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print("Stage 0 checks recorded. No application source was modified.", flush=True)


if __name__ == "__main__":
    main()
