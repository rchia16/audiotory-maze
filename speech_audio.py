"""Render fixed instructional readouts with Microsoft Edge Read Aloud."""

import asyncio
import json
import re
import shutil
import subprocess
import wave
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from config import ROOT, digest, file_hash, save_json

VOICE = "en-AU-NatashaNeural"
SAMPLE_RATE_HZ = 48_000
GAIN = 0.5
PROSODY = {"rate": "+0%", "pitch": "+0Hz", "volume": "+0%"}


@dataclass(frozen=True)
class Readout:
    text: str
    wav: Path
    transcript: Path | None = None


def encode_wav(source: Path, destination: Path, config=None) -> None:
    gain = GAIN if config is None else config["gain"]
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(source),
            "-af",
            f"volume={gain},pan=stereo|c0=c0|c1=c0",
            "-ar",
            str(SAMPLE_RATE_HZ),
            "-c:a",
            "pcm_s16le",
            str(destination),
        ],
        check=True,
    )
    with wave.open(str(destination)) as audio:
        samples = np.frombuffer(
            audio.readframes(audio.getnframes()), dtype="<i2"
        )
    if not samples.any() or samples.min() == -32768 or samples.max() == 32767:
        raise ValueError(f"Silent or clipped readout: {destination.name}")


async def stage_readouts(
    readouts: list[Readout], stage: Path, config=None
) -> None:
    voice = VOICE if config is None else config["voice"]
    prosody = PROSODY if config is None else {k: config[k] for k in PROSODY}
    from edge_tts import Communicate

    for index, readout in enumerate(readouts):
        source = stage / f"{index}.mp3"
        destination = stage / readout.wav
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            await Communicate(readout.text, voice, **prosody).save(str(source))
        except Exception as exc:
            raise RuntimeError(
                f"Edge TTS could not render {readout.wav} with {voice}: {exc}"
            ) from exc
        if config is None:
            encode_wav(source, destination)
        else:
            encode_wav(source, destination, config)
        source.unlink()
        if readout.transcript is not None:
            (stage / readout.transcript).write_text(
                readout.text, encoding="utf-8"
            )


def render_readouts(
    media: Path,
    readouts: list[Readout],
    manifest: Path,
) -> Path:
    """Stage a complete bank before replacing existing readouts."""
    media.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".speech-", dir=media) as temporary:
        stage = Path(temporary)
        asyncio.run(stage_readouts(readouts, stage))
        wavs = [readout.wav for readout in readouts]
        save_json(
            stage / manifest,
            {
                "schema_version": 1,
                "service": "Microsoft Edge Read Aloud",
                "voice": VOICE,
                "edge_tts_version": version("edge-tts"),
                "service_prosody": PROSODY,
                "sample_rate_hz": SAMPLE_RATE_HZ,
                "channels": 2,
                "encoding": "pcm_s16le",
                "gain": GAIN,
                "seed": None,
                "files": {
                    wav.as_posix(): file_hash(stage / wav) for wav in wavs
                },
            },
        )
        transcripts = [
            r.transcript for r in readouts if r.transcript is not None
        ]
        for relative_path in [*wavs, *transcripts, manifest]:
            target = media / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            (stage / relative_path).replace(target)
    return media / manifest


DEFAULT_SPEECH = dict(
    backend="edge-tts",
    voice=VOICE,
    **PROSODY,
    gain=GAIN,
    sample_rate_hz=SAMPLE_RATE_HZ,
    channels=2,
    encoding="pcm_s16le",
)
BANKS = ROOT / "demonstrations/media/speech_banks"


def validate_speech(config):
    if set(config) != set(DEFAULT_SPEECH):
        raise ValueError("Speech configuration keys differ from schema")
    if (
        config["backend"] != "edge-tts"
        or config["sample_rate_hz"] != SAMPLE_RATE_HZ
        or config["channels"] != 2
        or config["encoding"] != "pcm_s16le"
        or not 0 < config["gain"] <= 1
        or not config["voice"]
    ):
        raise ValueError("Invalid speech backend, format or gain")
    for key, unit in (("rate", "%"), ("volume", "%"), ("pitch", "Hz")):
        if not re.fullmatch(r"[+-][0-9]+" + unit, config[key]):
            raise ValueError("Use signed Edge TTS prosody: " + key)


def readouts():
    from config import MODES
    from demonstrations import BASE, PROMPTS
    from questionnaire import PROMPTS as pilot

    rows = [
        Readout(text, Path(group) / f"{key}.wav")
        for group, prompts in (("pilot", pilot), ("spoken", PROMPTS))
        for key, text in prompts.items()
    ]
    for key in (*MODES, "C_scan_pan", "C_scan_hrtf"):
        script = BASE / "instructions" / f"{key}.md"
        rows.append(
            Readout(
                script.read_text(encoding="utf-8"),
                Path(key) / "introduction.wav",
            )
        )
    return [Readout(r.text, r.wav, r.wav.with_suffix(".txt")) for r in rows]


