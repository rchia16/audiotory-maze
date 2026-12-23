"""Device-free comparison and acquisition checks."""

from collections import Counter
from copy import deepcopy
from math import dist

import numpy as np
import pytest

from config import ROOT, digest, file_hash
from longitudinal.analysis import holm, summarize
from longitudinal.geometry import crossing, decision, utility
from longitudinal.plan import arm_for, configuration, manifest, visits
from longitudinal.replay import qc, replay
from longitudinal.score import contrasts, movement, recall, shortcut, timing
from longitudinal.session import create, journal, load, run, save_attempt
from longitudinal.stimuli import evidence_sample, stationary
from longitudinal.validate import check_plan
from maze import Maze, Pose
from study_config import read

EXPECTED = read(ROOT / "examples/longitudinal/expected.json")


@pytest.fixture(scope="module")
def cfg():
    return configuration()


@pytest.fixture(scope="module")
def early(cfg):
    return manifest(cfg, "early")


def test_protocol_contrasts():
    p = {
        (t, *c.split("/")): n / 100
        for t in ("early", "late")
        for c, n in zip(EXPECTED["cells"], EXPECTED[t])
    }
    result = contrasts(p)
    assert result["early"]["D_R"][0] == 30
    assert result["late"]["D_R"][0] == 10
    for key, value in EXPECTED["expected_pp"].items():
        if key.endswith("_I"):
            assert result[key[:-2]]["I"] == value
            df = result[key[:-2]]["D_F"]
            assert df["H"] - df["R"] == value
        else:
            assert result[key] == value
    assert contrasts({})["A"] is None
    with pytest.raises(ValueError):
        contrasts({("early", "FLEX0", "H"): 1.1})
    assert holm({"A": 0.01, "F": 0.03}) == {"A": 0.02, "F": 0.03}


@pytest.mark.parametrize(
    "a,b,points", [(8, 2, 60), (10, 10, 0), (0, 0, 0), (10, 0, 100)]
)
def test_shortcut(a, b, points):
    rows = [
        dict(probe_id=probe, first_choice="new" if i < n else "old")
        for probe, n in (("FLEX7", a), ("FLEX8", b))
        for i in range(10)
    ]
    assert shortcut(rows)["F_S"] == points
    rows.append(dict(probe_id="FLEX8"))
    result = shortcut(rows)
    assert result["FLEX8"]["missed"] == 1
    assert result["lower"] <= points <= result["upper"]
    assert shortcut([])["F_S"] is None


def test_schedule(cfg, early):
    original = file_hash(ROOT / "maps/mazes.json")
    check_plan(early)
    assert early == manifest(cfg, "early")
    assert early["study_hash"] == digest(cfg)
    seg = [t for t in early["trials"] if t["task"] == "segment"]
    assert Counter(t["human_load"] for t in seg) == {"NAV": 12, "DUAL_HIGH": 12}
    assert all(
        t["geometry"]["before"] == t["geometry"]["after"]
        for t in seg
        if t["probe_id"] == "FLEX0"
    )
    late = manifest(cfg, "late")
    check_plan(late)

    def surprises(plan):
        return {
            t["variant_id"]
            for t in plan["trials"]
            if t["probe_id"] not in ("FLEX0", None)
        }

    assert not surprises(early) & surprises(late)
    assert len([t for t in late["trials"] if t["task"] == "transfer"]) == 6
    training = manifest(cfg, "practice")
    assert all(
        t["split"] in ("train", "study_train") for t in training["trials"]
    )
    assert (
        len([v for v in visits(cfg["settings"]) if v.startswith("home")]) == 12
    )
    assert original == cfg["maps"] == file_hash(ROOT / "maps/mazes.json")
    assert {
        arm_for(dict(cfg["settings"], randomise_arm=True), i) for i in range(2)
    } == {"spatial", "comparison"}


def test_full_and_rotation(cfg, early):
    full = deepcopy(cfg)
    full["settings"]["design"] = "full"
    plan = manifest(full, "early", 1)
    check_plan(plan)
    assert Counter(
        t["human_load"] for t in plan["trials"] if t["task"] == "segment"
    ) == dict(NAV=16, DUAL_LOW=16, DUAL_HIGH=16)

    def sign(plan):
        return next(
            t["scoring"]["correction_sign"]
            for t in plan["trials"]
            if t["probe_id"] == "FLEX2" and t["resource_role"] == "R"
        )

    assert sign(plan) == -sign(early)


