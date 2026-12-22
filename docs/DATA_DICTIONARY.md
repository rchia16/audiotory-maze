# Pilot records 0.4.2 (legacy fields and acquisition extension)

Participant/visit folders contain lock.json (SHA-256 over ordered steps,
study snapshot and visit settings), masters.json (SHA-256 by step),
stim_NNNN.wav (48 kHz float stereo before global gain), exposure.jsonl,
result_NNNN.json, navigation/ and reports/. Lock hashes detect accidental
edits. Keep data in controlled storage. The program does not encrypt files.
The operator sets one device and gain. Record physical levels separately.

- index is the zero-based step in the lock. exposure_index counts planned
  occurrences within mode and kind up to that step. Repeats and restarts
  appear in exposure.jsonl. sequence selects a Williams rotation/reversal.
- kind distinguishes brief, practice, perception, ratings, break,
  navigation, usability and final. Stage elapsed time includes waiting.
  Monotonic nanoseconds are host-relative. Use timestamps within one run.
- mode is the encoder, task is the geometry judgement, level is one-based
  difficulty index, delta is the unsigned configured difference or extent.
  values gives actual first/second distances or widths, signed offset or
  signed aperture extent (positive for left). Geometry is in lock.steps.
- answer and choice use 1=left/first and 2=right/second. Omission has
  null choice and latency. correct counts omission as false. early_events
  stores timestamp and key before the response request. response_time_ms
  uses the first in-window key. stimulus_request_ns and
  response_cue_request_ns are software requests. wav_sha256 identifies
  the unscaled trial master. Practice attempts are nested in attempts.
- Ratings and usability range 1–7, low to high. preferred uses encoder
  name. strategy is free text. Record without identifiable information.
- Navigation saves the original session snapshots, planned and effective
  config, events, delivered block logs and PCM24 recordings per attempt.
  Path length sums accepted translation. Distance from centreline is
  movement-weighted. Collision episodes group contiguous blocked ticks.
  blocked_translation_fraction divides blocked duration by translation
  command duration. Continuous reversals count sign changes after zeros
  are discarded. Discrete collision_fraction is blocked / attempted steps.
  duration_s includes failures. success requires arrival. timing_gap_s
  flags dropped held intervals. Remaining goal distance is Euclidean.
- door_signed_error_m is interpolated y at first forward mid-door crossing
  minus aperture centre. door_absolute_error_m is its magnitude. Missing
  crossing is null. turn_initiation_xy_m records the first heading at
  least 15 degrees into the intended turn. Early exploration can qualify.
  excess_rotation_deg is total absolute rotation beyond 90 degrees for
  bends or beyond zero for doors, floored at zero. pauses and pause_s
  count and sum gaps between actual movements above the configured
  threshold, including leading and trailing gaps and blocked intervals.
  movement_rest_ratio divides moving tick duration by remaining time,
  null for discrete or undefined values. These are descriptive proxies.
- A new visit stores an independent frozen configuration. Recovery
  retains completed results and restarts the unfinished step. Check
  aborted navigation attempts in nested records and errors in exposure.

## v0.4.1 contacts and C scan

- scan_spatialisation: centre, pan (default), hrtf. It records the
  frozen scan setting even for non-C trial rows.
- contact_onset/contact_end: logical attempt identifier, onset pose,
  translation command, movement sequence, monotonic_ns, end reason and
  duration in seconds. Discrete attempts are instantaneous; smooth
  durations include the interval until command change or accepted move.
- contact_cue_request: same contact_id, host request monotonic_ns,
  requested boolean, reason scheduled/cooldown/disabled.
- contact_recovery: first contact_id, duration_s until next accepted
  translation, cumulative rotation_deg during recovery, final pose,
  censored boolean if trial ended without accepted translation.
- contact_attempts, contact_blocked_ticks, contact_cues_requested,
  contact_cues_cooldown_suppressed: trial counts. contact_recoveries:
  list of recovery records, including censored intervals.
- boundary_contact_enabled: flag; contact feedback may be disabled
  without disabling behavioural logging.
- audio_blocks.jsonl contact_mix, spatial_gain, mixed_peak: applied
  fixed multiplier and post-mix digital peak. contact_starts: list of
  started cues with contact_id, monotonic request ns, delivered sample
  and estimated_dac_monotonic_ns; contact_dropped: callback rejects.
- contact_cues_callback_started, contact_cues_callback_dropped,
  contact_cues_not_started_at_stop, contact_cue_tail_unfinished:
  distinguish scheduling, output buffer submission and incomplete
  delivery. contact_request_to_estimated_dac_ms is an estimated latency
  list, not a measured acoustic timing. max_mixed_peak is digital FS.
- Existing collision_attempts (discrete), collision_episodes and
  blocked_translation_s (smooth) are retained; analyse with the new
  contact attempts and not as equivalent cross-mode collision counts.


## v0.4.2 acquisition extension

See DATA_SCHEMA.md for the versioned native journals, join keys,
trajectory fields, exact encoder observations and separate audio-clock
records. Legacy files remain for replay. Use ACQUISITION.md for the
BIDS-inspired directory structure and EEG_SYNCHRONISATION.md for marker
definitions. Previous schema examples are historical.
