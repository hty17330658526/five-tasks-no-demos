"""Headless contact and pose tests on the live MuJoCo state."""

import argparse
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import mujoco as mj
import numpy as np

if __package__:
    from .env import DT, TASKS, start
else:
    from env import DT, TASKS, start

HERE = Path(__file__).parent
HOLD = 175  # consecutive 2 ms timesteps
NORM = np.linalg.norm


def trial(args):
    task, seed, word = args
    m, d, agent = start(task, seed, word)
    n = len(agent.g)
    p = d.xpos[19 : 19 + n]
    R = d.xmat[19 : 19 + n]
    q, v = d.qpos.view(), d.qvel.view()
    for observation in (q, v, p, R):
        observation.flags.writeable = False
    initial = p.copy()
    goal = np.array(agent.g)
    cube = task == TASKS[4]
    marker = task == TASKS[2]
    blocks = task.startswith("jepa")
    if cube:
        # A solved face has both of its transverse axes aligned with the core.
        def offset():
            rot = R[0].reshape(3, 3).T @ d.xmat[20].reshape(3, 3)
            return math.atan2(rot[2, 1], rot[1, 1])
        start_offset = offset()
    if marker:
        floor = m.geom("floor").id
        caps = [m.geom(f"cap{i}").id for i in range(n)]
        insertion = [None] * n
    perturb = task == TASKS[1]
    result = {"seed": seed, "passed": False}
    contacts = np.zeros(n, dtype=int)
    maxlift = np.zeros(n)
    stable = 0
    turn_steps = 0
    recovered = False
    triggered = False
    drift = 0
    rng = np.random.default_rng(seed + 107)
    placed = bool(rng.integers(2))
    # Randomize the part of the episode as well as impulse direction and strength.
    approach = int(rng.integers(int(placed), n)) if perturb else 0
    target = int(rng.integers(approach)) if placed and perturb else approach
    delay = int(rng.integers(80, 240))
    kicked_at = None
    clearance = math.inf
    peak_speed = 0
    slip = 0
    push = np.array([rng.uniform(-0.012, 0.012), (-1 if placed else 1) * rng.uniform(0.183, 0.199)])
    pads = {m.geom(name).id: k for k, name in enumerate(("L7", "L8", "R7", "R8"))}
    bodies = m.geom_bodyid
    finger = np.full(m.ngeom, 0, dtype=int)
    for k, j in pads.items():
        finger[k] = 1 << j
    # Build a small lookup for the contact log at each tick.
    events = {}
    for a in range(m.ngeom):
        for b in range(m.ngeom):
            ra, rb = bodies[a], bodies[b]
            if 10 <= ra <= 18 and 1 <= rb <= 9 or 10 <= rb <= 18 and 1 <= ra <= 9:
                events[a, b] = "arm collision"
            if marker and 1 <= ra <= 18 and rb == 21:
                events[a, b] = events[b, a] = "arm touched cup"
            if task == TASKS[3] and 1 <= ra <= 18 and rb == 20:
                events[a, b] = events[b, a] = "arm touched case"
            if ra > rb:
                continue
            if 1 <= ra <= 18 and 19 <= rb < 19 + n + cube:
                events[a, b] = events[b, a] = (int(rb - 19), int(finger[a]))

    def fail(reason):
        result.update(reason=reason, seconds=round(d.time, 3))
        return result

    for k in range(5000 + 3600 * n):
        if perturb:
            if kicked_at is None and agent.phase == "approach" and agent.i == approach:
                delay -= 1
                if delay == 0:
                    before = p[target].copy()
                    if placed and NORM(before - goal[target, :3]) > 0.006:
                        return fail("push target not placed")
                    d.xfrc_applied[19 + target, :2] = push * m.body_mass[19 + target] / 0.019
                    triggered = True
                    kicked_at = k
            if kicked_at is not None:
                if k == kicked_at + 55:
                    d.xfrc_applied[19 + target, :2] = 0
                if k == kicked_at + 180:
                    result["push_mm"] = round(float(NORM(p[target, :2] - before[:2]) * 1000), 2)
                    result["push_target"] = "placed" if placed else "active"
                    result["push_index"] = target
                    result["push_step"] = kicked_at
                    contacts[target] = 0
                    maxlift[target] = 0
        d.ctrl[:] = agent.step(q, v, p, R)
        if not np.isfinite(d.ctrl).all():
            return fail("non-finite command")
        mj.mj_step(m, d)
        if d.warning.number.any():
            return fail("solver warning")
        if not (
            np.isfinite(d.qpos).all()
            and np.isfinite(d.qvel).all()
            and np.isfinite(d.qacc).all()
            and np.isfinite(d.xpos).all()
            and np.isfinite(d.xmat).all()
            and math.isfinite(d.time)
        ):
            return fail("non-finite state")
        if agent.phase == "recover":
            recovered = True
        mask = [0] * (n + cube)
        touching = False
        for ci, pair in enumerate(d.contact.geom.tolist()):
            event = events.get(tuple(pair))
            if isinstance(event, str):
                return fail(event)
            if event:
                touching = True
                i, f = event
                # Elliptic contact cones put the normal force in the first row.
                addr = d.contact.efc_address[ci]
                if addr >= 0 and d.efc_force[addr] > 0.002:
                    mask[i] |= f
        if cube:
            if mask == [3, 12] and agent.phase == "turn":
                turn_steps += 1
                if NORM(p[0] - initial[0]) > 0.004 or R[0, 8] < 0.995:
                    return fail("unstable base")
        else:
            for i, bits in enumerate(mask):
                if bits in (3, 12):
                    contacts[i] += 1
                    maxlift[i] = max(maxlift[i], p[i, 2] - initial[i, 2])
        if marker:
            for i, bits in enumerate(mask):
                if bits and bits & (12 if i == 0 else 3):
                    return fail("wrong arm on marker")
                if not bits and insertion[i] is None and R[i, 6] > 0.995 and NORM(p[i] - goal[i]) < 0.005:
                    insertion[i] = k
        if agent.phase != "done":
            continue
        if touching or min(d.qpos[6], -d.qpos[7], d.qpos[14], -d.qpos[15]) < 0.033:
            return fail("not released")
        if marker:
            pairs = {frozenset(pair) for pair in d.contact.geom.tolist()}
            if any(frozenset((cap, floor)) not in pairs for cap in caps):
                return fail("marker off cup floor")
        tips = d.xpos[[8, 9, 17, 18]]
        clearance = min(clearance, float(NORM(tips[:, None] - p, axis=2).min()))
        if clearance < 0.065:
            return fail("not retracted")
        if stable == 0:
            rest = d.qpos[16:].copy()
            settled = p.copy()
        drift = max(drift, float(np.max(abs(d.qpos[16:] - rest))))
        slip = max(slip, float(NORM(p - settled, axis=1).max()))
        peak_speed = max(peak_speed, float(np.max(abs(d.qvel[16:]))))
        if drift > 0.0015 or peak_speed > 0.04:
            return fail("not settled")
        stable += 1
        if stable >= HOLD:
            break
    else:
        return fail("timeout")

    error = float(NORM(p - goal[:, :3], axis=1).max())
    result.update(
        seconds=round(d.time, 3),
        max_error_mm=round(1000 * error, 3),
        clearance_mm=round(1000 * clearance, 2),
        drift_mm=round(1000 * slip, 6),
    )
    if cube:
        angle = d.qpos[-1] - m.qpos0[-1]
        result.update(degrees=round(math.degrees(angle), 3), dual_steps=turn_steps,
                      initial_deg=round(math.degrees(start_offset), 3),
                      remaining_deg=round(abs(math.degrees(offset())), 3))
        if abs(start_offset + math.pi / 2) > 1e-5 or abs(offset()) > math.radians(1):
            return fail("right layer not restored")
        if not (
            math.pi / 2 <= angle < 1.68 and turn_steps >= 540 and error < 0.004 and R[0, 8] > 0.995
        ):
            return fail("face turn or bimanual grip")
    else:
        result.update(
            min_lift_mm=round(float(maxlift.min()) * 1000, 2), min_grip_steps=int(contacts.min())
        )
        if contacts.min() < 200 or maxlift.min() < 0.05:
            return fail("missing two-finger lift")
        if blocks:
            result["yaw_error_deg"] = round(
                float(np.degrees(np.abs(np.arctan2(R[:, 3], R[:, 0]))).max()), 4
            )
            if error > 0.006 or min(R[:, 0]) < 0.998 or min(R[:, 8]) < 0.998:
                return fail("letter pose")
            if perturb and (
                not triggered or result.get("push_mm", 0) < 25 or not (placed or recovered)
            ):
                return fail("missing disturbance or recovery")
        elif task == TASKS[2]:
            if min(R[:, 6]) < 0.995 or error > 0.005 or max(abs(p[:, 2] - 0.066)) > 0.001:
                return fail("marker not upright in cup")
            if None in insertion or insertion[0] >= insertion[1]:
                return fail("missing sequential insertion")
            result.update(insertion_steps=insertion, upright=n)
        else:
            yaw = math.atan2(-R[0, 1], R[0, 4])
            bottom = {m.geom("contact").id, m.geom("liner").id}
            if not any(set(pair) == bottom for pair in d.contact.geom.tolist()):
                return fail("stem not touching well floor")
            result["tilt_deg"] = round(math.degrees(math.acos(min(1, R[0, 6]))), 4)
            result["yaw_error_deg"] = round(math.degrees(abs(goal[0, 3] - yaw)), 4)
            if (
                error > 0.004
                or R[0, 6] < 0.998
                or abs(goal[0, 3] - yaw) > 0.06
                or abs(p[0, 2] - goal[0, 2]) > 0.001
            ):
                return fail("earbud not seated")
    result["passed"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=100)
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    parser.add_argument("--task", choices=TASKS)
    parser.add_argument("--word", default="JEPA")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("positive --trials required")
    if not (args.word.isascii() and args.word.isalpha() and 2 <= len(args.word) <= 6):
        parser.error("--word must be 2 to 6 letters, A-Z")
    if args.jobs < 1 or args.seed < 0:
        parser.error("use positive --jobs and nonnegative --seed")
    results = {
        "mujoco": mj.__version__,
        "numpy": np.__version__,
        "trials": args.trials,
        "word": args.word.upper(),
        "policy_bytes": (HERE / "policy.py").stat().st_size,
        "timestep": DT,
        "settle_seconds": round(HOLD * DT, 3),
        "tasks": {},
    }
    with ProcessPoolExecutor(args.jobs) as pool:
        for name in [args.task] if args.task else TASKS:
            cases = [(name, s, args.word) for s in range(args.seed, args.seed + args.trials)]
            records = list(pool.map(trial, cases))
            good = sum(r["passed"] for r in records)
            warnings = sum(r.get("reason") == "solver warning" for r in records)
            results["tasks"][name] = {
                "passed": good,
                "rate": good / args.trials,
                "warnings": warnings,
                "runs": records,
            }
            print(f"{name:17s} {good}/{args.trials}  warnings={warnings}", flush=True)
            for record in records:
                if not record["passed"]:
                    print(record, flush=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Policy {results['policy_bytes']} bytes | {args.output}")
    return int(any(t["rate"] < 0.99 for t in results["tasks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
