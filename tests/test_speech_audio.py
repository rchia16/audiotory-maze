import json
from pathlib import Path
import shutil
from unittest.mock import patch
import wave

import numpy as np
import pytest

from config import file_hash
from speech_audio import Readout, render_readouts


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="Requires FFmpeg")
def test_natasha_readout_format_and_manifest(tmp_path):
    wav = Path("spoken/ready.wav")
    transcript = wav.with_suffix(".txt")
    manifest = Path("spoken/speech_manifest.json")

    async def save_fixture(path):
        samples = np.tile([0, 6000, 0, -6000], 80).astype("<i2")
        with wave.open(path, "wb") as audio:
            audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            audio.writeframes(samples.tobytes())

    with patch("edge_tts.Communicate") as communicate:
        communicate.return_value.save = save_fixture
        path = render_readouts(tmp_path, [Readout("Ready.", wav, transcript)],
                               manifest)
        communicate.assert_called_once_with(
            "Ready.", "en-AU-NatashaNeural", rate="+0%", pitch="+0Hz",
            volume="+0%",
        )

    with wave.open(str(tmp_path / wav)) as audio:
        assert audio.getparams()[:3] == (2, 2, 48000)
        assert audio.getnframes() == 640
        samples = np.frombuffer(audio.readframes(640), dtype="<i2")
        samples = samples.reshape(-1, 2)
        np.testing.assert_array_equal(samples[:, 0], samples[:, 1])
        assert 2950 < samples.max() < 3100
    assert (tmp_path / transcript).read_text() == "Ready."
    metadata = json.loads(path.read_text())
    assert metadata["voice"] == "en-AU-NatashaNeural"
    assert metadata["gain"] == 0.5
    assert metadata["files"] == {wav.as_posix(): file_hash(tmp_path / wav)}


def test_failed_synthesis_preserves_existing_bank(tmp_path):
    existing = tmp_path / "first.wav"
    existing.write_bytes(b"existing audio")
    readouts = [Readout("First.", Path("first.wav")),
                Readout("Second.", Path("second.wav"))]

    async def save_fixture(path):
        if Path(path).name == "1.mp3":
            raise OSError("offline")
        Path(path).touch()

    def encode_fixture(_source, destination):
        destination.write_bytes(b"new audio")

    with patch("edge_tts.Communicate") as communicate, \
            patch("speech_audio.encode_wav", side_effect=encode_fixture):
        communicate.return_value.save = save_fixture
        with pytest.raises(RuntimeError, match="second.wav.*offline"):
            render_readouts(tmp_path, readouts, Path("speech_manifest.json"))

    assert existing.read_bytes() == b"existing audio"
    assert sorted(tmp_path.iterdir()) == [existing]
