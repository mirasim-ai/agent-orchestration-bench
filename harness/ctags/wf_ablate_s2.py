# Antigravity CLI dynamic workflow (run_workflow):
# Runs S2 (n_fresh1B: 1 serial agent, Lead SOP + 20-min fresh context slices, 60 min wall clock)
# AND concurrently takes synchronized 10-min snapshots for BOTH n_fresh1B (S2) and n_sub1B (S1)!
import asyncio
import json
import os
import subprocess
import time
from pathlib import Path

R = Path(os.environ["BENCH_ROOT"])  # absolute path of this repository
CT_EXEC = str(R / "harness/ctags/ct-exec.sh")
S = str(R / "harness/ctags/host.sh")

TASK = "B"
NAME = str(args.get("name", "n_fresh1B"))
EXTRA_SNAP_ARM = str(args.get("extra_snap_arm", "n_sub1B"))
TOTAL_MIN = float(args.get("total_min", 60.0))
SNAP_MIN = float(args.get("snap_min", 10.0))
SESSION_CAP_MIN = float(args.get("session_cap_min", 20.0))
SESSION_BUF_MIN = float(args.get("session_buf_min", 2.0))

WALL_MS = TOTAL_MIN * 60_000.0
OUT_DIR = R / "out" / NAME
OUT_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = OUT_DIR / "wf_state.json"

if STATE_FILE.exists():
    state = json.loads(STATE_FILE.read_text())
else:
    state = {
        "task": TASK,
        "n": 1,
        "total_hours": TOTAL_MIN / 60.0,
        "name": NAME,
        "model": "gemini-neon-xhigh",
        "arm_type": "S2_solo_sop_fresh20m",
        "session_cap_min": SESSION_CAP_MIN,
        "used_ms": 0.0,
        "sessions": [],
    }

PROMPTS = json.loads((R / "prompts/s2.json").read_text())

def box(cmd: str) -> str:
    r = subprocess.run([S, cmd], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError(f"box failed ({r.returncode}): {r.stderr[:400]} {r.stdout[:400]}")
    return r.stdout

def save_state(now_used_ms: float):
    state["used_ms"] = now_used_ms
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    tmp.replace(STATE_FILE)

up_out = box(f"bash ~/exp/up.sh {TASK} {NAME} 1")
log(f"[{NAME}] up.sh ok, containers={up_out.strip()}")

t0 = time.time() * 1000.0
used0 = float(state["used_ms"])
end_target_ms = t0 + (WALL_MS - used0)

def used_ms() -> float:
    return used0 + (time.time() * 1000.0 - t0)

async def take_snap(label: str = ""):
    sec = max(1, round(used_ms() / 1000.0))
    arms = [NAME] + ([EXTRA_SNAP_ARM] if EXTRA_SNAP_ARM else [])
    for arm in arms:
        try:
            await asyncio.to_thread(box, f"bash ~/exp/snap.sh {TASK} {arm} {sec}")
            log(f"[{arm}] snapshot {sec:06d}s {label}")
        except Exception as e:
            log(f"[{arm}] snapshot err: {e}")
    save_state(used_ms())

stop_snaps = asyncio.Event()

async def snap_loop():
    while not stop_snaps.is_set():
        try:
            await asyncio.wait_for(stop_snaps.wait(), timeout=SNAP_MIN * 60.0)
        except asyncio.TimeoutError:
            await take_snap("periodic")

async def run_one_session(k: int):
    now = time.time() * 1000.0
    hard_stop = min(now + SESSION_CAP_MIN * 60_000.0, end_target_ms)
    hard_sec = max(60.0, (hard_stop - now) / 1000.0)
    buf_ms = SESSION_BUF_MIN * 60_000.0
    soft_stop = max(now + 30_000.0, hard_stop - buf_ms)
    left_min = max(1, round((WALL_MS - used_ms()) / 60_000.0))
    sess_min = max(1, round((soft_stop - now) / 60_000.0))
    container = f"{NAME}-1"
    prompt = "\n\n".join([PROMPTS["B"], PROMPTS["s2_common"], PROMPTS["s2_role"]])
    prompt = (
        prompt.replace("{CT_EXEC}", CT_EXEC)
        .replace("{HOST_HOME}", str(Path.home()))
        .replace("{CONTAINER}", container)
        .replace("{LEFT}", str(left_min))
        .replace("{SESSION}", str(sess_min))
        .replace("{K}", str(k))
        .replace("{BOX_END}", str(int(soft_stop)))
    )

    b_ms = time.time() * 1000.0
    worker_handle = None
    status = "ok"
    summary = ""
    toks = {}

    async def body(scope):
        nonlocal worker_handle
        worker_handle = agent(
            prompt=prompt,
            schema={"type": "string"},
            role=f"{NAME} s2-{k}",
            type_name="lab_worker",
            model="inherit",
        )
        res = await worker_handle
        return res, tokens_used(scope)

    try:
        res, toks = await with_budget(body, max_seconds=hard_sec)
        summary = str(res)[:800]
    except BudgetExceeded:
        status = "timeout"
        summary = "session time budget reached"
    except Exception as e:
        status = "error"
        summary = f"error: {str(e)[:600]}"

    e_ms = time.time() * 1000.0
    cid = worker_handle.conversation_id if worker_handle is not None else None
    if not toks and worker_handle is not None:
        try:
            toks = tokens_used(worker_handle)
        except Exception:
            toks = {}

    rec = {
        "slot": 1,
        "k": k,
        "cid": cid,
        "b": int(b_ms),
        "e": int(e_ms),
        "wall_s": round((e_ms - b_ms) / 1000.0, 1),
        "status": status,
        "tokens": toks,
        "summary": summary,
    }
    state["sessions"].append(rec)
    save_state(used_ms())
    log(f"[{NAME}] s2-{k} {status} {rec['wall_s']}s cid={cid} tok={toks.get('total_tokens', '?')}")
    return rec

phase(f"Run {NAME} (S2: Solo + SOP + {SESSION_CAP_MIN:.0f}m fresh slices, {TOTAL_MIN:.0f}m total)")
snap_task = asyncio.create_task(snap_loop())
try:
    k = len(state["sessions"])
    short_fails = 0
    while (end_target_ms - time.time() * 1000.0) > 2.5 * 60_000.0:
        k += 1
        rec = await run_one_session(k)
        if rec["wall_s"] < 45 and rec["status"] == "error":
            short_fails += 1
            if short_fails >= 4:
                log(f"[{NAME}] aborted after 4 short errors")
                break
            await asyncio.sleep(15 * short_fails)
        else:
            short_fails = 0
finally:
    stop_snaps.set()
    try:
        await snap_task
    except Exception:
        pass

await take_snap("final")
wf_tok = tokens_used()
state["last_wf_tokens"] = wf_tok
save_state(used_ms())
summary_line = (
    f"{NAME}: used={used_ms()/60_000:.1f}m/{TOTAL_MIN:.0f}m "
    f"sessions={len(state['sessions'])} wf_tokens={wf_tok} status=COMPLETE"
)
log(summary_line)
print(summary_line)
