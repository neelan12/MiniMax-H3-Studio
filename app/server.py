"""MiniMax H3 Studio: a small local web app for MiniMax H3 (video + sound) on this PC, with an optional Modal cloud mode.

Double-click "2 - Start H3 Studio.bat" (or run `python server.py`). It starts ComfyUI in the background if it is not
already running, then opens http://127.0.0.1:7865 in the browser. The page takes a prompt plus three optional inputs
(start image, petti video = camera reference, character sheet) and saves the finished MP4 (with sound) in app/outputs.
Standard library only, plus Pillow, imageio-ffmpeg and websocket-client.
"""
import base64, glob, io, json, os, shutil, subprocess, sys, threading, time, urllib.request, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image, ImageOps
import imageio_ffmpeg
import websocket

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)  # the MiniMax-H3-Studio folder
HOME = os.path.expanduser("~")


def _find_comfy():
    cands = (os.environ.get("H3_COMFY_DIR", ""), os.path.join(os.path.dirname(ROOT), "ComfyUI_windows_portable"),
             r"C:\AI\ComfyUI_windows_portable", os.path.join(HOME, "AI", "ComfyUI_windows_portable"))
    for p in cands:
        if p and os.path.exists(os.path.join(p, "ComfyUI", "main.py")): return p
    return cands[1]


COMFY_DIR = _find_comfy()
MODELS_DIR = os.path.join(COMFY_DIR, "ComfyUI", "models")
# Cloud-only setup (no NVIDIA GPU / under 4 GB VRAM): no ComfyUI on this PC, every video is made on Modal
CLOUD_ONLY = os.path.exists(os.path.join(ROOT, "cloud_only.txt")) and not os.path.exists(os.path.join(COMFY_DIR, "ComfyUI", "main.py"))
COMFY = "http://127.0.0.1:8188"
PORT = 7865
OUT = os.path.join(HERE, "outputs"); os.makedirs(OUT, exist_ok=True)
FF = imageio_ffmpeg.get_ffmpeg_exe()
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# the 5 files the setup downloads (folder under ComfyUI\models, file name)
UNET = "minimax_h3_fl2va_pruned_fp8_Q4_0.gguf"
LORA = "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"
TE = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
VVAE = "minimax_h3_video_vae_int8_convrot.safetensors"
AVAE = "minimax_h3_audio_vae_fp32.safetensors"
FILES = [("unet", UNET), ("loras", LORA), ("text_encoders", TE), ("vae", VVAE), ("vae", AVAE)]
# petti video (camera reference) on the laptop needs one more file, downloaded the first time it is used
CN = "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors"
CN_URL = "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/model_patches/" + CN
CN_BYTES = 2296635360

SECONDS = {"5": 124, "8": 196, "10": 244, "15": 362}  # 24 fps; the model makes 4 to 15 s per shot
STAGES = {"1": "Loading the model", "2": "Loading the model", "3": "Reading your prompt", "6": "Reading your prompt",
          "30": "Loading the camera control", "33": "Reading your petti video", "11": "Generating video + sound",
          "12": "Decoding the video", "13": "Decoding the sound", "14": "Saving", "15": "Saving"}

JOBS = {}
engine = {"state": "starting", "msg": "Starting the video engine…", "proc": None}
connect = {"state": "idle", "step": 0, "steps": 4, "msg": "", "log": []}
_HC = None


def cloud_mod():  # cloud/h3_cloud.py (Modal client + credit ledger), loaded on first use
    global _HC
    if _HC is None:
        sys.path.insert(0, os.path.join(ROOT, "cloud")); import h3_cloud; _HC = h3_cloud
    return _HC


def cloud_ready(): return os.path.exists(os.path.join(HOME, ".modal.toml")) and os.path.exists(os.path.join(ROOT, "cloud", "connected.json"))


def credit():
    if not cloud_ready(): return {"connected": False}
    try: return dict(cloud_mod().status(), connected=True)
    except Exception as e: return {"connected": False, "error": str(e)[:200]}


def missing_files(): return [] if CLOUD_ONLY else [n for d, n in FILES if not os.path.exists(os.path.join(MODELS_DIR, d, n))]


# ---------------- ComfyUI engine ----------------
def comfy_up():
    try:
        urllib.request.urlopen(COMFY + "/system_stats", timeout=2); return True
    except Exception:
        return False


