# Data schema v1 for AML v0.4.2

Native JSONL: one JSON dictionary per line; all records include a
schema_version, visit_id, recording_id, event_id, sequence, stream,
event, code, monotonic_ns, recording_elapsed_s, clock_anchor_id,
lsl_time_s (nullable).
Trial-scoped records add trial_id, trial_index, attempt_id,
attempt_sequence. Sequence numbers are append order within recording,
not chronological order; use source monotonic_ns within one recording.

Example (values illustrative; actual full sample in examples):

```json
{"stream":"pose","event":"pose","x_m":1.2,"y_m":0.35,"heading_rad":0.0,"dt_s":0.0104,"actual_speed_m_s":0.0,"translation_command":0,"turn_command":0,"left_range_m":0.65,"front_range_m":3.2,"right_range_m":0.35,"pose_revision":5,"geometry_revision":0,"map_id":"L_000","movement_mode":"smooth"}
```

| Stream/file | Essential fields besides envelope |
|---|---|
| events | event/code, timing_source when meaningful, event-specific fields |
| input | key/source, press/release, exact source timestamp |
| trajectory | x_m, y_m, heading_rad, dt_s, actual_speed_m_s, actual_rotation_rad_s, held command, ranges, map/revisions |
| spatial_observations | segment_id, observation_sample, source_block_sample, rays, pose, map_id, scene_index or pose revision |
| audio_events | segment_id, cue, onset_sample, observation_sample; delivered_onset_sample only for actual sample mapping |
| audio_clock | segment_id, delivered_sample, frames, callback_monotonic_ns, portaudio_current_s, portaudio_dac_s, estimated_dac_monotonic_ns, underflow/status, source sample when available |
| audio_segments | segment_id/kind, source/checksum/gain on request; file/hash/frame count/rate/clock bounds/errors/components on close |
| clock_anchors | recording_id, visit_id, anchor_id, monotonic_ns midpoint, bracket_start_ns, bracket_end_ns, lsl_time_s |
| trials.tsv | completed planned step context, outcome/ratings/answers and existing behavioural measures |

Within a segment, use observation_sample to join encoder events to the
ray snapshot. Use source sample (generator clock) and delivered_sample
(callback clock) to map the audio events; do not assume equality if
underflow occurs. The final WAV frame index is delivered_sample+offset.
A segment is a stream, not necessarily an uninterrupted auditory visit.
Component WAV file sums differ from final PCM24 by quantisation, and
speech includes the locked gain plus selected visit gain. Missing or
invalid observations use null, never fabricated zeros. A numeric pose
LSL stream joins via recording_id metadata and sequence. Derived TSVs
retain nested fields as JSON strings, missing values as empty cells.

Visit layout is BIDS-inspired organisation only. The BIDS EEG
specification requires additional metadata, electrode/event files and
valid EEG recording formats; do not advertise AML output as a valid
BIDS dataset. XDF is the separate external recording. For longitudinal
analysis retain participant pseudonym, visit/stage labels and study
hash, preregister linkage across visits, and retain old locks. Do not
pool different speech banks or protocols silently.
