# Run one MiniMax H3 shot on Modal from this PC and keep a credit ledger (used by H3 Studio's Cloud mode).
# Ledger: cloud/usage.json  {"2026-12": {"usd": .., "jobs": [...]}}. Cost = wall seconds x (L40S + 4 cores + 16 GiB) rate,
# a safe over-estimate (it includes the cold start). New cloud jobs are blocked when the month's estimate reaches STOP_AT.
import json, os, threading, time
try:
    import truststore; truststore.inject_into_ssl()  # antivirus HTTPS scanning: use the Windows certificate store
except Exception:
    pass
import modal

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "usage.json")
FREE, WARN_AT, STOP_AT = 30.0, 25.0, 29.0
RATE = 0.000553 + 4 * 0.0000131 + 16 * 0.00000222  # $/s (L40S rate on modal.com/pricing, 8 Dec 2026)
_LOCK = threading.Lock()


def ledger():
    try: return json.load(open(LEDGER, encoding="utf-8"))
    except Exception: return {}


def month(): return time.strftime("%Y-%m")


def spent(): return ledger().get(month(), {}).get("usd", 0.0)


def status():
    s = spent(); m = ledger().get(month(), {})
    return {"month": month(), "spent": round(s, 2), "left": round(FREE - s, 2), "shots": len(m.get("jobs", [])), "warn": s >= WARN_AT, "blocked": s >= STOP_AT}


def _book(entry, cost):
    with _LOCK:
        L = ledger(); m = L.setdefault(month(), {"usd": 0.0, "jobs": []})
        m["usd"] = round(m["usd"] + cost, 4); m["jobs"].append(dict(entry, t=time.strftime("%Y-%m-%d %H:%M"), usd=round(cost, 4)))
        json.dump(L, open(LEDGER, "w", encoding="utf-8"), indent=1)
        return m["usd"]


def run(prompt, out, w=1344, h=768, length=124, seed=7, first="", control="", refs=(), steps=8, turbo=True):
    """first = start image path, control = edge video made from the petti video, refs = character sheet image paths."""
    if spent() >= STOP_AT: raise RuntimeError(f"Modal free credit almost used ({spent():.2f} of {FREE}). Cloud is off until next month.")
    kw = dict(prompt=prompt, w=w, h=h, length=length, seed=seed, steps=steps, turbo=turbo)
    if control:  # camera control on the cloud model works with the 8-step turbo LoRA (tested on Modal: about 4 min a shot)
        kw.update(control_mp4=open(control, "rb").read(), cn_strength=0.65, cn_end=0.55)
    if refs: kw["ref_pngs"] = [open(r, "rb").read() for r in refs]
    if first and not refs: kw["first_png"] = open(first, "rb").read()
    H3 = modal.Cls.from_name("h3-studio", "H3")
    t0 = time.time()
    try:
        r = H3().generate.remote(**kw)
    except Exception as e:
        wall = time.time() - t0; _book({"out": os.path.basename(out), "error": repr(e)[:200], "wall_s": round(wall, 1)}, wall * RATE); raise
    wall = time.time() - t0; cost = wall * RATE
    open(out, "wb").write(r["mp4"])
    total = _book({"out": os.path.basename(out), "w": w, "h": h, "frames": length, "wall_s": round(wall, 1), "gen_s": r["gen_s"]}, cost)
    return {"wall_s": round(wall, 1), "gen_s": r["gen_s"], "usd": round(cost, 4), "month_usd": total}