def start_engine():
    if CLOUD_ONLY:
        engine.update(state="cloud_only", msg="Cloud-only setup: videos are made on Modal cloud"); return
    if comfy_up():
        engine.update(state="ready", msg="Engine ready"); return
    py = os.path.join(COMFY_DIR, "python_embeded", "python.exe")
    if not os.path.exists(py):
        engine.update(state="error", msg='ComfyUI not found. Run "1 - Setup (first time only).bat" first.'); return
    engine.update(state="starting", msg="Starting the video engine (first time ~30 s)…")
    log = open(os.path.join(HERE, "engine.log"), "w", encoding="utf-8", errors="ignore")
    engine["proc"] = subprocess.Popen([py, "-s", os.path.join(COMFY_DIR, "ComfyUI", "main.py"), "--windows-standalone-build",
                                       "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch"],
                                      cwd=COMFY_DIR, stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN)
    for _ in range(240):
        if comfy_up():
            engine.update(state="ready", msg="Engine ready"); return
        if engine["proc"].poll() is not None:
            engine.update(state="error", msg="The engine stopped while starting. See app/engine.log"); return
        time.sleep(1)
    engine.update(state="error", msg="The engine did not start in 4 minutes. See app/engine.log")


# ---------------- inputs ----------------
def data_bytes(url): return base64.b64decode(url.split(",", 1)[-1])


def pick_size(r, table): return min(table, key=lambda e: abs(e[0] - r))[1]


SIZES = {"laptop": [(16 / 9, (864, 480)), (1.0, (640, 640)), (9 / 16, (480, 864))],
         "laptop_cam": [(16 / 9, (736, 416)), (1.0, (560, 560)), (9 / 16, (416, 736))],
         "cloud": [(16 / 9, (1344, 768)), (1.0, (1024, 1024)), (9 / 16, (768, 1344))]}


def probe_ratio(path):
    out = subprocess.run([FF, "-hide_banner", "-i", path], capture_output=True, text=True, creationflags=NOWIN).stderr
    import re
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", out)
    return (int(m.group(1)) / int(m.group(2))) if m else 16 / 9


def make_control(src, dst, w, h, frames):
    """petti video -> edge (canny) video at the generation size: the model follows its camera and layout."""
    vf = f"fps=24,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},edgedetect=low=0.08:high=0.22,format=yuv420p"
    subprocess.run([FF, "-y", "-v", "error", "-i", src, "-an", "-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-crf", "14", dst],
                   check=True, creationflags=NOWIN)


def fetch_cn(job):
    dst = os.path.join(MODELS_DIR, "model_patches", CN)
    if os.path.exists(dst) and os.path.getsize(dst) == CN_BYTES: return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    job.update(stage="Downloading the camera-control file (2.3 GB, one time)", progress=0.01)
    p = subprocess.Popen(["curl.exe", "-L", "--fail", "-C", "-", "--retry", "20", "--retry-delay", "5", "-s", "-o", dst + ".part", CN_URL], creationflags=NOWIN)
    while p.poll() is None:
        time.sleep(2)
        if os.path.exists(dst + ".part"):
            f = os.path.getsize(dst + ".part") / CN_BYTES
            job.update(stage=f"Downloading the camera-control file (2.3 GB, one time)  {round(f * 100)}%", progress=0.01 + 0.08 * f)
    if p.returncode != 0: raise RuntimeError("Camera-control file download failed. Check the internet and press Generate again (it resumes).")
    os.replace(dst + ".part", dst)


