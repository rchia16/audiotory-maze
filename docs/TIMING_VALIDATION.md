# Timing validation and release gates

## Software validation

Run the tests, demo-check, speech-check, qc and validate-stimuli on the
target installation; use lsl-test and timing-test for the optional LSL
path. An XDF round trip with a real EEG inlet is a separate test.
Check sample count, PCM hashes, speaker order, clipping, status flags,
queue errors, time gaps and anchor brackets. Verify the speaker speech
rate and instructions with a supervised BLV accessibility check.

## Before any EEG data collection

1. Connect the experimental headphone output via an appropriate
   electrical splitter/attenuator or microphone to an auxiliary input
   on an independently calibrated recorder/EEG system. Use a technician
   familiar with isolation and input limits; do not connect unapproved
   circuits directly to a participant-connected EEG system.
2. Repeat ready, response and goal waveforms and transient stimuli across
   the actual audio device, buffer size, OS, observation and LSL settings.
   Retain raw timing capture and XDF. Measure actual acoustic/electrical
   onset vs estimated DAC onset in the corrected EEG clock.
3. Report median, IQR, 95th percentile absolute error, drift and missing
   events separately for each cue/device and before/after a sustained
   navigation run. Check the resulting error against the EEG analysis
   windows and preregister exclusion/acceptance limits based on the
   temporal hypothesis; do not infer a universal 1-ms tolerance.
4. Verify sustained 100-Hz nominal pose sampling, input, map switches,
   collisions, stationary intervals, all five protocol renderers,
   recovery after interruption, XDF stream coverage and native IDs.
5. Compare audio-only behaviour and visual operator overlays for
   accessibility and scientific consistency. Check SPL, cue salience,
   fatigue and task comprehension with BLV collaborators.

## Interpretation

Digital stimulus reconstruction and correct timestamp transport are not
measures of physical delivery, neural precision, metabolic efficiency,
automaticity or functional recruitment. EEG onset/cognition analyses
must account for correlated motor, sound, response and movement events.
Record hardware model, OS, audio driver, EEG settings, actual
calibrated SPL and timing validation release/decision separately.
