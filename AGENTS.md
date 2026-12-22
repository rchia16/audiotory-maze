# Repository conventions

- Keep the main Python files at the repository root; avoid nested packages
  until a concrete need emerges. Keep functions small, named and testable.
- Aim for 80 characters per line, including prose. Use descriptive names,
  type hints where helpful, and explicit SI units in public data fields.
- Separate geometry and trajectory ingestion, spatial rendering, auditory
  encodings, and the command line. Do not couple this engine to model A/B/C.
- Preserve existing geometry, episode IDs and train/test splits. Never use
  maze letters, global goal, or target answers as sound inputs.
- Use measured HRTFs; preserve interaural timing and level cues. Do not
  independently normalize left/right channels or per trial. No clipping or
  unlogged automatic gain changes. Report sample rate, seed, gain, hashes.
- Keep stimulus and calibration parameters explicit and versioned. Do not
  claim human validation, physical realism or MRI readiness from code tests.
- Add small deterministic tests for new functionality. Run `pytest -q`.
- Store participant data elsewhere. Retain citations, asset provenance and
  experiment settings. Avoid committing bulk generated output.
