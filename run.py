"""Auditory Maze Lab 0.4.2. Run python run.py --help for commands."""

import argparse
import json
import multiprocessing
import re
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

from config import GAIN_LEVELS, MODES, ROOT, digest, file_hash
from demonstrations import (
    BASE,
    MEDIA,
    SCAN_MODES,
    SCENES,
    TITLES,
    demo_key,
    demo_spatialisation,
)
from familiarisation import Tutorial, check_assets
from navigation import navigation_metrics
from psychophysics import stimulus
from screening import plan
from study_config import atomic, read, settings, verify


def create_visit(args, cfg):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", args.participant):
        raise ValueError("Use a pseudonymous participant ID")
    from speech_audio import find_bank

    bank = find_bank(cfg["speech"])
    steps = plan(cfg, args.sequence, args.cmd)
    args.folder = (
        args.output
        / ("sub-" + args.participant)
        / ("ses-" + args.cmd + "-" + uuid.uuid4().hex[:10])
    )
    args.folder.mkdir(parents=True)
    data = dict(
        config=cfg,
        study_hash=digest({"config": cfg, "bank": bank.name}),
        steps=steps,
        visit_id=uuid.uuid4().hex,
        speech_bank=bank.name,
        stage=args.cmd,
        participant=args.participant,
        sequence=args.sequence,
        gain=args.gain,
        device=args.device,
        audio_only=not args.video,
    )
    atomic(args.folder / "lock.json", dict(hash=digest(data), data=data))
    provenance = args.folder / "provenance"
    provenance.mkdir()
    atomic(provenance / "speech_manifest.json", read(bank / "manifest.json"))
    atomic(provenance / "configuration.json", cfg)
    atomic(provenance / "planned_trials.json", steps)
    return args.folder


def save_inputs(folder, d, i, t):
    """Render before opening the response window, without normalization."""
    from scipy.io import wavfile

    path = folder / f"stim_{i:04d}.wav"
    if (folder / "masters.json").exists():
        h = read(folder / "masters.json")[str(i)]
        trace_path = folder / f"stim_{i:04d}_trace.jsonl"
        trace_hashes = read(folder / "master_traces.json")
        if (
            not trace_path.exists()
            or file_hash(trace_path) != trace_hashes[str(i)]
        ):
            raise ValueError("Stored stimulus trace changed")
        if not path.exists() or file_hash(path) != h:
            raise ValueError("Stored trial master changed")
        return wavfile.read(path)[1], h
    trace = []
    y = stimulus(t, d["config"], trace)
    trace_path = folder / f"stim_{i:04d}_trace.jsonl"
    with trace_path.open("w") as f:
        for row in trace:
            f.write(json.dumps(row, allow_nan=False) + "\n")
    wavfile.write(path, 48000, y)
    return y, file_hash(path)


def nav_window(folder, index, connection=None, context=None, recording_id=None):
    import tkinter as tk

    from app import ExperimentApp
    from maze import Maze
    from session import Session

    d = verify(folder)
    t = d["steps"][index]
    m = Maze(t["map"])
    cfg = d["config"]["engine"]
    cfg["audio"]["output_gain"] = d["gain"]
    spec = dict(
        trial_id="t001",
        task="navigation",
        stage="pilot_navigation",
        seed=t["seed"],
        mapping="identity",
        mode=t["mode"],
        map_id=m.id,
    )
    maps = {m.id: m}
    session = Session(
        folder / "navigation" / str(index),
        d["participant"],
        "pilot",
        [spec],
        cfg,
        maps,
        False,
        dict(status="pilot_navigation"),
    )
    root = tk.Tk()
    device = d["device"]
    if device and device.isdigit():
        device = int(device)
    recorder = None
    if connection is not None:
        from acquisition import PipeRecorder

        recorder = PipeRecorder(
            d["visit_id"],
            recording_id,
            connection,
            context,
            d["config"]["acquisition"]["queue_records"],
        )
    app = ExperimentApp(
        root,
        cfg,
        maps,
        [spec],
        session,
        False,
        device,
        recorder=recorder,
        acquisition=d["config"]["acquisition"],
        visit_folder=folder,
    )

    def check():
        if (
            app.i
            and not app.cue_failed
            and not app.cue_results.qsize()
            and (not app.cue_thread or not app.cue_thread.is_alive())
        ):
            app.quit()
        else:
            root.after(200, check)

    root.after(500, check)
    try:
        root.mainloop()
    finally:
        if recorder:
            recorder.close()


