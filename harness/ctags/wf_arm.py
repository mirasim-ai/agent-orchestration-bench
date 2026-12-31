# Antigravity CLI dynamic workflow (run_workflow): runs one Round 3 arm (task A or B, N agents, H total agent-hours).
# `args`, `agent`, `parallel`, `with_budget`, `tokens_used`, `phase` and `log` are provided by the workflow runtime.
# Args: {"task": "B", "n": 8, "total_hours": 8.0, "name": "n_team8B", "slice_min": 65, "snap_min": 10}
import asyncio
import json
import os
import subprocess
import time
from pathlib import Path

R = Path(os.environ["BENCH_ROOT"])  # absolute path of this repository
CT_EXEC = str(R / "harness/ctags/ct-exec.sh")
S = str(R / "harness/ctags/host.sh")

TASK = str(args["task"])          # "A" or "B"
N = int(args["n"])                # 1, 4, or 8
TOTAL_HOURS = float(args["total_hours"])
NAME = str(args["name"])
SLICE_MIN = float(args.get("slice_min", 65))
SNAP_MIN = float(args.get("snap_min", 10))
SESSION_CAP_MIN = float(args.get("session_cap_min", 55))
TREES = str(args.get("trees", "trees"))

WALL_MS = (TOTAL_HOURS / N) * 3600_000.0
OUT_DIR = R / "out" / NAME
OUT_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = OUT_DIR / "wf_state.json"

if STATE_FILE.exists():
    state = json.loads(STATE_FILE.read_text())
else:
    state = {
        "task": TASK,
        "n": N,
        "total_hours": TOTAL_HOURS,
        "name": NAME,
        "model": "gemini-neon",
        "used_ms": 0.0,
        "sessions": [],
    }

PROMPTS = json.loads((R / "prompts/round3.json").read_text())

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

# Ensure containers and the shared repo exist on the Docker host
up_out = box(f"TREES={TREES} bash ~/exp/up.sh {TASK} {NAME} {N}")
log(f"[{NAME}] up.sh ok, containers={up_out.strip()}")

t0 = time.time() * 1000.0
used0 = float(state["used_ms"])
slice_end = t0 + SLICE_MIN * 60_000.0

def used_ms() -> float:
    return used0 + (time.time() * 1000.0 - t0)

def target_end() -> float:
    return min(t0 + (WALL_MS - used0), slice_end)

async def take_snap(label: str = ""):
    sec = max(1, round(used_ms() / 1000.0))
    try:
        await asyncio.to_thread(box, f"bash ~/exp/snap.sh {TASK} {NAME} {sec}")
        save_state(used_ms())
        log(f"[{NAME}] snapshot {sec:06d}s {label}")
    except Exception as e:
        log(f"[{NAME}] snapshot err: {e}")

stop_snaps = asyncio.Event()

async def snap_loop():
    while not stop_snaps.is_set():
        try:
            await asyncio.wait_for(stop_snaps.wait(), timeout=SNAP_MIN * 60.0)
        except asyncio.TimeoutError:
            await take_snap("periodic")

async def run_one_session(slot_i: int, k: int):
    now = time.time() * 1000.0
    end_ms = target_end()
    hard_stop = min(now + SESSION_CAP_MIN * 60_000.0, end_ms)
    hard_sec = max(60.0, (hard_stop - now) / 1000.0)
    buf_ms = (2 * 60_000.0) if hard_sec < 1200 else (4 * 60_000.0)
    soft_stop = max(now + 30_000.0, hard_stop - buf_ms)
    left_min = max(1, round((WALL_MS - used_ms()) / 60_000.0))
    sess_min = max(1, round((soft_stop - now) / 60_000.0))
    container = f"{NAME}-{slot_i}"
    role_text = PROMPTS["solo"] if N == 1 else (PROMPTS["lead"] if slot_i == 1 else PROMPTS["worker"])
    prompt = "\n\n".join([PROMPTS[TASK], PROMPTS["common"], role_text])
    prompt = (
        prompt.replace("{CT_EXEC}", CT_EXEC)
        .replace("{HOST_HOME}", str(Path.home()))
        .replace("{N}", str(N))
        .replace("{ME}", f"成员{slot_i}")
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
            role=f"{NAME} w{slot_i}-{k}",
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
        "slot": slot_i,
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
    log(f"[{NAME}] w{slot_i}-{k} {status} {rec['wall_s']}s cid={cid} tok={toks.get('total_tokens', '?')}")
    return rec

async def run_slot(slot_i: int):
    # Count existing sessions for this slot
    k = sum(1 for s in state["sessions"] if s["slot"] == slot_i)
    short_fails = 0
    while (target_end() - time.time() * 1000.0) > 3 * 60_000.0:
        k += 1
        rec = await run_one_session(slot_i, k)
        if rec["wall_s"] < 45 and rec["status"] == "error":
            short_fails += 1
            if short_fails >= 4:
                log(f"[{NAME}] slot {slot_i} aborted after 4 short errors")
                break
            await asyncio.sleep(15 * short_fails)
        else:
            short_fails = 0
    return f"slot-{slot_i}:done({k})"

phase(f"Run {NAME} ({TASK}, N={N}, total={TOTAL_HOURS}h)")
snap_task = asyncio.create_task(snap_loop())
try:
    results = await parallel(list(range(1, N + 1)), lambda i: run_slot(i))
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
done_flag = (WALL_MS - used_ms()) < 4 * 60_000.0
summary_line = (
    f"{NAME}: used={used_ms()/3600_000:.2f}h/{WALL_MS/3600_000:.2f}h "
    f"sessions={len(state['sessions'])} wf_tokens={wf_tok} "
    f"status={'COMPLETE' if done_flag else 'SLICE_DONE_RESUMABLE'}"
)
log(summary_line)
print(summary_line)