def bank_key(config, rows):
    return digest(
        dict(
            config=config, transcripts={r.wav.as_posix(): r.text for r in rows}
        )
    )


def inspect_bank(path, config, rows=None):
    rows = readouts() if rows is None else rows
    manifest = json.loads((path / "manifest.json").read_text())
    if path.name != digest(manifest):
        raise ValueError("Speech bank manifest hash mismatch")
    if manifest["config"] != config or manifest["key"] != bank_key(
        config, rows
    ):
        raise ValueError("Speech bank settings or transcripts changed")
    for r in rows:
        wav = path / r.wav
        transcript = path / r.transcript
        entry = manifest["files"][r.wav.as_posix()]
        if (
            file_hash(wav) != entry["sha256"]
            or transcript.read_text(encoding="utf-8") != r.text
            or file_hash(transcript) != entry["transcript_sha256"]
        ):
            raise ValueError("Changed speech asset: " + str(r.wav))
        with wave.open(str(wav)) as f:
            if (
                f.getparams()[:3] != (2, 2, 48000)
                or f.getnframes() != entry["frames"]
                or entry["duration_s"] != entry["frames"] / 48000
            ):
                raise ValueError("Speech format or duration changed")
    return manifest


def find_bank(config, root=BANKS):
    validate_speech(config)
    rows = readouts()
    key = bank_key(config, rows)
    pointer = root / ("key-" + key + ".json")
    if not pointer.exists():
        raise ValueError("No speech bank for settings; run speech-render")
    bank_id = json.loads(pointer.read_text())["bank_id"]
    if not re.fullmatch(r"[a-f0-9]{64}", bank_id):
        raise ValueError("Invalid speech bank identifier")
    path = root / bank_id
    inspect_bank(path, config, rows)
    return path


def render_bank(config, root=BANKS, import_legacy=False):
    validate_speech(config)
    rows = readouts()
    key = bank_key(config, rows)
    pointer = root / ("key-" + key + ".json")
    if pointer.exists():
        return find_bank(config, root)
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".bank-", dir=root) as temporary:
        stage = Path(temporary)
        if import_legacy:
            if config != DEFAULT_SPEECH:
                raise ValueError("Only default speech can import legacy assets")
            media = ROOT / "demonstrations/media"
            pilot = json.loads(
                (media / "pilot/speech_manifest.json").read_text()
            )
            spoken = json.loads(
                (media / "spoken/speech_manifest.json").read_text()
            )
            for r in rows:
                legacy = media / r.wav
                meta = pilot if r.wav.parts[0] == "pilot" else spoken
                name = r.wav.name if meta is pilot else r.wav.as_posix()
                if file_hash(legacy) != meta["files"][name]:
                    raise ValueError("Legacy speech hash mismatch")
                old_text = legacy.with_suffix(".txt")
                if old_text.exists() and old_text.read_text() != r.text:
                    raise ValueError("Legacy speech transcript changed")
                dst = stage / r.wav
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(legacy, dst)
                (stage / r.transcript).write_text(r.text, encoding="utf-8")
            service_version = pilot["edge_tts_version"]
        else:
            asyncio.run(stage_readouts(rows, stage, config))
            service_version = version("edge-tts")
        files = {}
        for r in rows:
            with wave.open(str(stage / r.wav)) as f:
                if f.getparams()[:3] != (2, 2, 48000):
                    raise ValueError("Invalid speech format")
                frames = f.getnframes()
            files[r.wav.as_posix()] = dict(
                sha256=file_hash(stage / r.wav),
                frames=frames,
                duration_s=frames / 48000,
                transcript_sha256=file_hash(stage / r.transcript),
            )
        manifest = dict(
            schema_version=1,
            config=config,
            key=key,
            edge_tts_version=service_version,
            service="Microsoft Edge Read Aloud",
            files=files,
            imported_legacy=import_legacy,
        )
        bank_id = digest(manifest)
        save_json(stage / "manifest.json", manifest)
        target = root / bank_id
        if not target.exists():
            shutil.copytree(stage, target)
        inspect_bank(target, config, rows)
        # Exclusive creation prevents changing the bank for an existing key.
        try:
            with pointer.open("x") as f:
                json.dump({"bank_id": bank_id}, f)
        except FileExistsError:
            pass
    return find_bank(config, root)
