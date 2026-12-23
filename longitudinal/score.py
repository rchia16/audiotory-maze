"""Offline behavioural scoring. All comparison times are trial-relative."""

from collections import Counter
from itertools import pairwise
from math import dist, fsum

from behaviour import wrap

from .geometry import crossing


def mean(values):
    values = list(values)
    return fsum(values) / len(values) if values else None


def difference(a, b):
    return None if a is None or b is None else round(a - b, 9)


def recall(digits, responses):
    ordered = list(responses[: len(digits)])
    ordered.extend([None] * (len(digits) - len(ordered)))
    correct = [int(a == b) for a, b in zip(digits, ordered)]
    return dict(
        responses=ordered,
        omissions=ordered.count(None),
        by_position=correct,
        position_accuracy=mean(correct),
        exact_list=int(all(correct)) if digits else None,
    )


def timing(answer, keys, window):
    valid = [(key, t) for key, t in keys if 0 <= t <= window]
    ok = bool(valid and valid[0][0] == answer)
    return dict(
        first_key=keys[0] if keys else None,
        responses=keys,
        premature=[p for p in keys if p[1] < 0],
        late=[p for p in keys if p[1] > window],
        missed=not valid,
        compliant=bool(valid),
        correct_on_time=ok,
        valid_correct=ok if valid else None,
    )


def contacts(samples, debounce):
    bouts = []
    last = None
    for t, _, blocked in samples:
        if blocked:
            if last is None or t - last > debounce:
                bouts.append([t, None])
            last = t
        elif last is not None and t - last >= debounce:
            bouts[-1][1] = t
            last = None
    if last is not None:
        bouts[-1][1] = samples[-1][0]
    return bouts


def movement(trial, samples, outcome, evidence, s):
    """Samples are (seconds, [x, y, heading_rad], blocked)."""
    g, rules = trial["geometry"], trial["scoring"]
    anchor = g["anchor_x_m"]
    changed = trial["probe_id"] not in (None, "FLEX0")
    if not changed:
        evidence = None
    stop = samples[-1][0]
    bouts = contacts(samples, s["debounce_s"])
    path = active = 0.0
    sign = rules.get("correction_sign", 0)
    landmark = correction = None
    choices, events = [], []
    turning = lateral = 0.0
    last_turn = 0
    backing = False
    paused = correcting = None
    for (t0, p, _), (t, q, blocked) in pairwise(samples):
        step = dist(p[:2], q[:2])
        path += step
        turn = wrap(q[2] - p[2])
        if step or turn or blocked:
            active += t - t0
            paused = None
        else:
            if paused is None:
                paused = t0
            if t0 - paused < s["pause_s"] <= t - paused:
                events.append((paused, "pauses"))
        if anchor is not None and landmark is None and p[0] < anchor <= q[0]:
            landmark = t0 + (t - t0) * (anchor - p[0]) / (q[0] - p[0])
        gate = crossing(g["gates"], p, q)
        if gate:
            x = next(a["x_m"] for a in g["gates"] if a["name"] == gate)
            time = (
                t
                if trial["dynamics"]["movement_mode"] == "discrete"
                else t0 + (t - t0) * (x - p[0]) / (q[0] - p[0])
            )
            choices.append((time, gate))
        if q[0] < p[0] - 1e-8 and not backing:
            events.append((t, "backtracks"))
        backing = q[0] < p[0] - 1e-8
        if turn:
            if turn * turning < 0:
                turning = 0.0
            turning += turn
            if abs(turning) >= s["scan_rad"]:
                events.append((t, "scans"))
                if turning * last_turn < 0:
                    events.append((t, "reversals"))
                last_turn, turning = turning, 0.0
        dy = sign * (q[1] - p[1])
        if dy > 1e-8 and correction is None and not choices:
            if correcting is None:
                correcting = t0
            lateral += dy
            discrete = trial["dynamics"]["movement_mode"] == "discrete"
            if lateral >= s["correction_m"] and (
                discrete or t - correcting >= s["sustain_s"]
            ):
                correction = t if discrete else correcting
        else:
            correcting, lateral = None, 0.0
    commit, branch = choices[0] if choices else (None, None)

    def counts(lo, hi):
        c = Counter(k for t, k in events if lo <= t < hi)
        return {k: c[k] for k in ("scans", "reversals", "pauses", "backtracks")}

    windows = {}
    if landmark is not None:
        w = s["event_window_s"]
        windows = dict(
            pre=counts(landmark - w, landmark),
            post=counts(landmark, landmark + w),
        )
    first = next(
        (
            t
            for t, k in events
            if k in ("scans", "reversals") and (commit is None or t < commit)
        ),
        None,
    )
    ratio = (
        (rules.get("optimal_path_m") or 0) / path
        if (outcome == "goal" and path and "optimal_path_m" in rules)
        else None
    )
    adapt = difference(correction, evidence)
    decision = difference(commit, evidence)
    contact = bouts[0][0] if bouts else None
    return dict(
        modality="audio",
        outcome=outcome,
        termination_reason=outcome,
        success=outcome == "goal",
        completion_s=stop,
        completion_censored=outcome != "goal",
        active_s=active,
        path_m=path,
        zero_distance=not path,
        collisions=len(bouts),
        collisions_per_m=len(bouts) / path if path else None,
        efficiency=ratio,
        impossible_ratio=ratio is not None and ratio > 1,
        layout_change=0.0,
        probe_anchor=landmark,
        first_informative_audio=evidence,
        first_informative_observation=evidence,
        absent_evidence=changed and evidence is None,
        first_exploration=first,
        first_correction=correction,
        correction_required=bool(sign),
        route_commitment=commit,
        contact_start=[a for a, b in bouts],
        contact_end=[b for a, b in bouts],
        contact_first=contact is not None
        and (
            (correction is None or contact < correction)
            if sign
            else (commit is None or contact < commit)
        ),
        anticipatory=any(t is not None and t < 0 for t in (adapt, decision)),
        adaptation_latency_s=adapt,
        decision_latency_s=decision,
        correction_censor_s=stop if sign and correction is None else None,
        decision_censor_s=stop if g["gates"] and commit is None else None,
        exploration=counts(0, commit if commit is not None else stop + 1),
        windows=windows,
        first_choice=branch,
        false_shortcut_acceptance=(
            branch == "new" if trial["probe_id"] == "FLEX8" and branch else None
        ),
        reversals=sum(a[1] != b[1] for a, b in pairwise(choices)),
        switched=(
            branch == "new"
            if branch and len(rules.get("path_costs_m", {})) >= 2
            else None
        ),
        useful_choice=(
            branch == rules["branch_utility"]
            if branch and rules.get("branch_utility")
            else None
        ),
    )