@pytest.mark.parametrize("mode", ["smooth", "discrete"])
def test_routes(cfg, mode):
    c = deepcopy(cfg)
    c["engine"]["navigation"]["movement_mode"] = mode
    for side in (-1, 1):
        for k in range(1, 9):
            g, rules = decision(k, side, 0.015, True, c)
            maze = Maze(g["after"])
            assert rules["optimal_path_m"] > 0
            if k == 2:
                assert not maze.swept_valid([0, 0], [3.75, 0], 0.15)
                left, right = maze.raycast(Pose(0, 0, 0), [15, -15])
                assert (left > right) == (side == 1)
            if k >= 6:
                assert rules["branch_utility"] == ("new" if k < 8 else "old")
                assert crossing(g["gates"], [1, side], [2, side]) == "new"
                assert crossing(g["gates"], [2, side], [1, side]) is None
    for costs, visible in (
        ({"old": 1}, True),
        ({"old": 1, "new": 1}, True),
        ({"old": 1, "new": 2}, False),
    ):
        with pytest.raises(ValueError):
            utility(costs, 0.1, visible)


def test_shared_motion(cfg):
    example = EXPECTED["motion"]
    maze = Maze(decision(2, 1, 0, False, cfg)[0]["after"])
    pose = Pose(0, 0, 0)
    distance = hits = 0
    for action in example["actions"]:
        old = pose
        pose, hit = maze.action(pose, action, cfg["engine"]["navigation"])
        hits += hit
        distance += dist(old.json()[:2], pose.json()[:2])
    assert hits == example["contacts"]
    assert distance == pytest.approx(example["distance_m"])
    assert pose.json() == pytest.approx(
        example["final_xy_m"] + [example["final_heading_rad"]],
        abs=example["absolute_tolerance"],
    )


def test_timing_history_and_recall(early, cfg):
    clips = [
        stationary(t, cfg) for t in early["trials"] if t["task"] == "history"
    ]
    assert len({c[2] for c in clips}) == 1
    assert len({len(c[0]) for c in clips}) == 1
    assert len({c[0].tobytes() for c in clips}) == 2
    res = timing(2, [(1, -0.1), (2, 0.5), (1, 2)], 1)
    assert res["correct_on_time"] and res["late"] and res["premature"]
    assert timing(2, [], 1)["missed"]
    assert recall("1234", ["1", None, "3"])["by_position"] == [1, 0, 1, 0]
    assert evidence_sample(np.zeros((2400, 2)), cfg["settings"]) is None


def test_event_flags(early, cfg):
    trial = next(t for t in early["trials"] if t["probe_id"] == "FLEX2")
    x = trial["scoring"]["correction_sign"]
    p = [0, 0, 0]
    samples = [(0, p, False), (0.1, p, True), (0.2, p, True), (0.4, p, False)]
    result = movement(trial, samples, "timeout", None, cfg["settings"])
    assert result["zero_distance"] and result["collisions_per_m"] is None
    assert result["contact_start"] == [0.1] and result["contact_end"] == [0.4]
    assert result["absent_evidence"] and result["correction_censor_s"] == 0.4
    samples.append((0.6, [0.1, x * 0.1, 0], False))
    result = movement(trial, samples, "timeout", 0.5, cfg["settings"])
    assert result["contact_first"] and result["anticipatory"]
    assert result["adaptation_latency_s"] == -0.1
    control = next(t for t in early["trials"] if t["probe_id"] == "FLEX0")
    result = movement(control, samples, "timeout", 0.5, cfg["settings"])
    assert result["first_informative_audio"] is None
    assert result["adaptation_latency_s"] is None


def test_bad_recall_flag(early, cfg):
    rows = [
        dict(
            t,
            outcome="timeout",
            timing_quality="simulated",
            **recall(
                t["digits"], list(t["digits"]) if t["task"] == "memory" else []
            ),
        )
        for t in early["trials"]
        if t["digits"]
    ]
    summary = summarize(rows, cfg["settings"])
    assert "early recall missing or impaired" in summary["interpretation_flags"]
    assert summary["cells"]["early/FLEX2/H"]["n"] == 1


def test_interruption_resume_and_pcm(tmp_path, early, cfg):
    folder = tmp_path / "new"
    plan = deepcopy(early)
    trial = next(t for t in plan["trials"] if t["probe_id"] == "FLEX2")
    trial["planned_order"] = 0
    plan["trials"] = [trial]
    plan.pop("manifest_hash")
    plan["manifest_hash"] = digest(plan)
    create(folder, "SYN", plan, cfg, True)
    save_attempt(
        folder,
        dict(
            episode_id=trial["episode_id"],
            attempt_id="old",
            planned_order=0,
            outcome="interrupted",
        ),
    )
    run(folder)
    attempts = journal(folder)
    assert len(attempts) == 2 and not attempts[1]["first_exposure"]
    assert attempts[1]["exposure_index"] == 1
    metrics = replay(folder, load(folder), attempts)[1]
    assert metrics["first_informative_audio"] > 0
    assert metrics["collisions"] == 1 and metrics["outcome"] == "timeout"
    assert qc(folder)["pass"]
    path = folder / "audio/audio_clock.jsonl"
    path.write_text(
        path.read_text().replace(
            '"delivered_sample": 0', '"delivered_sample": 1', 1
        )
    )
    assert not qc(folder)["pass"]
    (folder / "lock.json").touch()
    with pytest.raises(ValueError):
        run(folder)