def navigation(ui, i, t, cfg):
    ui.say("name_" + t["mode"])
    ui.say(t["task"])
    ui.root.withdraw()
    root = ui.folder / "navigation" / str(i)
    old = set(root.rglob("summary.json"))
    # Spawn with a one-way pipe; only the parent owns LSL outlets.
    ctx = multiprocessing.get_context("spawn")
    incoming, outgoing = ctx.Pipe(duplex=False)
    receiver = ui.recorder
    proc = ctx.Process(
        target=nav_window,
        args=(
            ui.folder,
            i,
            outgoing,
            receiver.context.copy(),
            receiver.recording_id,
        ),
    )
    proc.start()
    outgoing.close()
    try:
        while proc.is_alive() or incoming.poll():
            if incoming.poll(0.05):
                try:
                    receiver.submit(incoming.recv())
                except EOFError:
                    break
        proc.join()
        if proc.exitcode:
            raise RuntimeError(f"Navigation process exited {proc.exitcode}")
    finally:
        incoming.close()
        if proc.is_alive():
            proc.terminate()
            proc.join()
    ui.root.deiconify()
    ui.root.focus_force()
    ui.held.clear()
    result = next(iter(set(root.rglob("summary.json")) - old), None)
    if not result:
        raise InterruptedError
    row = read(result)
    ui.log(
        "navigation",
        record=str(result.relative_to(ui.folder)),
        outcome=row["outcome"],
    )
    if row["outcome"] == "aborted" or not row["audio_qc_pass"]:
        raise InterruptedError
    events = [
        json.loads(x)
        for x in (result.parent / "events.jsonl").read_text().splitlines()
    ]
    row.update(
        navigation_metrics(
            events, t, row["duration_s"], cfg["study"]["pause_s"]
        )
    )
    return row


def step(ui, d, t):
    cfg = d["config"]
    kind = t["kind"]
    if kind == "brief":
        return ui.present_brief()
    if kind in ("perception", "practice"):
        y, h = save_inputs(ui.folder, d, ui.i, t)
        ui.static_trace_path = ui.folder / f"stim_{ui.i:04d}_trace.jsonl"
        ui.recorder.record("events", "attempt_start")
        result = ui.judge(t, y, cfg["psych"])
        result.update(ui.recorder.context)
        ui.recorder.record("events", "attempt_end", correct=result["correct"])
        if kind == "practice":
            attempts = [result]
            for _ in range(cfg["study"]["practice_retries"]):
                if result["correct"]:
                    break
                if hasattr(ui.recorder, "context_for"):
                    ui.recorder.record("events", "practice_retry")
                    ui.recorder.context_for(ui.i)
                ui.say("again")
                ui.say(t["mode"])
                ui.recorder.record("events", "attempt_start")
                result = ui.judge(t, y, cfg["psych"])
                result.update(ui.recorder.context)
                ui.recorder.record(
                    "events", "attempt_end", correct=result["correct"]
                )
                attempts.append(result)
            ui.say(
                "correct"
                if result["correct"]
                else ("one" if t["answer"] == 1 else "two")
            )
            return dict(
                attempts=attempts, correct=result["correct"], wav_sha256=h
            )
        end = time.perf_counter() + t["iti_s"]
        while time.perf_counter() < end:
            ui.pump()
        return dict(**result, wav_sha256=h)
    if kind == "ratings":
        return ui.rate(cfg["questions"]["ratings"])
    if kind == "usability":
        return ui.rate([cfg["questions"]["navigation"]])
    if kind == "break":
        ui.say("rest")
        ui.wait(("space",))
        ui.say(cfg["study"]["movement"])
        from trial_cues import cue_waveform

        ui.say("nav_cues")
        for cue in ("ready", "goal_reached"):
            ui.play_kind = cue
            ui.play(cue_waveform(cfg["engine"]["trial_cues"], cue, 48000))
        if cfg["engine"].get("boundary_contact", {}).get("enabled"):
            from collision_feedback import knock_waveform

            ui.say("contact_cue")
            ui.play_kind = "feedback"
            ui.play(knock_waveform(cfg["engine"]["boundary_contact"], 48000))
        return {}
    if kind == "navigation":
        return navigation(ui, ui.i, t, cfg)
    if kind == "final":
        ui.say("preference")
        preferred = MODES[int(ui.wait(list("12345"))) - 1]
        ui.say("strategy")
        from tkinter.simpledialog import askstring

        response = askstring(
            "Investigator",
            "Record strategy without personal identifiers",
            parent=ui.root,
        )
        return dict(preferred=preferred, strategy=response)
    raise ValueError(kind)


