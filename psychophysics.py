"""Heading +x, positive y to participant left. All coordinates in metres."""

import math

import numpy as np

from config import MODES as MODES
from maze import Maze, Pose
from sound_design import Encoder

PAIR = ("width", "depth")
ORIGIN = Pose(0.0, 0.0, 0.0)


def geometry(task, value, sign=1):
    w = 1.0
    y = 0.0
    x = 5.0
    if task == "side":
        y = -sign * value
    elif task == "width":
        w = value / 2
    elif task == "depth":
        w = 4.0
        x = value
    elif task == "opening":
        if not 0 < value <= 40:
            raise ValueError("Opening must span 0 to 40 degrees")
        # Recess with inner edge at 11 degrees, measured at the front plane.
        lo, hi = sorted(
            2 * math.tan(math.radians(sign * (11 + value / 2) + a))
            for a in (-value / 2, value / 2)
        )
        poly = [
            [-1, -3],
            [2, -3],
            [2, lo],
            [4, lo],
            [4, hi],
            [2, hi],
            [2, 3],
            [-1, 3],
        ]
    else:
        raise ValueError(task)
    if task == "depth":
        poly = (
            [[-1, -1.35]]
            + [
                [value * math.cos(t), 1.35 * math.sin(t)]
                for t in np.linspace(-math.pi / 2, math.pi / 2, 181)
            ]
            + [[-1, 1.35]]
        )
    elif task != "opening":
        poly = [[-1, y - w], [x, y - w], [x, y + w], [-1, y + w]]
    return dict(
        maze_id=f"{task}_{value}_{sign}",
        centerline=[[-1, 0], [1, 0]],
        polygon=poly,
    )


def trial(mode, task, level, rep, answer, cfg, seed):
    p = cfg["psych"]
    delta = p["levels"][task][level]
    if task in PAIR:
        refs = p[task + "_centres_m"]
        centre = refs[(rep // 2 + level) % len(refs)]
        values = [centre + delta / 2, centre - delta / 2]
        if task == "depth":
            values.reverse()
        if answer == 2:
            values.reverse()
        if task == "depth" and not (1.5 <= min(values) < max(values) <= 3):
            raise ValueError("Keep depth pairs in shared 1.5–3 m range")
        specs = [geometry(task, v) for v in values]
    else:
        values = [delta if answer == 1 else -delta]
        specs = [geometry(task, delta, 1 if answer == 1 else -1)]
    for spec in specs:
        m = Maze(spec)
        if not m.valid([0, 0], cfg["engine"]["navigation"]["body_radius_m"]):
            raise ValueError("Invalid listener position")
    return dict(
        mode=mode,
        task=task,
        level=level + 1,
        delta=delta,
        values=values,
        answer=answer,
        scenes=specs,
        seed=seed,
    )


def render(spec, mode, seed, cfg, trace=None, offset=0, scene_index=0):
    maze = Maze(spec)
    enc = Encoder(cfg["engine"], mode, seed)
    if trace is not None:
        enc.trace_observations = True
        enc.trace_bubbles = True
    frames = []
    for _ in range(round(cfg["psych"]["interval_s"] * 48000 / enc.n)):
        audio, info = enc.render(lambda a: maze.raycast(ORIGIN, a))
        if info["clipped_samples"] or not np.isfinite(audio).all():
            raise ValueError("Clipped or invalid stimulus")
        if trace is not None:
            trace.append(
                dict(
                    source_sample=offset + info["sample"],
                    scene_index=scene_index,
                    map_id=maze.id,
                    pose=ORIGIN.json(),
                    info=info,
                    interval_offset_samples=offset,
                )
            )
        frames.append(audio)
    return np.concatenate(frames)


def stimulus(t, cfg, trace=None):
    interval = round(cfg["psych"]["interval_s"] * 48000)
    gap = round(cfg["psych"]["gap_s"] * 48000)
    pieces = [
        render(s, t["mode"], t["seed"], cfg, trace, i * (interval + gap), i)
        for i, s in enumerate(t["scenes"])
    ]
    if len(pieces) == 2:
        gap = np.zeros((round(cfg["psych"]["gap_s"] * 48000), 2), np.float32)
        return np.concatenate([pieces[0], gap, pieces[1]])
    return pieces[0]


def score(t, choice, rt, early):
    return dict(
        correct=choice == t["answer"],
        choice=choice,
        omission=choice is None,
        response_time_ms=rt,
        premature_response=bool(early),
        early_events=early,
    )
