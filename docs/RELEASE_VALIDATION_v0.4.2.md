# Auditory Maze Lab v0.4.2 — release validation

19 December 2026. Input: user's Auditory_Maze_Lab_v0.4.1-edge.zip.
No actual participant data, human validation or physical EEG/audio
timing data were collected.

## Review against approved revisions

| Item | Implementation and verification |
|---|---|
| Edge TTS preserved | Original 199 WAV/MP4 files match input hashes; imported 73 speech assets and verified transcript, format, duration, hash. |
| Global voice and rate | Settings in config/default.json; mocked synthesis verifies distinct +15% bank. |
| Immutable banks and locks | Manifest-addressed bank, settings/transcripts key, exact locked bank on resume; missing or modified master rejected. |
| Continuous trajectory and observations | Nominal 100 Hz, actual monotonic timestamps, stationary intervals, nullable no-hit rays, source sample and pose linkage. |
| Final and component audio | PCM24 segment and sample clock, optional additive stems, original navigation replay files; synthetic component sum exact. |
| Shared LSL | One parent writer; real local numeric pose and marker inlet round trip; clock anchors and required consumer gate. |
| Longitudinal organisation | BIDS-inspired sub-/ses- directories, native JSONL and WAV, derived TSV, recording IDs and unique attempts. |
| QC and reconstruction | Integrity, waveform hashes/frame counts, sample continuity, joins, pose gaps and component sum; synthetic file tampering detected. |
| Repository and documentation | Flat modules, original baseline tag, new release tag and Git bundle; methods, schema and operational documentation. |

## Software checks

- 65 pytest tests passed (53 supplied tests and 12 acquisition/review
  tests). One third-party pytest deprecation warning.
- All 199 input WAV/MP4 assets verified byte-identical: 136 WAV and
  63 MP4. The added immutable speech bank contains 73 WAVs.
- All 56 spatial and five contact demonstration manifests verified.
- Encoder trace regression: exact float32 sample equality for all five
  encoders, including C0/C1/C2, on the tested 30-block trajectories.
  Existing contact/underflow replay test retains exact PCM equality.
- Geometry/audio QC: all 67 map endpoints passed; no clipped samples
  or blocks in excess of the 50-ms compute budget in the benchmark.
  The benchmark does not bound production load or hardware latency.
- Default stimulus validation: 54 task-level conditions × three seeds
  (162 comparisons); zero flags. These are digital discriminability
  proxies, not participant evidence.
- Local LSL 30-second loopback: 2917/2917 samples received, maximum
  returned timestamp error 0 ms. This compares transport timestamp
  preservation, not EEG or device timing accuracy. The environment
  reported multicast/network-interface warnings; a local inlet/outlet
  connection worked, not cross-computer discovery.
- Synthetic example: 120 nominal pose samples, 24 audio blocks,
  three ray observations, 58 audio event records, one 57,600-frame
  segment; no integrity errors, zero PCM24 additive residual.
- Python compilation, Ruff import/syntax/name checks on changed
  modules, 80-column formatter and git whitespace review performed.
  Original legacy/reference files are not reformatted.

Machine-readable results and command logs are in release_checks/.
The synthetic example in examples/v042_synthetic_acquisition is
simulated software callback data; it is not collected from a person.

## Not validated here / required before participants

PortAudio library and a live physical sound device/display are not
available in the software test environment. LabRecorder and an actual
EEG device were not connected. Perform local end-to-end GUI, headphone/
SPL, cue noticeability, accessibility, EEG/XDF and loopback tests using
the operator checklist in TIMING_VALIDATION.md. Do not treat the
digital clock calculation or the transport test as physical precision.
The default already-rendered speech bank was tested offline; new rate
or voice is tested with a mocked renderer, not a live Edge service.
Speech service availability and listening quality for a new bank must
be verified at setup. This is a software release, not a claim of MRI
compatibility, clinical validation or preregistered pilot results.

## Design boundaries

The original 140-step default pilot, geometry, collision feedback,
C1 scan default and movement physics are unchanged. LSL defaults to
off; formal EEG sessions must enable and require it, and use external
LabRecorder. The data directory is BIDS-inspired, not BIDS-compliant.
No raw PCM is transmitted via LSL; recover audio from native WAVs.
Pose rate is nominal and actual intervals must be inspected. Audio
records represent callback-submitted audio; estimated DAC time is not
proven sound at the ear. No individual calibration has been restored.
