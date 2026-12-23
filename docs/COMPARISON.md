# AudioMaze to CompNeuro comparison v1.0

Use [the JSON schema](longitudinal.schema.json) and the
[synthetic manifest](../examples/longitudinal/manifest.json). This fixture
selects the early NAV block of list 0 with its four dedicated controls,
preserves the original episode IDs and order indices, then hashes the
subset. It is an interchange example, not an executable visit lock.
The executable reference scoring functions are in longitudinal/score.py.
See tests/test_longitudinal.py and examples/longitudinal/expected.json
for the probability and motion checks. Cross-project replay is pending.

## Field crosswalk

| AudioMaze field | Corresponding simulation convention |
|---|---|
| schema_version | Shared v1.0 semantics, human producer label |
| study_hash | SHA-256 of study snapshot, including settings, code, map and HRIR hashes |
| manifest_hash | SHA-256 of plan excluding this key via config.digest |
| scoring_hash | SHA-256 of score.py, additional dependencies covered by study_hash |
| participant | Pseudonym, analogous clustering unit to independent run |
| arm | Assigned training group, separate analyses |
| visit_id | Unique visit, comparable to evaluation session |
| recording_id | Unique monotonic clock epoch per execution |
| episode_id | Stable planned episode across retries, qualify by participant |
| attempt_id | Unique acquisition attempt, null for undelivered |
| planned_order | Zero-based schedule index |
| delivered_order | Attempt position including skips and repeats |
| seed | Deterministic trial renderer seed, distinct from run ID |
| parent_id | Local reference or full parent, never sent to renderer |
| variant_id | Local geometry SHA-256 prefix, null outside probes |
| family | Layout grouping for uncertainty and held-out relatives |
| split | Original label or independent study_train, study_test, study_test_family |
| pair_id | Match on participant, stage, load and designated template |
| template | FLEX condition to which the control belongs |
| opportunity_id | Common approach and reflection for FLEX7 and FLEX8 |
| probe_id | FLEX0 through FLEX8, null elsewhere |
| subtype | Specific static change |
| exposure_index | Zero-based within scheduled practice or episode, plus previous attempts |
| first_exposure | False for repeats and resumed starts |
| retry_index | Previous attempts at this episode |
| phase | Acquisition, assessment, first exposure, transfer, retention or relearning |
| visit | Named human visit |
| stage | early and late for primary comparison, other stages retained |
| training_dose_s | Cumulative prior practice, null until aggregation |
| since_practice_s | Time since recorded practice, verify against visit calendar |
| resource_role | R for NAV, H for DUAL_HIGH in segments, null otherwise |
| human_load | NAV, DUAL_LOW, DUAL_HIGH, MEM_LOW, MEM_HIGH or null |
| model_budget | Null for people. Record actual caps and units in model data |
| task | Segment, memory, route, transfer, adaptation, timbre, experience or stationary task |
| duration_s | Planned segment or route limit, null for self-paced tasks |
| actual_interval_s | End of prelude to cue on submitted audio clock |
| response_window_s | Allowed seconds after signal |
| recall_window_s | Serial recall window, null without digits |
| list_id, list_seed | Hashed ordered list and reproducible shuffle |
| outcome | goal, timeout, presented, reported, skipped, abort, technical_failure, interrupted, withdrawal, missing or simulated |
| timing_quality | simulated, estimated_dac, scheduler_gap, failed or null |
| qc_pass | Native visit integrity flag, independent of optional EEG analysis |

Plan fields nested under geometry contain start_pose [x,y,heading],
goal_m, tolerance_m, body_radius_m, before and after polygons and obstacle
rings, gates, anchor_x_m and static trigger. Coordinates are metres with
radians counterclockwise from +x. At zero heading, +y is listener left.
Use world bearing = heading_rad + azimuth_deg × π/180. Full routes
use their own start heading. Preserve the entire parent polygon and
its orientation. Positive azimuth is left in the measured KEMAR bank.

Dynamics contains continuous velocities and integration limits, discrete
steps, the selected movement mode, rejected swept translations, timeout
and event schedule. The offline planner checks swept-disc feasibility and
goal tolerance over a **restricted** library of straight and bent paths.
Smooth candidates turn in place and traverse straight runs. Discrete
candidates use multiples of the original step and angle. Discrete tap
speed is unrestricted. The minimum is an approximation to the shortest
feasible path. Inspect impossible_ratio, and leave efficiency unavailable
for full-route geometries without an independent reference. No pilot
centreline ratios enter comparison scoring.

