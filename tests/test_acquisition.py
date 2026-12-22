"""Regression tests for the recording layer, independent of physical devices."""

import importlib.util
import json
import multiprocessing
from pathlib import Path
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from acquisition import Acquisition, PipeRecorder, validate_acquisition
from acquisition_qc import inspect_visit
from audio_recorder import AudioSegment, StaticPlayer
from config import MODES, ROOT, load_config
from dataset_export import rows
from experiment_clock import ExperimentClock
from maze import load_maps
from psychophysics import stimulus, trial
from simulate_acquisition import simulate
from sound_design import Encoder
from speech_audio import DEFAULT_SPEECH, find_bank, validate_speech
from study_config import settings


def child_writer(connection, visit, recording, context):
    recorder = PipeRecorder(visit, recording, connection, context, 128)
    for i in range(20):
        recorder.record("input", "key_down", value=i)
    recorder.close()


def test_native_ipc_and_resume(tmp_path):
    cfg = settings()
    rec = Acquisition(tmp_path, "visit", cfg["acquisition"], cfg["lsl"])
    context = rec.context_for(3)
    ctx = multiprocessing.get_context("spawn")
    incoming, outgoing = ctx.Pipe(duplex=False)
    proc = ctx.Process(
        target=child_writer,
        args=(outgoing, rec.visit_id, rec.recording_id, context),
    )
    proc.start()
    outgoing.close()
    try:
        while proc.is_alive() or incoming.poll():
            if incoming.poll(0.1):
                try:
                    rec.submit(incoming.recv())
                except EOFError:
                    break
    finally:
        proc.join(timeout=10)
        incoming.close()
        rec.close()
    assert proc.exitcode == 0
    data = list(rows(tmp_path / "beh/input.jsonl"))
    assert [r["value"] for r in data] == list(range(20))
    assert all(
        r["trial_id"] == context["trial_id"]
        and r["attempt_id"] == context["attempt_id"]
        and r["lsl_time_s"] is None
        for r in data
    )
    with pytest.raises(RuntimeError):
        rec.record("events", "closed")
    fresh = Acquisition(tmp_path, "visit", cfg["acquisition"], cfg["lsl"])
    second = fresh.context_for(3)
    fresh.close()
    assert second["trial_id"] == context["trial_id"]
    assert second["attempt_id"] != context["attempt_id"]
    assert fresh.recording_id != rec.recording_id


def test_trace_is_bitwise_transparent():
    spec = importlib.util.spec_from_file_location(
        "v041", ROOT / "reference/v0.4.1-edge/sound_design.py"
    )
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    cfg = load_config()
    maze = load_maps()["L_000"]
    pose, _ = maze.endpoints(cfg["navigation"])
    for mode in MODES:
        for variant in (
            ("centre", "pan", "hrtf") if mode == "C_scan" else ("pan",)
        ):
            cfg["C_scan"]["spatialisation"] = variant
            old, new = original.Encoder(cfg, mode, 77), Encoder(cfg, mode, 77)
            new.trace_observations = new.trace_bubbles = True
            for block in range(30):
                current = pose
                if block >= 12:
                    current, _ = maze.action(pose, "up", cfg["navigation"])

                def ray(a, current=current):
                    return maze.raycast(current, a)

                a, _ = old.render(ray)
                b, info = new.render(ray)
                np.testing.assert_array_equal(a, b)
                json.dumps(info, allow_nan=False)


def test_synthetic_complete_and_tamper(tmp_path):
    folder = tmp_path / "sample"
    result = simulate(folder)
    assert result["pass"], result
    pose = list(rows(folder / "beh/trajectory.jsonl"))
    assert len(pose) == 120
    assert pose[0]["x_m"] == pose[1]["x_m"]
    assert any(p["actual_speed_m_s"] for p in pose[1:])
    assert len(list(rows(folder / "audio/audio_clock.jsonl"))) == 24
    observed = list(rows(folder / "beh/spatial_observations.jsonl"))
    assert len(observed) == 3
    audio = list(rows(folder / "audio/audio_events.jsonl"))
    assert any(r["event"] == "encoder_onset" for r in audio)
    seg = next(
        r
        for r in rows(folder / "audio/audio_segments.jsonl")
        if r["event"] == "segment_closed"
    )
    path = folder / seg["file"]
    with wave.open(str(path)) as f:
        assert f.getnframes() == 24 * 2400
    with path.open("ab") as f:
        f.write(b"tampered")
    assert not inspect_visit(folder)["pass"]


