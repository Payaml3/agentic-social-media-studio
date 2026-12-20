"""The tiny job server that runs inside a rented RunPod GPU pod (stdlib only; sent as the pod's start command).

POST /job     body: tar.gz of renderers/blender + jobs/*.json, or of any renderer with a run.sh at its top
              (renderers/genvideo); header X-Token must match env JOB_TOKEN
GET  /status  {"state": "idle|setup|rendering|done|failed", "log": [...]}
GET  /result  tar.gz of out/<name>/{clip.mp4|preview_*.png, report.json}
Everything is deleted with the pod.
"""
import io
import json
import os
import subprocess
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOKEN = os.environ["JOB_TOKEN"]
WORK = Path("/work")
STATE = {"state": "idle", "log": []}


def log(msg):
    STATE["log"].append(msg)
    STATE["log"] = STATE["log"][-200:]
    print(msg, flush=True)


def sh(cmd, cwd=None):
    log("$ " + " ".join(cmd))
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = []
    for line in p.stdout:
        tail = (tail + [line.rstrip()])[-40:]  # stream so /status shows live progress (frame counts, device)
        if any(k in line for k in ("frame ", "DEVICE", "REPORT", "STEP", "Error", "rror:", "GPU", "Traceback")):
            log(line.rstrip())
    p.wait()
    if p.returncode:
        for line in tail:  # the full end of the output, so a failure can be diagnosed from the run log
            log("| " + line)
        raise RuntimeError(f"{cmd[0]} exited {p.returncode}")


def run(preview):
    try:
        STATE["state"] = "setup"
        sh(["nvidia-smi", "-L"])
        if (WORK / "run.sh").exists():  # a renderer that brings its own steps (renderers/genvideo)
            STATE["state"] = "rendering"
            sh(["bash", "run.sh"], cwd=WORK)
            STATE["state"] = "done"
            return
        sh(["pip", "install", "-q", "-r", "blender/requirements.txt"], cwd=WORK)
        kits = sorted({json.loads(p.read_text())["kit"] for p in (WORK / "jobs").glob("*.json")})
        sh(["python", "blender/assets.py", *kits], cwd=WORK)
        STATE["state"] = "rendering"
        for job in sorted((WORK / "jobs").glob("*.json")):
            sh(["python", "render_shot.py", str(job), str(WORK / "out" / job.stem)] + (["--preview"] if preview else []),
               cwd=WORK / "blender")
        STATE["state"] = "done"
    except Exception as e:
        log(f"FAILED: {e}")
        STATE["state"] = "failed"


class H(BaseHTTPRequestHandler):
    def _ok(self, body, ctype="application/json"):
        self.send_response(200); self.send_header("Content-Type", ctype); self.end_headers(); self.wfile.write(body)

    def _auth(self):
        if self.headers.get("X-Token") != TOKEN:
            self.send_response(403); self.end_headers(); return False
        return True

    def do_GET(self):
        if not self._auth():
            return
        if self.path == "/status":
            return self._ok(json.dumps(STATE).encode())
        if self.path == "/result" and STATE["state"] == "done":
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                for p in (WORK / "out").rglob("*"):
                    if p.is_file() and "frames" not in p.parts:
                        t.add(p, arcname=str(p.relative_to(WORK / "out")))
            return self._ok(buf.getvalue(), "application/gzip")
        self.send_response(404); self.end_headers()

    def do_POST(self):
        if not self._auth() or self.path != "/job" or STATE["state"] != "idle":
            if STATE["state"] != "idle":
                self.send_response(409); self.end_headers()
            return
        data = self.rfile.read(int(self.headers["Content-Length"]))
        WORK.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            t.extractall(WORK, filter="data")
        threading.Thread(target=run, args=(self.headers.get("X-Preview") == "1",), daemon=True).start()
        self._ok(b'{"accepted": true}')

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
