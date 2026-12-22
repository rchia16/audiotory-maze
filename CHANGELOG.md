# Change log

## 0.4.2 — 19 December 2026
- Baseline: supplied v0.4.1-edge archive, original Edge TTS voice and
  rendered speech preserved; all existing spatial and contact demo media
  retained. Introduced global speech configuration and immutable banks.
- Added native recording: event IDs and trial/attempt context, actual
  trajectory samples, encoder observations, scheduled/delivered events,
  final PCM24 segments, optional additive stems and clock anchors.
- Added optional parent-owned LSL capture and child IPC; default off for
  behavioural pilot. EEG and XDF require external tools.
- Added BIDS-inspired visit folders, TSV views, acquisition QC, timing
  tests and synthetic example. Retained existing plan and replay format.
- No change to protocol selection, calibration policy, geometry,
  movement physics, boundary feedback or spatial encoder audio.