def pending(folder, d):
    for i, t in enumerate(d["steps"]):
        path = folder / f"result_{i:04d}.json"
        if not path.exists():
            yield i, t, path


def execute(folder):
    d = verify(folder)
    print("Visit", folder, flush=True)
    if not any(pending(folder, d)):
        print("Visit already complete")
        return
    if not (folder / "masters.json").exists():
        print("Preparing trial audio before participant setup...", flush=True)
        hashes = {}
        for i, t in enumerate(d["steps"]):
            if t["kind"] in ("practice", "perception"):
                hashes[str(i)] = save_inputs(folder, d, i, t)[1]
        atomic(
            folder / "master_traces.json",
            {
                str(i): file_hash(folder / f"stim_{i:04d}_trace.jsonl")
                for i in map(int, hashes)
            },
        )
        atomic(folder / "masters.json", hashes)
    from acquisition import Acquisition

    recorder = Acquisition(
        folder, d["visit_id"], d["config"]["acquisition"], d["config"]["lsl"]
    )
    try:
        ui = Tutorial(
            SimpleNamespace(folder=folder, **d), d["config"]["engine"]
        )
    except Exception:
        recorder.close()
        raise
    ui.recorder = recorder
    ui.i, ui.mode, ui.scene, ui.repeat = -1, "", "controls", 0
    try:
        ui.say("controls")
        ui.say("tutorial")
        for key in ("left", "right"):
            ui.say(key)
            ui.wait((key,))
            ui.log("control_check", key=key)
        for i, t, path in pending(folder, d):
            ui.i, ui.mode, ui.scene, ui.repeat = i, t["mode"], t["kind"], 0
            recorder.context_for(i)
            recorder.record(
                "events", "trial_start", kind=t["kind"], protocol=t["mode"]
            )
            ui.log("begin")
            start = time.perf_counter_ns()
            result = step(ui, d, t)
            row = dict(
                index=i,
                participant=d["participant"],
                study_hash=d["study_hash"],
                gain=d["gain"],
                sequence=d["sequence"],
                **{k: v for k, v in t.items() if k not in ("map", "scenes")},
            )
            row.update(result)
            row["scan_spatialisation"] = demo_spatialisation(
                d["config"]["engine"]
            )
            row["exposure_index"] = sum(
                a["mode"] == t["mode"] and a["kind"] == t["kind"]
                for a in d["steps"][: i + 1]
            )
            row["stage_elapsed_s"] = (time.perf_counter_ns() - start) / 1e9
            row.update(recorder.context)
            row["recording_id"] = recorder.recording_id
            recorder.record("events", "trial_end", kind=t["kind"])
            atomic(path, row)
            ui.log("completed")
        recorder.context = {}
        ui.say("done")
        ui.log("session_complete")
    except InterruptedError:
        recorder.record("events", "interrupted")
        ui.log("interrupted")
        print("Resume with python run.py resume --data", folder)
    except Exception as exc:
        recorder.record("events", "interrupted", error=repr(exc))
        ui.log("error", message=repr(exc))
        raise
    finally:
        ui.root.destroy()
        recorder.close()
        from dataset_export import export_tables

        export_tables(folder)
        from analysis import report

        report(folder, folder / "reports")


