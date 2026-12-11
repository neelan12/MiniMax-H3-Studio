# MiniMax H3 (pruned INT8, 768p) text/image -> video+audio on Modal, L40S 48 GB.
# Same ComfyUI version and node graph as the laptop run (h3_t2v_local_q4.json), bigger model + fp16 video VAE.
# one-time (the Connect Modal button in H3 Studio does this):  python modal_run.py deploy modal_h3.py
#            python modal_run.py run modal_h3.py::download     (models into the "h3-models" volume, CPU only)
# use:       H3 Studio > Cloud mode (cloud/h3_cloud.py)
import modal, os, json, time, uuid, subprocess, glob, urllib.request

APP = "h3-studio"
app = modal.App(APP)
vol = modal.Volume.from_name("h3-models", create_if_missing=True)
COMFY = "/root/comfy"
UNET = "minimax_h3_fl2va_pruned_int8_convrot.safetensors"  # 21 GB
UNET_FULL = "minimax_h3_fl2va_int8_convrot.safetensors"  # 34 GB, not pruned
TE = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
VVAE = "minimax_h3_video_vae_fp16.safetensors"
AVAE = "minimax_h3_audio_vae_fp32.safetensors"
LORA8 = "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"
CN = "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors"
WANT = [  # (repo, file name, folder in the volume)
    ("Comfy-Org/MiniMax-H3", UNET, "diffusion_models"),
    ("Comfy-Org/MiniMax-H3", UNET_FULL, "diffusion_models"),
    ("Comfy-Org/MiniMax-H3", TE, "text_encoders"),
    ("Comfy-Org/MiniMax-H3", VVAE, "vae"),
    ("Comfy-Org/MiniMax-H3", AVAE, "vae"),
    ("lightx2v/Minimax-h3-Turbo", LORA8, "loras"),
    ("Comfy-Org/MiniMax-H3", CN, "model_patches"),
    ("Comfy-Org/MiniMax-H3", "re:ref2va", "diffusion_models"),
    ("Comfy-Org/MiniMax-H3", "minimax_h3_ref2va_pruned_int8_convrot.safetensors", "diffusion_models"),  # ControlNet patch needs the pruned model  # reference-to-video model, biggest int8 file that is not pruned
]
EXTRA = """h3:
  base_path: /models
  diffusion_models: diffusion_models
  text_encoders: text_encoders
  vae: vae
  loras: loras
  model_patches: model_patches
"""
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "ffmpeg")
    .run_commands(f"git clone --depth 1 --branch v0.43.0 https://github.com/Comfy-Org/ComfyUI {COMFY}",
                  f"pip install -r {COMFY}/requirements.txt")
    .pip_install("huggingface_hub[hf_transfer]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)


@app.function(image=image, volumes={"/models": vol}, timeout=7200, cpu=4)
def download():
    from huggingface_hub import hf_hub_download, list_repo_files
    listing = {}
    for repo, name, folder in WANT:
        if repo not in listing: listing[repo] = list_repo_files(repo)
        if name.startswith("re:"):
            key = name[3:]
            c = [p for p in listing[repo] if key in os.path.basename(p) and p.endswith(".safetensors")]
            print("CANDIDATES", key, c)
            pick = [p for p in c if "int8" in p and "pruned" not in p] or [p for p in c if "int8" in p] or c
            if not pick: print("MISSING pattern", key); continue
            hits = pick[:1]; name = os.path.basename(hits[0])
        else:
            hits = [p for p in listing[repo] if os.path.basename(p) == name]
        dst = f"/models/{folder}/{name}"
        if os.path.exists(dst): print("HAVE", name, round(os.path.getsize(dst) / 1e9, 2), "GB"); continue
        if not hits:
            print("MISSING", name, "in", repo, "- files there:", [p for p in listing[repo] if p.endswith((".safetensors", ".gguf"))][:80]); continue
        os.makedirs(f"/models/{folder}", exist_ok=True)
        t = time.time(); p = hf_hub_download(repo, hits[0], local_dir="/tmp/hf")
        subprocess.run(["mv", p, dst], check=True); vol.commit()
        print("GOT", name, round(os.path.getsize(dst) / 1e9, 2), "GB in", round(time.time() - t), "s")
    print("DOWNLOAD_DONE")


def workflow(prompt, w, h, length, seed, steps, turbo, first, last, prefix, unet=UNET, control="", cn_strength=0.7, cn_end=0.6, refs=(), ref_videos=()):
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": TE, "type": "minimax", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": VVAE}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": AVAE}},
        "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["7", 0], "guider": ["10", 0], "sampler": ["8", 0], "sigmas": ["9", 0], "latent_image": ["6", 1]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
        "13": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["11", 0], "vae": ["5", 0]}},
        "14": {"class_type": "CreateVideo", "inputs": {"images": ["12", 0], "audio": ["13", 0], "fps": 24}},
        "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}},
    }
    model = ["1", 0]
    if turbo:
        wf["2"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model, "lora_name": LORA8, "strength_model": 1}}
        model = ["2", 0]
    if control:  # previz: control video (canny / depth / pose frames) through the Fun ControlNet Union patch
        wf["30"] = {"class_type": "ModelPatchLoader", "inputs": {"name": CN}}
        wf["31"] = {"class_type": "LoadVideo", "inputs": {"file": control}}
        wf["32"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["31", 0]}}
        wf["33"] = {"class_type": "MiniMaxH3FunControlNetApply", "inputs": {"model": model, "model_patch": ["30", 0], "vae": ["4", 0], "strength": cn_strength,
                                                                               "start_percent": 0.0, "end_percent": cn_end, "control_video": ["32", 0]}}
        model = ["33", 0]
    wf["9"] = {"class_type": "BasicScheduler", "inputs": {"model": model, "scheduler": "simple", "steps": steps, "denoise": 1}}
    wf["10"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": ["6", 0]}}
    if refs or ref_videos:  # ref2va: reference images are <Picture 1>, <Picture 2> ... in the prompt
        wf["6"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {"clip": ["3", 0], "vae": ["4", 0], "audio_vae": ["5", 0], "prompt": prompt,
                                                                           "width": w, "height": h, "length": length, "ref_image_size": "max"}}
        for i, r in enumerate(refs):
            wf[str(40 + i)] = {"class_type": "LoadImage", "inputs": {"image": r}}
            wf["6"]["inputs"][f"ref_images.ref_image_{i}"] = [str(40 + i), 0]
        for i, v in enumerate(ref_videos):  # <Video 1>.. : camera path / motion / cut rhythm reference
            wf[str(50 + i)] = {"class_type": "LoadVideo", "inputs": {"file": v}}
            wf[str(60 + i)] = {"class_type": "GetVideoComponents", "inputs": {"video": [str(50 + i), 0]}}
            wf["6"]["inputs"][f"ref_videos.ref_video_{i}"] = [str(60 + i), 0]
    else:
        wf["6"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": {"clip": ["3", 0], "vae": ["4", 0], "prompt": prompt, "width": w, "height": h, "length": length}}
        if first:
            wf["20"] = {"class_type": "LoadImage", "inputs": {"image": first}}
            wf["6"]["inputs"]["first_frame"] = ["20", 0]
        if last:
            wf["21"] = {"class_type": "LoadImage", "inputs": {"image": last}}
            wf["6"]["inputs"]["last_frame"] = ["21", 0]
    return wf


@app.cls(image=image, gpu="L40S", volumes={"/models": vol}, timeout=3600, scaledown_window=60)
class H3:
    @modal.enter()
    def start(self):
        open(f"{COMFY}/extra.yaml", "w").write(EXTRA)
        self.log = open("/tmp/comfy.log", "w")
        self.proc = subprocess.Popen(["python", "main.py", "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch",
                                      "--extra-model-paths-config", f"{COMFY}/extra.yaml"], cwd=COMFY, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(300):
            try: urllib.request.urlopen("http://127.0.0.1:8188/system_stats", timeout=2); return
            except Exception: time.sleep(1)
        raise RuntimeError("ComfyUI did not start: " + open("/tmp/comfy.log").read()[-1500:])

    @modal.method()
    def generate(self, prompt: str, w: int = 1344, h: int = 768, length: int = 124, seed: int = 7, steps: int = 8, turbo: bool = True,
                 first_png: bytes = b"", last_png: bytes = b"", unet: str = UNET,
                 control_mp4: bytes = b"", cn_strength: float = 0.7, cn_end: float = 0.6, ref_pngs: list = None, ref_mp4s: list = None) -> dict:
        t0 = time.time(); jid = uuid.uuid4().hex[:8]
        first = last = ""
        if first_png: first = f"first_{jid}.png"; open(f"{COMFY}/input/{first}", "wb").write(first_png)
        if last_png: last = f"last_{jid}.png"; open(f"{COMFY}/input/{last}", "wb").write(last_png)
        control = ""; refs = []
        if control_mp4: control = f"ctl_{jid}.mp4"; open(f"{COMFY}/input/{control}", "wb").write(control_mp4)
        for i, b in enumerate(ref_pngs or []):
            refs.append(f"ref_{jid}_{i}.png"); open(f"{COMFY}/input/{refs[-1]}", "wb").write(b)
        rvids = []
        for i, b in enumerate(ref_mp4s or []):
            rvids.append(f"rv_{jid}_{i}.mp4"); open(f"{COMFY}/input/{rvids[-1]}", "wb").write(b)
        if refs or rvids:
            c = sorted(glob.glob("/models/diffusion_models/*ref2va*"), key=lambda p: (("pruned" in p) != bool(control), p))  # with ControlNet: pruned first
            if not c: raise RuntimeError("ref2va model not in the volume - run download first")
            unet = os.path.basename(c[0])
        wf = workflow(prompt, w, h, length, seed, steps, turbo, first, last, "job/" + jid, unet, control, cn_strength, cn_end, refs, rvids)
        req = urllib.request.Request("http://127.0.0.1:8188/prompt", data=json.dumps({"prompt": wf}).encode(), headers={"Content-Type": "application/json"})
        try:
            pid = json.load(urllib.request.urlopen(req))["prompt_id"]
        except urllib.error.HTTPError as e:
            raise RuntimeError("ComfyUI rejected the workflow: " + e.read().decode()[-1500:])
        while True:
            hst = json.load(urllib.request.urlopen(f"http://127.0.0.1:8188/history/{pid}"))
            if pid in hst:
                st = hst[pid].get("status", {})
                if st.get("status_str") == "error":
                    msg = ""
                    for m in st.get("messages", []):
                        if m and m[0] == "execution_error":
                            d = m[1]; tb = d.get("traceback") or []
                            msg = f"node {d.get('node_id')} {d.get('node_type')}: {d.get('exception_type')}: {str(d.get('exception_message'))[:700]} | TB: {' '.join(tb[-4:])[-900:]}"
                    raise RuntimeError(msg or json.dumps(st)[:1500])
                if st.get("completed"): break
            if self.proc.poll() is not None: raise RuntimeError("ComfyUI crashed: " + open("/tmp/comfy.log").read()[-1500:])
            time.sleep(1)
        gen = time.time() - t0
        outs = sorted(glob.glob(f"{COMFY}/output/job/{jid}_*"))
        vid = [f for f in outs if f.endswith((".mp4", ".webm", ".mkv"))]
        if not vid: raise RuntimeError("no video in output: " + str(outs))
        lastp = f"/tmp/{jid}_last.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.2", "-i", vid[0], "-update", "1", "-frames:v", "1", lastp])
        tail = open("/tmp/comfy.log").read()[-1200:]
        return {"mp4": open(vid[0], "rb").read(), "last_png": open(lastp, "rb").read() if os.path.exists(lastp) else b"",
                "gen_s": round(gen, 1), "log_tail": tail, "unet": unet}
