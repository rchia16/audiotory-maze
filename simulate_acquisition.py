"""Create a clearly synthetic recording for inspecting the v0.4.2 schema."""

import argparse
import time
from pathlib import Path
from types import SimpleNamespace

from acquisition import Acquisition
from acquisition_qc import inspect_visit
from audio_engine import AudioEngine
from config import save_json
from dataset_export import export_tables
from maze import load_maps
from study_config import settings
from trajectory_recorder import TrajectoryRecorder


def simulate(folder):
    cfg = settings()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    save_json(
        folder / "SYNTHETIC.json",
        {
            "synthetic": True,
            "participant": "SYNTH",
            "warning": "No human, EEG, PortAudio device or measured latency.",
        },
    )
    acq = dict(cfg["acquisition"], record_components=True)
    with_context = Acquisition(
        folder,
        "synthetic-visit",
        acq,
        dict(cfg["lsl"], enabled=False, required=False),
    )
    rec = with_context
    rec.context_for(0)
    rec.record("events", "trial_start", kind="navigation", protocol="C_scan")
    maze = load_maps()["L_000"]
    pose, goal = maze.endpoints(cfg["engine"]["navigation"])
    trace = TrajectoryRecorder(rec, acq)
    legacy = folder / "navigation" / "trial-0000" / "attempt-synthetic"
    legacy.mkdir(parents=True)
    engine = AudioEngine(
        cfg["engine"],
        "C_scan",
        4101,
        "identity",
        maze,
        pose,
        legacy,
        recorder=rec,
        acquisition=acq,
        visit_folder=folder,
    )
    now = time.perf_counter_ns()
    try:
        for block in range(24):
            for tick in range(5):
                ns = now + (block * 5 + tick) * 10_000_000
                if block >= 8 and block < 16 and tick == 0:
                    pose, collision = maze.action(
                        pose, "up", cfg["engine"]["navigation"]
                    )
                trace.sample(
                    pose, maze, ns, block, 0, ("up",) if 8 <= block < 16 else ()
                )
            y, info = engine.encoder.render(lambda a: maze.raycast(pose, a))
            if "rays" in info:
                from observation_recorder import locate_rays

                info["observations"] = [
                    dict(
                        rays=locate_rays(info.pop("rays"), pose.json()),
                        observation_sample=info["sample"],
                        pose=pose.json(),
                        map_id=maze.id,
                        pose_revision=block,
                    )
                ]
            info.update(pose=pose.json(), map_id=maze.id, pose_revision=block)
            # Explicitly synthetic callback clock values.
            from unittest.mock import patch

            engine.ready.put((y, info))
            clock = SimpleNamespace(currentTime=1.0, outputBufferDacTime=1.02)
            with patch(
                "audio_engine.time.perf_counter_ns",
                return_value=now + block * 50_000_000,
            ):
                engine._callback(
                    engine.zero.copy(), engine.encoder.n, clock, ""
                )
            engine.poll()
        finish = engine.stop(interrupted=False)
        rec.record("events", "trial_end", outcome="synthetic")
        save_json(
            folder / "result_0000.json",
            dict(
                index=0,
                participant="SYNTH",
                kind="navigation",
                **rec.context,
                recording_id=rec.recording_id,
                **finish,
            ),
        )
    finally:
        if not engine.closed:
            engine.stop()
        rec.close()
    export_tables(folder)
    result = inspect_visit(folder)
    save_json(folder / "acquisition_qc.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = simulate(args.out)
    print(result)
    if not result["pass"]:
        raise SystemExit(1)