def practice(a, study):
    cfg = study["engine"]
    import tkinter as tk

    from app import ExperimentApp
    from maze import load_maps
    from session import Session, validate_plan

    maps = load_maps()
    if a.movement:
        cfg["navigation"]["movement_mode"] = a.movement
    cfg["audio"]["output_gain"] = a.gain
    spec = dict(
        trial_id="t001",
        task="navigation",
        stage="practice",
        mode=MODES["ABCDE".index(a.protocol)],
        map_id=a.map,
        seed=4101,
        mapping="identity",
    )
    validate_plan([spec], maps, cfg)
    session = Session(
        a.output,
        a.participant,
        "practice",
        [spec],
        cfg,
        maps,
        not a.audio_only,
        dict(status="investigator_practice"),
    )
    root = tk.Tk()
    dev = int(a.device) if a.device and a.device.isdigit() else a.device
    from acquisition import Acquisition

    recorder = Acquisition(
        session.path, uuid.uuid4().hex, study["acquisition"], study["lsl"]
    )
    recorder.context_for(0)
    recorder.record("events", "trial_start", kind="investigator_practice")
    try:
        ExperimentApp(
            root,
            cfg,
            maps,
            [spec],
            session,
            not a.audio_only,
            dev,
            recorder=recorder,
            acquisition=study["acquisition"],
            visit_folder=session.path,
        )
        root.mainloop()
    finally:
        recorder.record("events", "trial_end", kind="investigator_practice")
        recorder.close()
        from dataset_export import export_tables

        export_tables(session.path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, default=ROOT / "config")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("pilot", "screen", "navigate", "familiarise", "demo"):
        p = sub.add_parser(cmd)
        p.add_argument("--participant", default="DEMO", required=cmd != "demo")
        p.add_argument("--sequence", type=int, choices=range(10), default=0)
        p.add_argument("--device")
        p.add_argument(
            "--output", type=Path, default=ROOT.parent / "auditory_maze_data"
        )
        p.add_argument("--gain", type=float, choices=GAIN_LEVELS, default=0.5)
        p.add_argument("--video", action="store_true")
        if cmd == "demo":
            p.add_argument("--protocol", choices=list("ABCDE"), default="A")
            p.add_argument("--scene", choices=SCENES, default="brief")
            p.add_argument("--audio-only", action="store_true")
            p.add_argument("--spatialisation", choices=SCAN_MODES)
    p = sub.add_parser("practice")
    p.add_argument("--participant", default="SELF")
    p.add_argument("--protocol", choices=list("ABCDE"), default="C")
    p.add_argument("--spatialisation", choices=SCAN_MODES)
    p.add_argument("--map", default="L_000")
    p.add_argument("--movement", choices=("smooth", "discrete"))
    p.add_argument("--device")
    p.add_argument("--gain", type=float, choices=GAIN_LEVELS, default=0.5)
    p.add_argument(
        "--output",
        type=Path,
        default=ROOT.parent / "auditory_maze_data" / "practice",
    )
    p.add_argument("--audio-only", action="store_true")
    for cmd in ("devices", "list-maps", "qc", "demo-list", "demo-check"):
        sub.add_parser(cmd)
    sub.add_parser("speech-render", help="Render immutable speech bank")
    sub.add_parser("speech-check")
    sub.add_parser("lsl-check")
    sub.add_parser("lsl-test").add_argument(
        "--duration", type=float, default=30
    )
    sub.add_parser("timing-test")
    sub.add_parser("acquisition-check").add_argument(
        "--data", type=Path, required=True
    )
    sub.add_parser("demo-render").add_argument(
        "--all", action="store_true", required=True
    )
    for cmd in ("validate-stimuli", "plan"):
        p = sub.add_parser(cmd)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--sequence", type=int, choices=range(10), default=0)
    for cmd in ("resume", "report", "export"):
        p = sub.add_parser(cmd)
        p.add_argument("--data", type=Path, required=True)
        if cmd != "resume":
            p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("replay")
    p.add_argument("--trial", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("_nav")
    p.add_argument("folder", type=Path)
    p.add_argument("index", type=int)
    a = parser.parse_args()
    cmd = a.cmd
    if cmd == "_nav":
        return nav_window(a.folder, a.index)
    if cmd == "resume":
        return execute(a.data)
    if cmd in ("report", "export"):
        from analysis import report

        return report(a.data, a.out)
    if cmd == "replay":
        from replay import reproduce

        return print(reproduce(a.trial, a.out))
    if cmd == "devices":
        import sounddevice as sd

        return print(sd.query_devices())
    cfg = settings(a.settings)
    if cmd in ("speech-render", "speech-check"):
        from speech_audio import find_bank, render_bank

        fn = render_bank if cmd == "speech-render" else find_bank
        return print(fn(cfg["speech"]))
    if cmd in ("lsl-check", "lsl-test", "timing-test"):
        from timing_validation import check, clock_test, loopback

        if cmd == "lsl-check":
            return print(check())
        if cmd == "lsl-test":
            return print(loopback(a.duration))
        return print(clock_test())
    if cmd == "acquisition-check":
        from acquisition_qc import inspect_visit

        qc = inspect_visit(a.data)
        print(json.dumps(qc, indent=2))
        if not qc["pass"]:
            raise SystemExit(1)
        return
    if cmd in ("demo", "practice") and a.spatialisation:
        cfg["engine"]["C_scan"]["spatialisation"] = a.spatialisation
    if cmd == "practice":
        return practice(a, cfg)
    if cmd == "plan":
        return atomic(a.out, plan(cfg, a.sequence))
    if cmd == "demo-list":
        return print(*TITLES, *SCENES, sep="\n")
    if cmd == "demo-check":
        for m in MODES:
            for s in SCENES:
                for v in SCAN_MODES if m == "C_scan" else ("pan",):
                    check_assets(m, s, v)
        for m in MODES:
            record = read(BASE / "manifests" / ("contact_" + m + ".json"))
            for name, h in record["files"].items():
                if file_hash(ROOT / name) != h:
                    raise ValueError("Changed contact demo: " + name)
        return print("56 spatial + 5 contact demonstrations verified")
    if cmd == "demo-render":
        from demo_render import render_all
        from speech_audio import render_bank

        render_bank(cfg["speech"])
        render_all()
        from contact_demo import render_contacts

        return render_contacts()
    if cmd == "demo":
        a.folder = a.output / "demos" / uuid.uuid4().hex
        a.folder.mkdir(parents=True)
        from speech_audio import find_bank

        a.speech_bank = find_bank(cfg["speech"]).name
        ui = Tutorial(a, cfg["engine"])
        ui.mode = MODES["ABCDE".index(a.protocol)]
        ui.i, ui.scene, ui.repeat = 0, a.scene, 0
        try:
            spatial = demo_spatialisation(cfg["engine"])
            check_assets(ui.mode, a.scene, spatial)
            key = demo_key(ui.mode, spatial)
            ui.say(ui.mode)
            if a.scene == "brief":
                ui.say("intro")
            ui.play(
                MEDIA / key / (a.scene + ".wav"),
                MEDIA / key / (a.scene + ".mp4"),
            )
        except InterruptedError:
            pass
        finally:
            ui.root.destroy()
        return
    if cmd == "validate-stimuli":
        from stimulus_validation import validate_stimuli

        rows = [r for m in MODES for r in validate_stimuli(cfg, m)]
        atomic(a.out, dict(study_hash=digest(cfg), results=rows))
        if any(r["flagged"] for r in rows):
            raise SystemExit("Inspect flagged stimuli")
        return
    if cmd in ("qc", "list-maps"):
        from maze import load_maps
        from qc import benchmark

        maps = load_maps()
        return print(
            list(maps) if cmd == "list-maps" else benchmark(cfg["engine"], maps)
        )
    execute(create_visit(a, cfg))


if __name__ == "__main__":
    main()