def test_static_callback_and_padding(tmp_path, monkeypatch):
    import sys

    class Stop(Exception):
        pass

    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(CallbackStop=Stop, CallbackAbort=RuntimeError),
    )
    cfg = settings()
    rec = Acquisition(tmp_path, "test", cfg["acquisition"], cfg["lsl"])
    rec.context_for(1)
    y = np.full((2500, 2), 0.125, dtype=np.float32)
    seg = AudioSegment(rec, tmp_path, "speech", 48000, components=True)
    player = StaticPlayer(y, 48000, None, seg)
    clock = SimpleNamespace(currentTime=1.0, outputBufferDacTime=1.02)
    block = np.zeros((2400, 2), np.float32)
    player.callback(block, 2400, clock, "")
    with pytest.raises(Stop):
        player.callback(block, 2400, clock, "")
    assert np.all(block[:100] == 0.125)
    assert np.all(block[100:] == 0)
    while not player.queue.empty():
        seg.write(*player.queue.get_nowait())
    player.close()
    rec.close()
    assert inspect_visit(tmp_path)["pass"]
    assert seg.frames == 4800


def test_speech_lock_and_global_rate():
    config = DEFAULT_SPEECH.copy()
    assert find_bank(config).is_dir()
    config["rate"] = "+15%"
    validate_speech(config)
    with pytest.raises(ValueError, match="No speech bank"):
        find_bank(config)
    config["rate"] = "fast"
    with pytest.raises(ValueError):
        validate_speech(config)


def test_clock_mapping_and_required_lsl():
    clock = ExperimentClock(lambda: 12.0)
    anchor = clock.sample()
    assert clock.map(anchor["monotonic_ns"] + 100_000_000) == 12.1
    cfg = settings()
    with pytest.raises(ValueError):
        validate_acquisition(
            cfg["acquisition"], dict(cfg["lsl"], required=True)
        )


def test_static_stimulus_trace_transparent():
    cfg = settings()
    t = trial("C_scan", "width", 0, 0, 1, cfg, 3)
    trace = []
    sound = stimulus(t, cfg, trace)
    np.testing.assert_array_equal(sound, stimulus(t, cfg))
    assert trace[0]["source_sample"] == 0
    assert any(r["scene_index"] == 1 for r in trace)
    json.dumps(trace, allow_nan=False)


def test_locked_master_missing_never_rerenders(tmp_path):
    from run import save_inputs
    from study_config import atomic
    from config import file_hash

    cfg = settings()
    cfg["psych"]["interval_s"] = 2.0
    t = trial("C_scan", "width", 0, 0, 1, cfg, 3)
    d = {"config": cfg}
    _, sha = save_inputs(tmp_path, d, 0, t)
    trace = tmp_path / "stim_0000_trace.jsonl"
    atomic(tmp_path / "masters.json", {"0": sha})
    atomic(tmp_path / "master_traces.json", {"0": file_hash(trace)})
    (tmp_path / "stim_0000.wav").unlink()
    with pytest.raises(ValueError, match="Stored trial master changed"):
        save_inputs(tmp_path, d, 0, t)


def test_no_hit_pose_is_null():
    from trajectory_recorder import TrajectoryRecorder
    from maze import Pose

    captured = []
    recorder = SimpleNamespace(
        record=lambda *args, **kwargs: captured.append(kwargs)
    )
    geometry = SimpleNamespace(
        id="test", raycast=lambda p, az: [1.0, np.inf, 2.0]
    )
    trajectory = TrajectoryRecorder(recorder, {"pose_rate_hz": 100})
    trajectory.sample(Pose(0.0, 0.0, 0.0), geometry, 1, 0, 0)
    assert captured[0]["front_range_m"] is None


