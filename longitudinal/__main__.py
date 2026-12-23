"""python -m longitudinal --help"""

import argparse
import json
from pathlib import Path

from config import GAIN_LEVELS, ROOT, save_json

from .plan import configuration, manifest
from .replay import qc, replay
from .session import create, external, journal, load, run
from .stimuli import digit_bank, render_bank
from .validate import check_plan, validate


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, default=ROOT / "config")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in (
        "plan",
        "validate",
        "synthetic",
        "visit",
        "resume",
        "replay",
        "qc",
        "export",
        "report",
        "bank",
    ):
        p = sub.add_parser(name)
        if name in ("plan", "validate", "synthetic", "visit"):
            p.add_argument("--sequence", type=int, default=0)
        if name in ("plan", "synthetic", "visit"):
            p.add_argument("--stage", required=True)
            p.add_argument(
                "--gain",
                type=float,
                choices=GAIN_LEVELS,
                required=name == "visit",
                default=0.5,
            )
        if name in ("synthetic", "visit"):
            p.add_argument("--yoke", type=Path)
            p.add_argument(
                "--participant", required=name == "visit", default="SYN001"
            )
        if name in ("visit", "resume"):
            p.add_argument("--device", type=int)
        if name == "visit":
            p.add_argument("--bank", required=True, type=Path)
        if name == "bank":
            p.add_argument("--voice", default="Samantha")
        if name == "synthetic":
            p.add_argument("--limit", type=int)
        if name in ("plan", "bank", "export", "report"):
            p.add_argument("--out", type=Path, required=True)
        if name not in ("plan", "bank", "validate"):
            p.add_argument("--data", type=Path, required=True)
    return parser.parse_args()


def main():
    args = arguments()
    cmd = args.command
    if cmd in ("plan", "validate", "synthetic", "visit", "bank"):
        cfg = configuration(args.settings)
        if cmd == "validate":
            print(json.dumps(validate(cfg, args.sequence), indent=2))
            return
        if cmd == "bank":
            render_bank(args.out, args.voice)
            _, hashes = digit_bank(args.out, cfg["settings"]["digit_slot_s"])
            save_json(
                args.out / "bank.json", dict(voice=args.voice, hashes=hashes)
            )
            return
        plan = manifest(cfg, args.stage, args.sequence, args.gain)
        check_plan(plan)
        if cmd == "plan":
            save_json(args.out, plan)
            return
        create(
            args.data,
            args.participant,
            plan,
            cfg,
            cmd == "synthetic",
            getattr(args, "bank", None),
            args.yoke,
        )
    folder = external(args.data)
    if cmd in ("synthetic", "visit", "resume"):
        run(folder, getattr(args, "device", None), getattr(args, "limit", None))
        print(folder)
    elif cmd in ("export", "report"):
        from .report import export

        export(folder, external(args.out), cmd == "report")
    else:
        lock = load(folder)
        result = qc(folder)
        if cmd == "replay":
            scored = replay(folder, lock, journal(folder))
            save_json(folder / "replay.json", scored)
            result["attempts"] = len(scored)
        print(json.dumps(result, indent=2))
        if not result["pass"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
