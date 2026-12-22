# Acquisition contract — v0.4.2

The supervised feasibility pilot is unchanged: no individual depth
calibration or protocol assignment, C1 panned scan default, configurable
screening levels/trial counts/timing and smooth/discrete movement. The
experimental unit is a planned visit step; the acquisition unit is an
attempt within that step. No participant data are included.

## Before a visit

1. Copy `config/` to a study settings directory. Freeze the complete
   settings, microphone/EEG environment, headphone/device choice,
   physical SPL procedure, movement controls and counterbalancing policy.
2. Render/check the matching Edge TTS bank. Verify existing demo input
   and media hashes. Run `qc` and `validate-stimuli`.
3. Use a pseudonym (not a name). Store data outside the repository and
   use approved institution storage/backup. Study IDs must not encode
   personally identifying information. Free-text answers are sensitive.
4. Run timing and LSL checks on the actual experimental installation.
   See EEG_SYNCHRONISATION.md and TIMING_VALIDATION.md.
5. Run the participant visit with the chosen settings (see README).
   All masters and trace files are rendered before the first instruction.

## Native storage (BIDS-inspired, not BIDS compliant)

```
data/
  sub-P001/
    ses-pilot-<unique-suffix>/
      lock.json
      masters.json
      master_traces.json
      stim_####.wav
      stim_####_trace.jsonl
      exposure.jsonl
      result_####.json
      beh/
        events.jsonl
        input.jsonl
        trajectory.jsonl
        spatial_observations.jsonl
        trials.tsv
        ratings.tsv
        events.tsv
        input.tsv
        trajectory.tsv
        spatial_observations.tsv
      audio/
        audio_segments.jsonl
        audio_events.jsonl
        audio_clock.jsonl
        audio_segments.tsv
        audio_events.tsv
        audio_clock.tsv
        segments/<segment_id>.wav
        segments/<segment_id>_{spatial,feedback,speech}.wav  # optional
      navigation/<step>/P001/pilot_<stamp>/t001/
        trial.json
        trial_config.json
        events.jsonl
        audio_blocks.jsonl
        presented.wav
        summary.json
      eeg/             # external LabRecorder XDF, not written by AML
      provenance/
        configuration.json
        planned_trials.json
        speech_manifest.json
        clock_anchors.jsonl
        recording-<recording_id>.json
      reports/
```

All timestamps in native journals are source monotonic ns unless a field
explicitly has another unit. No monotonic epoch is a UTC timestamp.
IDs join visit, trial, attempt, source events, recording and audio
segment. A trial ID is stable across retries/resume, while attempts and
recordings are unique; attempt_sequence and sequence are recording-local
numeric identifiers for joining an XDF stream. The native journals are
append-only, with a separate recording ID per execution, and preserve
the original trial-level replay files. Report/TSV files are derived
convenience outputs; archive native journals and WAVs, not just reports.
Do not manually edit data or merge monotonic ns across machines/reboots.

`python run.py acquisition-check --data VISIT` checks unique event IDs,
sample continuity, hashes, WAV format, segment closure, recording error
reports and pose gaps. Investigate errors and warnings before inclusion.
`python run.py report --data DATA --out REPORTS` provides the original
pilot descriptive analysis. Do not treat unclosed attempts as complete;
resume uses only completed result files to choose remaining steps.

## Trajectory and geometry

Pose sampling occurs on the actual Tk polling loop (target 100 Hz,
configurable); the initial and final poses are captured explicitly.
Stationary intervals are recorded, rather than interpolated from actions.
The timestamp and dt are measured, not assumed. Actual rates can be
lower than the target because of OS scheduling or GUI work. Movement
integration, collision checks and discrete step sizes are unchanged.
Discrete command event records preserve jumps; speed and angular
velocity estimates are null for discrete motion. Native legacy movement
ticks remain available with exact integration times and dt. Pose records
carry the current map, pose revision and geometry revision; switches are
explicit events. Left/front/right pose-probe depths are diagnostic,
not necessarily the observations delivered to the auditory encoder.

## Sensory observations and the audio chain

Encoder instrumentation captures the exact angular samples and depths
returned by the existing raycast, once per encoder sampling operation,
not a new independent sonar sweep. Ray index is local to the snapshot;
depth is metres, azimuth is listener-relative degrees; world endpoints
are computed from recorded pose. No-hit depth and endpoint are null.
Observation-sample indices identify the source generator block that
sampled the scene. Subsequent cues such as B bubbles reuse that snapshot.
B records stochastic bubble onsets, radii, damping factors, resonances,
chirps and durations. C records angular samples, pitch and renderer;
D records horizontal sampling and virtual elevation returns. E records
selected local steering angle/depth, not access to the global goal.

Each encoder event stores its scheduled source-sample onset. The writer
also records a delivered-onset event when that source sample appears in
a callback block; previous generated events can cross block boundaries.
Underflow is inserted silence, not inferred stimulus. Pending events
that never reach an output block are not presented as delivered.
Perception master traces include offset and geometry for each interval.
The static callback logs output padding separately as stimulus_frames.

## Audio

A final stereo PCM24 WAV is recorded per callback stream segment:
speech, ready cue, demonstration, forced-choice stimulus, response
tone, goal cue, feedback or navigation. This quantises the submitted
float32 samples to PCM24. A segment starts at sample zero; there is no
fabricated silence between separate PortAudio streams. If components
are enabled, spatial, speech and feedback stems are also quantised;
the navigation feedback stem is the difference after spatial mixing,
so they sum to final output within quantisation error. Legacy navigation
PCM24 and block journals remain available for deterministic replay.
Source asset masters, seed and gain are retained. Callback queues are
bounded; overflow or writer errors invalidate affected acquisition.
Audio is never synthesised or written to disk by the callback. The
recording is what the system submitted to PortAudio, not a microphone
recording and not guaranteed acoustic delivery.