def workflow(prompt, w, h, length, seed, prefix, first="", control=""):
    """Laptop graph: Q4 GGUF + turbo LoRA (8 steps). With a petti video: Fun ControlNet, no LoRA, 20 steps."""
    wf = {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": UNET}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": TE, "type": "minimax", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": VVAE}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": AVAE}},
        "6": {"class_type": "MiniMaxH3ImageToVideo", "inputs": {"clip": ["3", 0], "vae": ["4", 0], "prompt": prompt, "width": w, "height": h, "length": length}},
        "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["7", 0], "guider": ["10", 0], "sampler": ["8", 0], "sigmas": ["9", 0], "latent_image": ["6", 1]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
        "13": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["11", 0], "vae": ["5", 0]}},
        "14": {"class_type": "CreateVideo", "inputs": {"images": ["12", 0], "audio": ["13", 0], "fps": 24}},
        "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}},
    }
    if first:
        wf["20"] = {"class_type": "LoadImage", "inputs": {"image": first}}
        wf["6"]["inputs"]["first_frame"] = ["20", 0]
    if control:
        wf["30"] = {"class_type": "ModelPatchLoader", "inputs": {"name": CN}}
        wf["31"] = {"class_type": "LoadVideo", "inputs": {"file": control}}
        wf["32"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["31", 0]}}
        wf["33"] = {"class_type": "MiniMaxH3FunControlNetApply", "inputs": {"model": ["1", 0], "model_patch": ["30", 0], "vae": ["4", 0], "strength": 0.6,
                                                                               "start_percent": 0.0, "end_percent": 0.5, "control_video": ["32", 0]}}
        model, steps = ["33", 0], 20
    else:
        wf["2"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": LORA, "strength_model": 1}}
        model, steps = ["2", 0], 8
    wf["9"] = {"class_type": "BasicScheduler", "inputs": {"model": model, "scheduler": "simple", "steps": steps, "denoise": 1}}
    wf["10"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": ["6", 0]}}
    return wf


# ---------------- one job ----------------
def run_job(jid, req):
    job = JOBS[jid]
    try:
        job.update(state="running", stage="Preparing your inputs", t0=time.time())
        cloud = req.get("mode") == "cloud"
        inp = os.path.join(COMFY_DIR, "ComfyUI", "input") if not cloud else OUT
        length = SECONDS.get(str(req.get("seconds")), 124)
        seed = int(req.get("seed") or int(time.time()) % 100000)
        prompt = req["prompt"].strip()
        img = Image.open(io.BytesIO(data_bytes(req["image"]))).convert("RGB") if req.get("image") else None
        sheet = Image.open(io.BytesIO(data_bytes(req["sheet"]))).convert("RGB") if req.get("sheet") else None
        raw_cam = ""
        if req.get("previz"):
            raw_cam = os.path.join(OUT, f"_cam_{jid}.mp4"); open(raw_cam, "wb").write(data_bytes(req["previz"]))
        ratio = (img.width / img.height) if img else (probe_ratio(raw_cam) if raw_cam else {"16:9": 16 / 9, "1:1": 1.0, "9:16": 9 / 16}.get(req.get("shape"), 16 / 9))
        w, h = pick_size(ratio, SIZES["cloud" if cloud else "laptop_cam" if raw_cam else "laptop"])
        first = control = ""
        if img:
            first = f"h3studio_{jid}.png"; ImageOps.fit(img, (w, h), Image.LANCZOS).save(os.path.join(inp, first))
        if raw_cam:
            control = f"h3studio_{jid}_cam.mp4"; make_control(raw_cam, os.path.join(inp, control), w, h, length); os.remove(raw_cam)
        stem = time.strftime("%Y%m%d_%H%M%S") + ("_cloud" if cloud else "_laptop")
        out = os.path.join(OUT, stem + ".mp4")
        if cloud:  # Modal L40S 48 GB, bigger model, 1344x768; credit ledger in cloud/usage.json
            HC = cloud_mod(); st = HC.status()
            if st["blocked"]: raise RuntimeError(f"Modal free credit almost used (${st['spent']} of $30 this month). " + ("Cloud is off until next month." if CLOUD_ONLY else "Switch to Laptop until next month."))
            refs = []
            if sheet:
                refs = [os.path.join(OUT, f"_sheet_{jid}.png")]; sheet.save(refs[0])
                if "<Picture" not in prompt:  # the reference model needs the picture named in the prompt
                    prompt = "The main subject is exactly the one shown in <Picture 1>: same shape, colours and details. " + prompt
            job.update(stage="Generating on Modal cloud (48 GB GPU) - the first shot after a break takes 1-2 min more to start", progress=0.15)
            r = HC.run(prompt, out, w, h, length, seed, first=os.path.join(inp, first) if first else "", control=os.path.join(inp, control) if control else "", refs=refs)
            job["cost"] = r["usd"]
            for p in refs + [os.path.join(inp, x) for x in (first, control) if x]:
                if os.path.exists(p): os.remove(p)
        else:
            if sheet: raise RuntimeError("Character sheet works in Cloud mode. On the laptop use it as the start image instead.")
            if control: fetch_cn(job)
            cid = uuid.uuid4().hex

            def listen():  # progress from ComfyUI's websocket (sampler steps, which node is running)
                try:
                    ws = websocket.create_connection(f"ws://127.0.0.1:8188/ws?clientId={cid}", timeout=5); ws.settimeout(2)
                    while job["state"] == "running":
                        try: msg = ws.recv()
                        except websocket.WebSocketTimeoutException: continue
                        if not isinstance(msg, str): continue
                        d = json.loads(msg)
                        if d.get("type") == "progress" and job["stage"].startswith("Generating"):
                            v, mx = d["data"]["value"], d["data"]["max"]
                            job.update(stage=f"Generating video + sound  (step {v} of {mx})", progress=0.12 + 0.72 * v / mx)
                        elif d.get("type") == "executing" and d["data"].get("node"):
                            n = d["data"]["node"]; job["stage"] = STAGES.get(n, job["stage"])
                            if n == "12": job["progress"] = 0.88
                    ws.close()
                except Exception:
                    pass
            threading.Thread(target=listen, daemon=True).start()
            wf = workflow(prompt, w, h, length, seed, "h3_studio/" + jid, first, control)
            body = json.dumps({"prompt": wf, "client_id": cid}).encode()
            try:
                pid = json.load(urllib.request.urlopen(urllib.request.Request(COMFY + "/prompt", data=body, headers={"Content-Type": "application/json"})))["prompt_id"]
            except urllib.error.HTTPError as e:
                raise RuntimeError("The engine rejected the job: " + e.read().decode(errors="ignore")[-500:])
            job.update(stage="Loading the model", progress=0.04)
            while True:
                hist = json.load(urllib.request.urlopen(f"{COMFY}/history/{pid}"))
                if pid in hist:
                    st = hist[pid].get("status", {})
                    if st.get("status_str") == "error":
                        raise RuntimeError("The engine reported an error: " + json.dumps(st.get("messages", []))[-500:])
                    if st.get("completed"): break
                time.sleep(1.5)
            job.update(stage="Saving", progress=0.95)
            vids = sorted(glob.glob(os.path.join(COMFY_DIR, "ComfyUI", "output", "h3_studio", jid + "_*")), key=os.path.getmtime)
            vids = [v for v in vids if v.lower().endswith((".mp4", ".webm", ".mkv"))]
            if not vids: raise RuntimeError("The engine finished but no video file was found in ComfyUI\\output\\h3_studio")
            shutil.copy(vids[-1], out)
        subprocess.run([FF, "-y", "-v", "error", "-sseof", "-0.2", "-i", out, "-update", "1", "-frames:v", "1", os.path.join(OUT, stem + "_last.png")], creationflags=NOWIN)
        secs = round(time.time() - job["t0"])
        with open(os.path.join(OUT, stem + ".json"), "w", encoding="utf-8") as f:
            json.dump({"prompt": prompt, "mode": "cloud" if cloud else "laptop", "size": [w, h], "frames": length, "seed": seed, "image": bool(img),
                       "petti_video": bool(control), "character_sheet": bool(sheet), "seconds": secs, "cloud_usd": job.get("cost")}, f, ensure_ascii=False, indent=1)
        job.update(state="done", stage="Ready", progress=1.0, video="/outputs/" + stem + ".mp4", last="/outputs/" + stem + "_last.png", seconds=secs)
    except Exception as e:
        job.update(state="error", stage="Failed", error=str(e))


# ---------------- Connect Modal (the button) ----------------
def _clean(line):
    """Keep account names and one-time links out of the on-screen log."""
    import re
    line = re.sub(r"https://modal\.com/(?!token-flow)\S+", "https://modal.com/...", line)  # the one-time sign-in link stays: it is needed if the browser does not open
    line = re.sub(r"(?:the )?[\w\-.]+ workspace", "your workspace", line)
    line = re.sub(r"profile [\w\-.]+", "profile (your account)", line)
    return line


def connect_modal():
    """Same four steps as doing it by hand in a terminal: install modal, authorize in the browser, deploy the cloud app, copy the models (cloud side)."""
    py = sys.executable; cdir = os.path.join(ROOT, "cloud")  # the Python this Studio runs on (ComfyUI's, or H3_python on a cloud-only PC)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

    def step(n, msg, args, cwd=None):
        connect.update(step=n, msg=msg); connect["log"].append(f"[{n}/4] {msg}")
        p = subprocess.Popen([py, "-s"] + args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
        for line in p.stdout:
            line = line.rstrip()
            if line: connect["log"].append("   " + _clean(line)[-160:]); del connect["log"][:-60]
        if p.wait() != 0: raise RuntimeError(f"Step {n} failed. " + (connect["log"][-1].strip() if connect["log"] else ""))
    try:
        connect.update(state="running", log=[])
        step(1, "Installing the Modal tool", ["-m", "pip", "install", "--disable-pip-version-check", "-q", "modal", "truststore"])
        if os.path.exists(os.path.join(HOME, ".modal.toml")):
            connect.update(step=2, msg="This PC is already linked to your Modal account"); connect["log"].append("[2/4] Already linked to your Modal account")
        else:
            step(2, "Linking your Modal account - a browser tab opens, click Authorize", ["-m", "modal", "setup"])
        step(3, "Setting up the H3 cloud app", ["modal_run.py", "deploy", "modal_h3.py"], cdir)
        step(4, "Copying the models inside Modal (runs in the cloud, 15-25 min, one time)", ["modal_run.py", "run", "modal_h3.py::download"], cdir)
        json.dump({"t": time.strftime("%Y-%m-%d %H:%M")}, open(os.path.join(cdir, "connected.json"), "w"))
        connect.update(state="done", msg="Cloud ready")
    except Exception as e:
        connect.update(state="error", msg=str(e)[:300])


# ---------------- web ----------------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/index.html"):
            return self.send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html; charset=utf-8")
        if p == "/api/health":
            if engine["state"] == "ready" and not comfy_up(): threading.Thread(target=start_engine, daemon=True).start()
            return self.send(200, {"state": engine["state"], "msg": engine["msg"], "missing": missing_files(), "cloud": cloud_ready(), "cloud_only": CLOUD_ONLY, "connect": connect})
        if p == "/api/credit":
            return self.send(200, credit())
        if p == "/api/status":
            jid = self.path.split("id=")[-1]
            j = dict(JOBS.get(jid, {"state": "missing"})); j["elapsed"] = round(time.time() - j.get("t0", time.time()))
            return self.send(200, j)
        if p == "/api/history":
            items = []
            for mp4 in sorted(glob.glob(os.path.join(OUT, "2*.mp4")), reverse=True)[:12]:
                meta = os.path.splitext(mp4)[0] + ".json"
                d = json.load(open(meta, encoding="utf-8")) if os.path.exists(meta) else {}
                items.append({"video": "/outputs/" + os.path.basename(mp4), "prompt": d.get("prompt", ""), "mode": d.get("mode", ""), "seconds": d.get("seconds")})
            return self.send(200, items)
        if p.startswith("/outputs/"):
            f = os.path.join(OUT, os.path.basename(p))
            if os.path.exists(f):
                data = open(f, "rb").read()
                self.send_response(200); self.send_header("Content-Type", "image/png" if f.endswith(".png") else "video/mp4"); self.send_header("Content-Length", str(len(data)))
                if "download=1" in self.path: self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(f)}"')
                self.end_headers(); self.wfile.write(data); return
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/generate":
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            cloud = req.get("mode") == "cloud"
            if not cloud and CLOUD_ONLY: return self.send(400, {"error": "Laptop mode needs an NVIDIA GPU (at least 4 GB VRAM, 8 GB recommended). This PC uses Cloud mode."})
            if cloud and not cloud_ready(): return self.send(400, {"error": "Cloud is not connected yet. Press Connect Modal first."})
            if not cloud and missing_files(): return self.send(400, {"error": 'Model files are missing. Run "1 - Setup (first time only).bat" again - it continues where it stopped.'})
            if not cloud and engine["state"] != "ready": return self.send(503, {"error": engine["msg"]})
            if not req.get("prompt", "").strip(): return self.send(400, {"error": "Write a prompt first."})
            if any(j["state"] in ("running", "queued") for j in JOBS.values()): return self.send(409, {"error": "A video is already being made. Wait for it to finish."})
            jid = uuid.uuid4().hex[:8]; JOBS[jid] = {"state": "queued", "stage": "Queued", "progress": 0.0, "t0": time.time()}
            threading.Thread(target=run_job, args=(jid, req), daemon=True).start()
            return self.send(200, {"id": jid})
        if self.path == "/api/modal/connect":
            if connect["state"] != "running": threading.Thread(target=connect_modal, daemon=True).start()
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    threading.Thread(target=start_engine, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"MiniMax H3 Studio is running at http://127.0.0.1:{PORT}")
    print("Keep this window open while you make videos. Close it to stop.")
    if "--no-browser" not in sys.argv: threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    srv.serve_forever()