def contrasts(probabilities):
    """Keys (stage, probe, role), proportions in, percentage points out."""
    result = {}
    for stage in ("early", "late"):

        def value(c, b, stage=stage):
            p = probabilities.get((stage, f"FLEX{c}", b))
            if p is not None and not 0 <= p <= 1:
                raise ValueError("Probability outside [0,1]")
            return None if p is None else p * 100

        dr = {c: difference(value(c, "R"), value(c, "H")) for c in (0, 2)}
        df = {b: difference(value(0, b), value(2, b)) for b in "RH"}
        result[stage] = dict(D_R=dr, D_F=df, I=difference(dr[2], dr[0]))
    e, l = result.values()
    result.update(
        A=difference(e["D_R"][0], l["D_R"][0]),
        F=difference(e["D_F"]["H"], l["D_F"]["H"]),
        J=difference(l["I"], e["I"]),
    )
    return result


def shortcut(rows):
    out = {}
    for kind in ("FLEX7", "FLEX8"):
        group = [r for r in rows if r["probe_id"] == kind]
        n = len(group)
        choices = [
            r["first_choice"]
            for r in group
            if r.get("first_choice") in ("old", "new")
        ]
        new, missed = choices.count("new"), n - len(choices)
        out[kind] = dict(
            assigned=n,
            reached=sum(r.get("probe_anchor") is not None for r in group),
            committed=len(choices),
            missed=missed,
            new=new,
            reversals=sum(r.get("reversals", 0) for r in group),
            p=new / len(choices) if choices else None,
            lower=new / n if n else None,
            upper=(new + missed) / n if n else None,
        )
    a, b = out.values()
    for key, x, y in (
        ("F_S", "p", "p"),
        ("lower", "lower", "upper"),
        ("upper", "upper", "lower"),
    ):
        d = difference(a[x], b[y])
        out[key] = round(100 * d, 6) if d is not None else None
    return out
