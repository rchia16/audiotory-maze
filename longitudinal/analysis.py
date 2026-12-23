"""Descriptive and inferential summaries kept separate from acquisition."""

from collections import Counter, defaultdict
from itertools import product

import numpy as np

from .score import contrasts, difference, mean, shortcut

STAGES = ("early", "late")
CELLS = list(product(STAGES, ("FLEX0", "FLEX2"), "RH"))


def eligible(row):
    return (
        row["task"] == "segment"
        and row["first_exposure"]
        and row["outcome"] in ("goal", "timeout", "noncompletion")
        and row["timing_quality"] != "failed"
    )


def cell(row):
    return row["stage"], row["probe_id"], row["resource_role"]


def rates(rows, probe="FLEX2"):
    groups = defaultdict(list)
    families = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if (
            eligible(r)
            and r["template"] == probe
            and r["resource_role"] in ("R", "H")
        ):
            groups[cell(r)].append(int(r["outcome"] == "goal"))
            families[cell(r)][r.get("family")].append(
                int(r["outcome"] == "goal")
            )
    return {
        k: mean(mean(v) for v in group.values())
        for k, group in families.items()
    }, {
        "/".join(k): dict(successes=sum(v), n=len(v), probability=mean(v))
        for k, v in groups.items()
    }


def memory(rows, stage, level):
    group = [
        r
        for r in rows
        if r["stage"] == stage
        and r["first_exposure"]
        and r["outcome"] in ("goal", "timeout", "presented")
        and r["timing_quality"] != "failed"
        and "by_position" in r
    ]
    result = {}
    for task in ("MEM", "DUAL"):
        data = [r for r in group if r["human_load"] == task + "_" + level]
        result[task] = dict(
            n=len(data),
            omissions=sum(r["omissions"] for r in data),
            accuracy=mean(r["position_accuracy"] for r in data),
            exact=mean(r["exact_list"] for r in data),
            positions=[mean(x) for x in zip(*(r["by_position"] for r in data))],
        )
    for measure in ("accuracy", "exact"):
        delta = difference(result["MEM"][measure], result["DUAL"][measure])
        result[measure + "_cost_pp"] = None if delta is None else 100 * delta
    return result


def summarize(rows, s):
    p, counts = rates(rows)
    main = contrasts(p)
    recall = {
        f"{t}/{level}": memory(rows, t, level)
        for t, level in product(STAGES, ("HIGH", "LOW"))
    }
    flags = []
    if any(not r.get("qc_pass", True) for r in rows):
        flags.append("acquisition review required")
    if any(r.get("timing_quality") == "scheduler_gap" for r in rows):
        flags.append("scheduler gap")
    for role in ("R", "H"):
        speed = [
            mean(
                r["completion_s"]
                for r in rows
                if eligible(r)
                and cell(r) == (stage, "FLEX0", role)
                and r["template"] == "FLEX2"
                and r["outcome"] == "goal"
                and "completion_s" in r
            )
            for stage in STAGES
        ]
        if None not in speed and speed[1] > speed[0]:
            flags.append(f"slower successful {role} trials")
    if any(c not in p for c in CELLS):
        flags.append("incomplete primary cells")
    else:
        for probe, role in (("FLEX0", "R"), ("FLEX0", "H"), ("FLEX2", "H")):
            if p["late", probe, role] < p["early", probe, role]:
                flags.append(f"{probe} {role} declined")
        if min(p[c] for c in CELLS) < s["minimum_success"]:
            flags.append("low absolute success")
        if max(p[c] for c in CELLS) >= s["ceiling"]:
            flags.append("possible ceiling")
    for t in STAGES:
        check = recall[t + "/HIGH"]
        cost = check["accuracy_cost_pp"]
        if cost is None or cost > s["max_recall_decline_pp"]:
            flags.append(t + " recall missing or impaired")
        elif check["DUAL"]["accuracy"] < s["minimum_success"]:
            flags.append(t + " recall floor")
        elif check["DUAL"]["accuracy"] >= s["ceiling"]:
            flags.append(t + " recall ceiling")
    other = {}
    for i in range(1, 9):
        probe = f"FLEX{i}"
        prob, raw = rates(rows, probe)
        projected = {
            (t, "FLEX2" if c == probe else c, b): v
            for (t, c, b), v in prob.items()
        }
        other[probe] = dict(cells=raw, contrasts=contrasts(projected))
    choices = {}
    for stage, role in product(STAGES, "RH"):
        group = [
            r
            for r in rows
            if r["stage"] == stage
            and r["resource_role"] == role
            and r["first_exposure"]
        ]
        values = shortcut(group)
        values["spontaneous_switch"] = mean(
            r["switched"]
            for r in group
            if r["probe_id"] == "FLEX0" and r.get("switched") is not None
        )
        choices[stage + "/" + role] = values
    return dict(
        cells=counts,
        primary_pp=main,
        memory=recall,
        probes=other,
        shortcuts=choices,
        interpretation_flags=flags,
        interpretation="inconclusive without confirmatory checks",
    )


def holm(p_values):
    a, b = sorted(p_values, key=p_values.get)
    first = min(1.0, 2 * p_values[a])
    return {a: first, b: max(first, p_values[b])}