Sensory fields record C scan version, spatialisation, timing, range,
contact, gain, sample rate and disabled guidance and goal cue. Mapping
is stored on the trial. Geometry drives raycasts. Neither answers nor
target coordinates enter the scanner. Keep the scoring object private.
It contains actions, branch utility, path costs, landmarks, correction
direction and thresholds. The operator manifest includes answers and
digits. Strip privileged fields before any model observation. The
systems exchange designs and scores, never live states or code.

## Clock and event dictionary

The native acquisition v1 journals and clock fields in DATA_SCHEMA.md
apply. Longitudinal visits use longitudinal.json instead of the pilot
lock, plus attempts.jsonl with a start and final state per attempt.
An unmatched start indicates interruption. Keep the full native set.
The derived export joins on attempt_id. Segment-local sample zero and
recording-local monotonic_ns are distinct. Synthetic callbacks advance a
virtual sample clock. Their timestamps have no acoustic interpretation.
Filter segment_kind, since the general writer also emits onset and offset
markers for delay buffers. Compare the following in seconds from spatial
onset. Native live markers and refined offline estimates stay separate.

| Event | Definition |
|---|---|
| layout_change | Static activation at movement onset, also marked on controls |
| probe_anchor | First forward crossing of x = 0.75 m, interpolated offline |
| first_informative_audio | First qualifying offline RMS window on paired spatial output |
| first_informative_observation | Same estimate for the human audio modality |
| first_exploration | First qualifying scan or reversal before commitment |
| first_correction | Onset of sustained lateral displacement in the specified direction |
| route_commitment | First positive-x crossing of a predefined gate |
| contact_start, contact_end | Blocked bout boundaries with release debounce |
| goal, timeout, abort | Separate terminal markers. Behavioural timeouts are failures |
| memory_present | Scheduled start of digit slots after left padding |
| recall_cue, recall_response | Submitted cue and individual serial entries |
| clip_offset, response_signal, response | Complete clip end, signal and key events |
| missed | No observed choice, valid-window misses also in derived scores |

Unknown informational event names have pilot code 0. Use event names
and unique event IDs. The input journal contains all key edges. The
replay command checks submitted navigation PCM24 block by block. It
renders both geometries with identical pose, seed and scan phase,
excluding speech and knocks, applies the same spatial and listening gains
and finds the first 5 ms window above the proposed RMS criterion. The
window maps through delivered sample and estimated DAC timestamps.
It estimates acoustic availability. It cannot establish detection.
FLEX0 has no such estimate. A null latency stays null. Keep negative
latencies, absent evidence, contact-first and unnecessary corrections
distinct. Censor missing required events at last observation. Report
conditional Kaplan–Meier curves separately for eligible nonanticipatory
trials with evidence. Review timing flags before interpretation.

## Analysis contract

Use all first valid starts, regardless of recall. Retain retries and
technical or incomplete attempts separately. NAV and DUAL_HIGH use
controls reserved for FLEX2. Per-stage success is the goal proportion
among valid starts, with equal represented family weights for contrasts.
Each raw cell reports its denominator and pooled probability. A missing
matched control makes its penalty unavailable. Report full routes and
practice separately. Reached counts use the common approach landmark.
Shortcut selectivity uses committed choices only. Bounds assign all
missing decisions to opposite extremes. Review both choices and later
reversals. Switching alone does not establish useful adaptation.

* D_R is R minus H. D_F is control minus changed. A and F subtract the
  late cost from the early cost for unchanged D_R and challenged D_F.
* I is changed minus control D_R. J is late minus early I.
* F_S is new-branch probability for FLEX7 minus that for FLEX8.
* Effects are percentage points. The primary pair uses Holm adjustment
  at familywise 0.05. The empirical two-way cluster bootstrap reports
  percentile intervals and exploratory adjusted one-sided tail areas.
  It resamples people and layout families. Sparse support may preclude
  inference. The optional variational logistic mixed model includes the
  full stage × resource × probe interaction, order, participant and
  family intercepts, with extra participant slopes when replicated.
  Its probabilities average over crossed participants and layouts at
  mean order. Bootstrap intervals refer to empirical effects.
* Compare serial position accuracy and exact-list recall cost for each
  load. Check absolute performance, floor, ceiling, speed trade-offs,
  omissions and incomplete visits. Review acquisition flags separately.
  Uncertainty and meaningful non-inferiority margins must be settled
  prospectively. A null result does not show preservation.
* Keep held-out participant, layout and strategy predictions separate.
  The supplied report does not classify people, compare computational
  mechanisms or convert human memory load to computation.