def test_static_output_start_failure_flagged(tmp_path, monkeypatch):
    import sys

    def fail(**kwargs):
        raise OSError("mock device unavailable")

    monkeypatch.setitem(
        sys.modules, "sounddevice", SimpleNamespace(OutputStream=fail)
    )
    cfg = settings()
    rec = Acquisition(tmp_path, "test", cfg["acquisition"], cfg["lsl"])
    segment = AudioSegment(rec, tmp_path, "speech", 48000)
    player = StaticPlayer(np.zeros((2400, 2), np.float32), 48000, None, segment)
    with pytest.raises(OSError):
        player.start()
    with pytest.raises(RuntimeError, match="Audio start failed"):
        player.close()
    rec.close()
    assert not inspect_visit(tmp_path)["pass"]


def test_speech_bank_new_rate_is_separate(tmp_path, monkeypatch):
    import speech_audio as speech

    readout = speech.Readout(
        "Example.", Path("pilot/a.wav"), Path("pilot/a.txt")
    )
    monkeypatch.setattr(speech, "readouts", lambda: [readout])
    seen = []

    async def generate(readouts, stage, config):
        seen.append(config.copy())
        for r in readouts:
            wpath = stage / r.wav
            wpath.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(wpath), "wb") as f:
                f.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                f.writeframes(b"\x01\x00\x01\x00" * 50)
            (stage / r.transcript).write_text(r.text, encoding="utf-8")

    monkeypatch.setattr(speech, "stage_readouts", generate)
    first = speech.render_bank(speech.DEFAULT_SPEECH, tmp_path)
    second_cfg = dict(speech.DEFAULT_SPEECH, rate="+15%")
    second = speech.render_bank(second_cfg, tmp_path)
    assert first != second
    assert seen[-1]["rate"] == "+15%"
    assert speech.find_bank(speech.DEFAULT_SPEECH, tmp_path) == first
    assert speech.find_bank(second_cfg, tmp_path) == second
    assert speech.render_bank(second_cfg, tmp_path) == second
    assert len(seen) == 2


def test_real_lsl_native_matching(tmp_path):
    pylsl = pytest.importorskip("pylsl")
    cfg = settings()
    lsl = dict(cfg["lsl"], enabled=True)
    recorder = Acquisition(tmp_path, "test", cfg["acquisition"], lsl)
    marker_inlet = pose_inlet = None
    try:
        recorder.context_for(0)
        assert recorder.outlets is not None

        def inlet(kind):
            source = f"test:{recorder.recording_id}:{kind}"
            streams = pylsl.resolve_byprop("source_id", source, timeout=5)
            assert streams
            incoming = pylsl.StreamInlet(streams[0])
            incoming.open_stream(timeout=5)
            return incoming

        marker_inlet = inlet("events")
        pose_inlet = inlet("pose")
        event_id = recorder.record("events", "trial_start")
        recorder.record(
            "pose",
            "pose",
            x_m=1.0,
            y_m=2.0,
            heading_rad=0.5,
            translation_command=0,
            turn_command=0,
            pose_revision=1,
            geometry_revision=0,
        )
        for _ in range(10):
            sample, stamp = marker_inlet.pull_sample(timeout=2)
            assert sample
            marker = json.loads(sample[0])
            if marker["event_id"] == event_id:
                break
        assert marker["event_id"] == event_id
        numeric, pose_stamp = pose_inlet.pull_sample(timeout=2)
        assert numeric
        assert numeric[2:5] == [1.0, 2.0, 0.5]
    finally:
        if marker_inlet:
            marker_inlet.close_stream()
        if pose_inlet:
            pose_inlet.close_stream()
        recorder.close()
    native = next(
        r
        for r in rows(tmp_path / "beh/events.jsonl")
        if r["event_id"] == event_id
    )
    pose = next(rows(tmp_path / "beh/trajectory.jsonl"))
    assert native == marker
    assert native["lsl_time_s"] == stamp
    assert pose["lsl_time_s"] == pose_stamp
    assert numeric[:2] == [pose["sequence"], pose["attempt_sequence"]]