def test_manifest_fixture():
    fixture = read(ROOT / "examples/longitudinal/manifest.json")
    assert fixture.pop("manifest_hash") == digest(fixture)
    assert {r["probe_id"] for r in fixture["trials"]} == {
        f"FLEX{i}" for i in range(9)
    }
    schema = read(ROOT / "docs/longitudinal.schema.json")
    for t in fixture["trials"]:
        assert set(schema["$defs"]["trial"]["required"]) <= set(t)
        assert Maze(t["geometry"]["after"]).valid([0, 0], 0.15)


def test_yoked_recording_and_export(tmp_path, cfg, early):
    from longitudinal.report import export

    plan = deepcopy(early)
    trials = plan["trials"]
    memory = next(t for t in trials if t["task"] == "memory")
    control = next(
        t
        for t in trials
        if t["pair_id"] == memory["yoke"] and t["probe_id"] == "FLEX0"
    )
    plan["trials"] = [control, memory]
    for i, t in enumerate(plan["trials"]):
        t["planned_order"] = i
    plan.pop("manifest_hash")
    plan["manifest_hash"] = digest(plan)
    path = tmp_path / "visits" / "early"
    create(path, "SYN", plan, cfg, True)
    run(path, limit=1)
    run(path)
    first, second = journal(path)
    assert first["recording_id"] != second["recording_id"]
    assert first["spatial_sha256"] == second["spatial_sha256"]
    assert second["actual_interval_s"] == 12
    assert first["outcome"] == "goal"
    assert qc(path)["pass"]
    out = tmp_path / "reports"
    export(path, out, True)
    assert len(list(out.glob("*.svg"))) == 4
    rows = read(out / "trials.json")
    assert rows[0]["completion_s"] < 12
    assert rows[0]["first_informative_observation"] is None
    assert rows[1]["exact_list"] == 1
    assert read(out / "summary.json")["spatial"]["primary_pp"]["A"] is None


def test_censoring():
    from longitudinal.analysis import latency_curve

    base = dict(
        task="segment",
        first_exposure=True,
        timing_quality="simulated",
        outcome="timeout",
        first_informative_audio=0.5,
        completion_s=12,
    )
    rows = [dict(base, decision_latency_s=t) for t in (None, 0.3, -0.1)]
    curve = latency_curve(rows, "decision")
    assert curve[0]["at_risk"] == 2 and curve[0]["cumulative_response"] == 0.5
    assert curve[1]["censored"] == 1 and curve[1]["time_s"] == 11.5


def test_paired_practice_and_cue(tmp_path, cfg):
    from longitudinal.stimuli import stationary

    custom = deepcopy(cfg)
    custom["settings"].update(
        randomise_arm=True, home_target_s=1, cue_combination=True
    )
    plans = [manifest(custom, "home-1-1", seq) for seq in (0, 1)]
    donor = next(p for p in plans if p["arm"] == "spatial")
    control = next(p for p in plans if p["arm"] == "comparison")
    spatial = tmp_path / "spatial"
    passive = tmp_path / "passive"
    create(spatial, "SYN1", donor, custom, True)
    run(spatial)
    create(passive, "SYN2", control, custom, True, yoke=spatial)
    run(passive)
    assert (
        journal(spatial)[0]["spatial_sha256"]
        == journal(passive)[0]["spatial_sha256"]
    )
    assert journal(passive)[0]["feedback_delivered"]
    assert qc(passive)["pass"]
    tests = manifest(custom, "early")["trials"]
    cue = next(t for t in tests if t.get("cue") == "conflict")
    audio, _, _ = stationary(cue, custom)
    assert np.isfinite(audio).all() and abs(audio).max() < 0.95


def test_no_heldout_reuse_or_wrong_gain(tmp_path, cfg, early):
    from longitudinal.session import external

    with pytest.raises(ValueError):
        external(ROOT / "fake_data")
    with pytest.raises(ValueError):
        manifest(cfg, "early", gain=0.4)
    plan = deepcopy(early)
    plan["trials"][0]["level"] += 1
    with pytest.raises(ValueError):
        create(tmp_path / "changed", "SYN", plan, cfg, True)
    for t in early["trials"]:
        assert t["split"] not in ("test_parent", "test_family")


def test_adaptation_after_retention(cfg):
    trials = manifest(cfg, "retention")["trials"]
    first = {
        r["variant_id"]: r
        for r in trials
        if r["task"] == "segment"
        and r["human_load"] == "NAV"
        and r["probe_id"] != "FLEX0"
    }
    boundary = next(
        r["planned_order"] for r in trials if r["task"] == "experience"
    )
    later = [r for r in trials if r["task"] == "adaptation"]
    assert len(later) == 8 * cfg["settings"]["adaptation_repeats"]
    for r in later:
        assert r["feedback"] and not r["first_exposure"]
        assert r["planned_order"] > boundary
        source = first[r["variant_id"]]
        assert not source["feedback"] and source["geometry"] == r["geometry"]
