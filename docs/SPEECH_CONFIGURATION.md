# Global Edge TTS configuration

Copy config/default.json to the study directory and edit its speech
object (the same object is included in the locked configuration):

```json
{
  "backend": "edge-tts",
  "voice": "en-AU-NatashaNeural",
  "rate": "+0%",
  "pitch": "+0Hz",
  "volume": "+0%",
  "gain": 0.5,
  "sample_rate_hz": 48000,
  "channels": 2,
  "encoding": "pcm_s16le"
}
```

Examples: rate "+15%" speeds narration; rate "-10%" slows it. These are
Edge TTS synthesis prosody settings, not post-hoc waveform resampling.
Actual duration depends on service output, which is captured in the
bank metadata. The separate visit gain is applied to all playback.
Do not change the bank once a cohort is underway.

```bash
python run.py --settings ../study speech-render
python run.py --settings ../study speech-check
```

The supplied default bank imports the user's original Edge TTS
v0.4.1 assets after verifying their source manifests and transcripts.
No cloud request is needed for the default or for an already-rendered
configuration. Changed settings require Edge Read Aloud network access,
edge-tts and FFmpeg at setup; if synthesis fails no existing bank is
replaced. The key is a digest of exact transcripts plus speech settings;
the bank ID is the digest of the manifest including waveform hashes,
frames, transcript digests and service client version. The key pointer
is created exclusively. A new configuration produces a separate
content-addressed directory; each visit lock stores the exact bank ID
and provenance copies the manifest. Resume verifies the recorded bank
directly, not the current default pointer. Keep bank media with the
release and archive it together with the study data. The legacy assets
and standalone legacy TTS helpers remain for regression/reference;
use run.py speech-render for study changes.

Edge TTS is a network service; live service availability, synthesis
determinism and a particular prosody's intelligibility are not guaranteed.
Listen and approve before enrollment; do not use personal information
in any synthesis request. No participant identifiers are passed to TTS.

Sources:
- https://github.com/rany2/edge-tts
- https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support