def model(rows, s):
    """Optional trial-level logistic mixed model. Require crossed replication."""
    data = [
        r
        for r in rows
        if eligible(r) and r["template"] == "FLEX2" and cell(r) in CELLS
    ]
    people = sorted({r["participant"] for r in data})
    families = sorted({r["family"] for r in data})
    if len(people) < 2 or len(families) < 2:
        return dict(
            unavailable="Need replicated participants and layout families"
        )
    if any(
        len({r["success"] for r in data if cell(r) == c}) < 2 for c in CELLS
    ):
        return dict(unavailable="Empty or separated cell")
    try:
        import pandas as pd
        from scipy.special import expit
        from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM
    except ImportError:
        return dict(unavailable="Install statsmodels and pandas for mixed fits")
    frame = pd.DataFrame(
        [
            dict(
                y=int(r["success"]),
                person=r["participant"],
                family=r["family"],
                late=int(t == "late"),
                high=int(b == "H"),
                changed=int(c == "FLEX2"),
                order=r["delivered_order"],
            )
            for r in data
            for t, c, b in [cell(r)]
        ]
    )
    frame.order = (frame.order - frame.order.mean()) / max(
        frame.order.std(), 1.0
    )
    effects = dict(person="0+C(person)", family="0+C(family)")
    if frame.groupby("person").size().min() > 8:
        effects.update(slope="0+C(person):late", load="0+C(person):high")
    fit = BinomialBayesMixedGLM.from_formula(
        "y ~ late*high*changed + order", effects, frame, vcp_p=0.5
    )
    state = np.random.get_state()
    try:
        np.random.seed(s["seed"])
        result = fit.fit_vb()
    finally:
        np.random.set_state(state)
    if not result.optim_retvals.success:
        return dict(unavailable="Mixed model failed to converge")
    # Cross all observed people and layouts at mean order. Retain slopes.
    import patsy

    design = pd.DataFrame(
        [
            dict(
                person=p,
                family=f,
                order=0.0,
                late=int(t == "late"),
                high=int(b == "H"),
                changed=int(c == "FLEX2"),
            )
            for (t, c, b), p, f in product(CELLS, people, families)
        ]
    )
    fixed = patsy.dmatrix("late*high*changed + order", design)
    random = np.column_stack(
        [patsy.dmatrix(form, design) for form in effects.values()]
    )
    pred = expit(fixed @ result.fe_mean + random @ result.vc_mean)
    probs = dict(zip(CELLS, pred.reshape(len(CELLS), -1).mean(axis=1)))
    return dict(
        method="variational logistic mixed model, equal crossed weights",
        effects=effects,
        probabilities={"/".join(k): float(v) for k, v in probs.items()},
        contrasts=contrasts(probs),
    )


def uncertainty(rows, s):
    """Two-way cluster resampling for empirical, template-balanced effects."""
    data = [
        r
        for r in rows
        if eligible(r) and r["template"] == "FLEX2" and cell(r) in CELLS
    ]
    people = sorted({r["participant"] for r in data})
    layouts = sorted({r["family"] for r in data})
    if len(people) < 2 or len(layouts) < 2:
        return dict(unavailable="No independent replication on both axes")
    rng = np.random.default_rng(s["seed"])
    samples = defaultdict(list)
    for _ in range(s["bootstrap_reps"]):
        a = Counter(rng.choice(people, len(people)))
        b = Counter(rng.choice(layouts, len(layouts)))
        counts = defaultdict(Counter)
        for r in data:
            key = cell(r), r["family"]
            counts[key]["n"] += a[r["participant"]]
            counts[key]["y"] += a[r["participant"]] * int(r["success"])
        probabilities = {}
        for c in CELLS:
            if all(counts[c, f]["n"] for f in b):
                probabilities[c] = mean(
                    counts[c, f]["y"] / counts[c, f]["n"] for f in b.elements()
                )
        if len(probabilities) == len(CELLS):
            result = contrasts(probabilities)
            for key in ("A", "F", "J"):
                samples[key].append(result[key])
    n = len(samples["A"])
    if n < 0.8 * s["bootstrap_reps"]:
        return dict(unavailable="Sparse resampled cells", complete=n)
    return dict(
        complete=n,
        intervals_pp={
            k: np.percentile(v, [2.5, 97.5]).tolist()
            for k, v in samples.items()
        },
        holm=holm(
            {
                k: (1 + sum(x <= 0 for x in samples[k])) / (1 + n)
                for k in ("A", "F")
            }
        ),
    )


def latency_curve(rows, mode):
    """Kaplan-Meier response curve relative to evidence, in seconds."""
    from itertools import groupby

    values = []
    for row in rows:
        evidence = row.get("first_informative_audio")
        if evidence is None or not eligible(row):
            continue
        if mode == "adaptation" and not row["correction_required"]:
            continue
        latency = row[mode + "_latency_s"]
        end = row["completion_s"] - evidence
        if end >= 0 and (latency is None or latency >= 0):
            values.append(
                (end if latency is None else latency, latency is not None)
            )
    at_risk = len(values)
    survival = 1.0
    curve = []
    for time, sample in groupby(sorted(values), key=lambda x: x[0]):
        observed = [observed for _, observed in sample]
        events = sum(observed)
        survival *= 1 - events / at_risk
        curve.append(
            dict(
                time_s=time,
                at_risk=at_risk,
                responses=events,
                censored=len(observed) - events,
                cumulative_response=1 - survival,
            )
        )
        at_risk -= len(observed)
    return curve
