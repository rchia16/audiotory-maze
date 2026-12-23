# AudioMaze — Behavioural experiments aligned with CompNeuro

Implement a separate longitudinal study in the auditory-maze repository.
Preserve the supervised feasibility pilot. Use the accompanying
`CompNeuro_Experiment_Instructions.md` as the comparison specification.
This is an implementation brief. Numerical settings below are pilot
proposals unless identified as existing software defaults.

## 1. Scientific objective

Does practice reduce the attention needed to navigate by sound while
preserving the ability to respond to an unexpected change in a familiar
space?

Measure automaticity and flexibility in the same people at the same
visits. A participant may learn a route fluently yet fail to adapt.
Another may adapt accurately but still need deliberate interpretation.

The primary prediction is that the performance cost of a concurrent
task decreases with practice on familiar routes. The complementary
prediction is that people retain the ability to correct their path and
choose useful alternatives when the route changes. Test whether an
unexpected change temporarily increases the cost of divided attention.

Keep participant reports, cue combination and neural measures separate.
Navigation alone cannot establish a change in conscious experience,
recruitment of particular neurons or lower metabolic expenditure.

## 2. Preserve the existing software

Read AGENTS.md, README.md, the pilot, methods, acquisition, timing,
data schema and EEG documentation, and inspect the checked-out version.
Record the source commit and any departures from the v0.4.2 reference.

- Keep the existing pilot, demonstrations, A–E screening, practice,
  resume, export and acquisition checks working. Preserve old locks.
- Add an opt-in longitudinal mode with separate plans, data labels
  and reports. Never append research trials to an enrolled pilot visit.
- Keep main Python files at the root. Separate geometry, rendering,
  scheduling, movement, event recording and offline scoring. Do not
  import model code or implement CompNeuro training in AudioMaze.
- Preserve original map IDs, splits, assets and provenance. Store
  study settings and deterministic synthetic fixtures in version control.
  Store participant data outside the repository.
- Keep audio-only participant presentation, accessible speech, breaks,
  withdrawal controls and recruitment-independent accessibility checks.
  Co-design and pilot with blind and low-vision participants.
- Retain fixed study settings and the approved listening gain procedure.
  Do not reintroduce personal depth tuning. Validate channel order,
  audibility, clipping and timing. Preserve stereo level and timing cues.
  Render and hash speech banks before testing. No live network synthesis.
- Use separate fields, for example `audio_protocol=C`,
  `scan_spatialisation=pan`, `probe_id=FLEX1`.

## 3. Map the two investigations

| CompNeuro | AudioMaze counterpart |
|---|---|
| Experiment 1, supervised spatial inference | Stationary auditory judgements of local geometry |
| Experiment 2, goal-directed learning | Active navigation of familiar routes over repeated sessions |
| Training cost penalty | Model-only manipulation |
| Restricted evaluation resources | Concurrent memory task during navigation |
| Restricted refinement time | Separate response-signal test on complete sound clips |
| Frozen-weight evaluation | First encounter before feedback or repeated practice |
| Adaptation with learning | Repeated encounters after standardised feedback |
| Computational re-engagement | Event-related changes in performance under load, exploration and optional EEG |

The correspondences are functional analogies. Never label people as
having 75%, 50% or 25% compute. Human learning continues during testing.
No human measure directly counts model iterations or specialist calls.

## 4. Visits and exposure

Implement a configurable schedule. Keep the following stages distinct.

| Visit | Tasks |
|---|---|
| Familiarisation | Explain controls, demonstrate the selected sound and practise on separate layouts |
| Screening | Check hearing access, control use, sound comprehension, memory task and response timing |
| Instructed baseline | Stationary tests and early navigation after equal minimal exposure to the reference routes |
| Day 1 after practice | Repeat matched tests on fresh variants immediately after the first practice block |
| Week 1 | Test before refresher practice, then resume assigned training |
| Week 4 | Repeat before refresher practice, including unused changes and unfamiliar layouts |
| Retention | Proposed week 5 after seven days without practice, before any feedback |

At baseline, label first encounters with unlearned layouts as acquisition.
Use the first post-practice visit as the early familiar-route reference
for the main navigation contrast. Document failures to learn the route.
Do not exclude slow learners based on later performance.

Pilot three 15-minute home sessions per week for four weeks. Keep formal
probes supervised initially. Record actual exposure, active seconds,
trials, collisions, feedback, interruptions and time since last practice.
Report visits and cumulative dose. Compare models at corresponding
exposure stages without assuming a human week equals a training epoch.

Support the parent study's optional randomised active comparison arm.
Use matched sound recordings and timbre judgements, with similar timing,
responses and feedback. Include the same timbre variation in both arms.
Run the same assessments in both groups. Keep a record of exposure during
testing. The groups also differ in control over movement. Without a
comparison group, describe longitudinal change without attributing it
solely to training.

## 5. Stationary tests and perceptual experience

Reuse the screening renderer and response controls with independent
assessment stimuli. Do not recycle screening answers or training clips.

- Test side, width, forward depth and opening direction. Vary width and
  lateral offset independently. Balance response keys and correct sides.
- Add history-dependent probes. Use different approach sequences that
  end with the same local audio but require different spatial judgements.
  Verify identical final audio samples by hash. Include a history-free
  control and check that prior movement duration alone cannot solve it.
- Before suggesting any interpretation, ask “What did you notice?” and
  “How did you decide?” Collect separate ratings of effort, deliberate
  translation and experiencing an opening in external space. Preserve
  mixed reports. Protect free text. Use the same prompts across visits.
- Keep the parent cue-combination assessment as an independently
  enabled seated block. Test the learned cue alone, a localisable
  centre sound alone, both together and small conflicts. Compare
  combined precision with each person's better single cue at each visit.
  Validate masking and localisation before interpreting a null effect.
  Never use this reference sound to guide the navigation probe.

## 6. Manipulate resource availability during evaluation

### A. Primary intervention — concurrent memory load

Use a short spoken digit sequence held in memory during a fixed-duration
navigation segment. The sequence ends before spatial audio starts.
Keep navigation audio, action options, start state and goal instructions
matched. Give equal priority to navigation and recall.

1. Generate balanced digit lists and record list ID and seed. Use
   pre-rendered speech. Pilot a common low and high load, initially two
   and four digits. Check floor, ceiling and accessibility before locking.
2. Start each assessment segment from a standardised approach to a
   decision point. Pilot a 12-second retention interval. Place the
   decision within that window. Keep the interval identical across loads.
3. Stop movement at the end of the interval. If the local goal is reached
   early, wait silently until the scheduled recall cue. Never play speech
   over spatial cues. Record the actual retention interval.
4. Collect serial recall after movement stops using accessible keys or
   investigator entry. Record ordered responses, omissions, response
   times, exact-list correctness and proportion correct by position.
5. Include these conditions at early and late visits. Use a matched
   prelude and assessment duration for navigation alone. For memory
   alone, match the retention interval and use yoked, task-irrelevant
   playback to quantify interference from the audio itself.

| ID | Navigation | Memory task |
|---|---|---|
| NAV | Yes | None |
| DUAL_LOW | Yes | Low load |
| DUAL_HIGH | Yes | High load |
| MEM_LOW | No | Low load |
| MEM_HIGH | No | High load |

Use short segments for the primary dual-task test. Full maze runs have
variable duration and would confound memory retention with route speed.
Keep full-route success and efficiency as separate outcomes. Do not
interpret reduced navigation interference if recall deteriorates,
participants abandon recall, or performance reaches floor or ceiling.

### B. Secondary intervention — available decision time

Use stationary two-choice trials. Play the complete identical clip in
both timing conditions. After clip offset, issue a nonspatial response
signal at an unpredictable short or long delay. Use a common response
window relative to that signal. Pilot 250 ms and 1,300 ms delays and
check motor timing before locking values. Balance keys and trial order.

Log clip offset, cue onset, first key and all premature, late and missed
responses. Score correct on-time responses as the primary timing outcome.
Also report valid-response accuracy and compliance. Delay can change
memory and motor preparation. Keep this manipulation separate from
dual-task load and free navigation.

## 7. Environmental flexibility and automaticity

### Shared comparison protocol v1.0

Use this specification for the navigation comparison in both projects.
Keep the full computational sweep, stationary tests, training losses and
human experience measures as distinct analyses.

#### Conditions and trial families

Use `probe_id` values FLEX0–FLEX8 in plans, logs, scoring and exports.
Reserve C0, C1 and C2 for AudioMaze scanner designs. Keep the sound
mapping fixed for the main geometry tests.

| Probe | Condition | First response to score |
|---|---|---|
| FLEX0 | Unchanged familiar layout | Continue, explore or switch spontaneously |
| FLEX1 | Symmetric narrowing or widening | Maintain safe passage or adjust when required |
| FLEX2 | Asymmetric displacement of one boundary | Correct lateral position towards a feasible path |
| FLEX3 | Door introduced, compressed, expanded or displaced | Align with the opening or choose a feasible alternative |
| FLEX4 | Local obstruction | Avoid the obstacle and continue along the route |
| FLEX5 | Unfamiliar turning angle | Adjust heading into the new corridor |
| FLEX6 | Familiar route closes | Take a valid detour |
| FLEX7 | Beneficial shortcut opens | Choose the shorter available route |
| FLEX8 | Non-beneficial opening appears | Retain the better route or reject the alternative |

Train on stable L, M, W, S and U routes. Add branches where needed.
Use static variants first. Keep dynamic events in a separate stratum.
Hold out the exact modifications. A familiar parent may be practised.
For unfamiliar transfer, hold out whole families including reflections
and rotations. Test sound remapping separately in a familiar/new layout
by original/changed mapping design, including a timbre-only control.

Match each changed trial to a FLEX0 template by parent, approach, body
clearance, target, controller, time limit and sensory settings. Record
a common anchor and score gates. Balance side, order and variant across
conditions. Use fresh equivalent variants for each first exposure.
Keep feedback, retries, repeated adaptation and first encounters apart.
For immediate transfer, allow ordinary sensory and contact information
but no corrective coaching. Preserve within-trial memory. Freeze model
weights. Start relearning from a separate checkpoint copy with updates
enabled and record cumulative adaptation exposure.

- On FLEX1 and equivalent cases, maintaining course can be correct.
  Classify correction as unnecessary instead of assigning zero latency.
- Select FLEX2 instances requiring a lateral correction without a detour.
  Test both shift directions. Exclude impossible or trivial designs
  during fixture construction, before observing test behaviour.
- On FLEX6–FLEX8 verify alternatives with an offline planner using actual
  movement constraints. Match FLEX7/FLEX8 local salience, approach and
  opportunity. Require inferable downstream utility and a predeclared
  path-cost margin. Reject ties. Score unknowable choices as exploration
  only. Disable route guidance and prevent goal or rendering leaks.
- For dynamic changes, lock trigger, swept clearance and clock rules.
  Never move a boundary through the participant or agent.

#### Comparable evaluation cells

Use fixed-duration approach segments with a local goal beyond the
decision. Start from a standardised pose with matched approach history.
Pilot 12 seconds, then lock one duration and the same movement limits
for both projects. Score full maze runs separately. Full-route latency,
success and efficiency cannot replace the segment outcomes.

| Analysis role | AudioMaze | CompNeuro |
|---|---|---|
| Early | Day 1 immediately after initial practice | Prespecified early checkpoint after route exposure |
| Late | Week 4 before refresher | Final planned training checkpoint |
| Reference R | NAV | Unrestricted native execution |
| Challenge H | DUAL_HIGH | Prespecified feasible restrictive evaluation budget |
| Additional levels | DUAL_LOW, memory-only controls | Other budgets, refinement and specialist controls |

Use development runs to select and lock the early checkpoint and one
common absolute H budget before testing. Record the fraction, actual
cap and units. Verify that H limits optional work and permits a valid
action. If no such cap exists for an architecture, report the contrast
as unavailable. Report fixed-cost models separately at native cost.
Do not substitute an ablated or smaller model. Do not choose a budget
per test result. Human load has no numerical conversion to compute.

Require FLEX0 and FLEX2 in both R and H at both visits/checkpoints,
with matched controls specifically reserved for FLEX2 in each cell.
Keep paired FLEX7/FLEX8 opportunities. For direct comparison, replay
the eligible human design cells in simulation in addition to the full
sweep. Compare equivalent opportunity distributions and report input,
history or movement mismatches. Never force identical trajectories
after different actions. A first human encounter only approximates a
frozen-weight evaluation.

#### Shared outcome definitions

Let P(t,c,b) be the probability of reaching the local goal within the
locked interval at stage t, probe c and resource condition b. Use all
valid starts. Count timeout and behavioural noncompletion as failures.
Report technical failures, withdrawal, missing visits and retries
separately. Use matched FLEX0 controls for each contrast. Use the same
FLEX0 reference set in the primary contrasts and interaction below.

    D_R(t,c) = P(t,c,R) − P(t,c,H)
    D_F(t,b) = P(t,FLEX0,b) − P(t,FLEX2,b)
    A = D_R(early,FLEX0) − D_R(late,FLEX0)
    F = D_F(early,H) − D_F(late,H)
    I(t) = D_R(t,FLEX2) − D_R(t,FLEX0)
    J = I(late) − I(early)

- **Primary automaticity contrast A.** Positive means reduced dependence
  on the challenged resource. Require maintained or improved absolute
  performance under R and H. Check floor, ceiling and speed–accuracy
  trade-offs. In people also require preserved recall relative to the
  matched memory-only condition. In models confirm the cap was binding
  during development and report actual computation at each checkpoint.
- **Primary flexibility contrast F.** Positive means the FLEX2 penalty
  shrank under challenge. Require preserved FLEX2 success. A decline in
  FLEX0 alone cannot support improved flexibility. For a claim of
  preserved flexibility require a prespecified non-inferiority margin
  and adequate absolute performance. A null change is inconclusive.
- **Secondary interaction J.** Positive means the additional resource
  penalty on changed versus unchanged segments increased with practice.
  I(t) must also equal D_F(t,H) − D_F(t,R). This behavioural interaction
  alone cannot identify renewed computation.
- Repeat D_F and I separately for other probes with their own matched
  controls. Avoid averaging shortcuts, detours and local corrections.
  Report all component probabilities and differences in percentage points.

#### Planned shortcut contrast

    F_S = Pr(new branch given FLEX7) − Pr(new branch given FLEX8)

Score the first committed gate crossing among valid choices at each
stage and resource condition. Report both probabilities, subsequent
reversals and spontaneous switching on unchanged branching trials.
Report counts assigned, reached, committed and missed. Missing choices
are never correct rejections. Show bounds by assigning missing choices
to each extreme in opposite directions across FLEX7 and FLEX8.

#### Analysis and verification

Fit trial-level binary success models with stage, resource condition,
probe and their interactions. Estimate the contrasts above on the
probability scale with equal weights across matched templates. Account
for repeated observations within participant or independent training run
and for layout families. Include order and random slopes where estimable.
Use participant or run and layout uncertainty, never independent-trial
standard errors. Report 95% intervals, effect sizes and individual curves.
Analyse the two systems separately. Compare predicted directions and
patterns on held-out data without pooling people and random seeds.

For the shared navigation question, preregister A and F as the primary
pair. Use Holm correction at familywise 0.05 for the two improvement
tests per prespecified comparison. Predefine meaningful margins, minimum
success and preservation tests before confirmation. Account separately
for multiple model comparisons and other confirmatory outcome families.
Treat J and F_S as planned secondary analyses. Report uncertainty if
cells are sparse. Do not infer a mechanism from significance alone.

Use this synthetic scoring fixture in both repositories. Entries are
successes out of 100 valid starts per cell, unrelated to sample size.

| Stage | FLEX0 R | FLEX0 H | FLEX2 R | FLEX2 H |
|---|---:|---:|---:|---:|
| Early | 80 | 50 | 70 | 25 |
| Late | 90 | 80 | 85 | 70 |

Expected percentage points: A = +20, F = +15, I(early) = +15,
I(late) = +5 and J = −10. For 8/10 and 2/10 committed new-branch
choices on FLEX7 and FLEX8, expect F_S = +60 points. Always entering
or always avoiding gives zero. Test missing and infeasible cells too.

## 8. Schedule comparable tests without exhausting participants

Support the full FLEX0–FLEX8 by NAV/DUAL_LOW/DUAL_HIGH design. Use a balanced
incomplete schedule for people if the full crossing is too burdensome.
Reserve FLEX0 and FLEX2 under NAV and DUAL_HIGH within each person
at both early and late visits. Preserve paired FLEX7/FLEX8 opportunities.

A proposed engineering pilot per key visit uses 24 short segments.

| Probe set | NAV | DUAL_HIGH | Total |
|---|---:|---:|---:|
| FLEX0 matched controls | 4 | 4 | 8 |
| FLEX1–FLEX6, one of each | 6 | 6 | 12 |
| FLEX7 and FLEX8, one of each | 2 | 2 | 4 |
| Total | 12 | 12 | 24 |

Reserve one of the four FLEX0 controls per load for FLEX2.
Use the others for prespecified compatible templates. Do not calculate
a paired penalty for a condition lacking a matching control. Rotate
templates across lists or add controls before confirmatory testing.
Add memory-only controls outside this count. Pilot low load separately
or rotate it across balanced lists. This example tests feasibility.
One observation per changed cell cannot establish individual reliability.
Simulate precision, fatigue and recruitment before locking trial counts.

Generate fresh, difficulty-matched variants per load and visit. Rotate
assignment across participants. Avoid repeated exposure to the same
surprise. Counterbalance block order and provide breaks. Store the
planned and delivered order, including skipped trials and retries.

Test unchanged and modified familiar routes before remapping. In separate
blocks cross familiar versus unfamiliar layouts with original versus
changed sound mapping. Keep a timbre-only control. Test first encounters
without corrective coaching, then score repeated practice separately.
Keep mirrored and rotated relatives together in held-out splits.

## 9. Shared trial manifest

Exchange files through a documented schema. Include a small synthetic
fixture for every probe and a reference scorer. Neither repository
should require the other at runtime.

- Identity: schema version, study hash, seed, episode ID, parent ID,
  variant ID, family, split, pair ID, probe ID, subtype and exposure index.
- Geometry: units, axes, origin, heading sign, polygons before and after,
  body radius, start pose, goal, tolerance, trigger and choice gates.
- Dynamics: movement mode, velocities or step sizes, collision rules,
  timeout, event schedule and simulation clock.
- Sensory conditions: renderer version, protocol, spatialisation, range,
  scan timing, gain, contact feedback, guidance and goal-cue settings.
- Assessment: visit, training dose, task, load, response window and
  first exposure. Keep model budgets and human loads in separate fields.
- Scoring only: valid actions, branch utility, optimal path lengths,
  expected event location and scoring tolerances. Isolate these fields
  from agent observations and the participant-facing runtime.

Preserve AudioMaze's documented positive-left azimuth. Test sign and
unit conversions with asymmetric fixtures. Keep smooth and discrete
movement available. Match dynamics for direct comparisons. Label grid
approximations or mismatched input features explicitly.

Use the same machine-readable keys in both exports. At minimum include
schema_version, study_hash, episode_id, attempt_id, parent_id, variant_id,
pair_id, probe_id, subtype, exposure_index, phase, stage, resource_role,
human_load, model_budget, task, duration_s, outcome and timing_quality.
Code stage as early or late and resource_role as R or H for the
primary comparison. Keep additional stages and budgets explicitly
labelled. Use null for inapplicable fields. Use phase to distinguish first exposure,
relearning, retention and transfer. Hash the manifest and scoring version.

## 10. Record informative exposure and decisions

Extend native append-only acquisition journals and derived TSVs.
Preserve stable trial IDs and unique attempt, recording and event IDs.
Use source monotonic nanoseconds, audio sample offsets, stream anchors
and explicit units. Keep clocks separate across restarts.

| Event | Definition |
|---|---|
| layout_change | Time geometry actually changes, or variant activation for static trials |
| probe_anchor | Matched approach landmark in both variants and FLEX0 |
| first_informative_audio | First presented audio carrying discriminable evidence of the change |
| first_exploration | First qualifying scan, reversal or exploratory movement |
| first_correction | First sustained movement meeting a valid correction rule |
| route_commitment | First crossing of a prespecified branch gate in the travel direction |
| contact_start / contact_end | Start and end of one continuous contact episode |
| goal / timeout / abort | Distinct terminal outcomes |
| memory_present / recall_cue / recall_response | Secondary task timing and responses |
| clip_offset / response_signal / response | Stationary timing events |

For informative exposure, replay the same poses through the original
and modified geometry using identical renderer state and random draws.
Find the first meaningful difference in the spatial audio using a
pilot-validated criterion and minimum duration. Map it to the presented
audio clock, accounting for scan phase and buffering. Exclude speech
and contact sounds. Label estimated acoustic availability separately
from participant detection. Store criterion, method and timing quality.

FLEX0 has no change evidence. Use its matched anchor for event comparisons.
If no evidence was presented, flag the trial. Retain anticipatory actions,
contact-first responses, missed choices and censored latencies separately.
Never replace missing latency with zero or a timeout value.

Keep continuous pose, input, spatial observations, final audio and
clock records sufficient for replay. Preserve existing LSL integration.
Send time-critical markers online and export refined offline timestamps
separately. Never represent a retrospective estimate as a live marker.
Keep EEG optional and separate from behavioural eligibility.

## 11. Human measures supporting the shared contrasts

Apply section 7 to the first post-practice and week 4 segments.
For each load, compute memory cost as memory-only accuracy minus
dual-task accuracy with the same list length and interval. Use recall
by serial position as the principal memory check and exact-list accuracy
as a sensitivity check. Prespecify the acceptable decline. Do not select
trials for the navigation analysis by whether recall was correct.

Compare pre/post-anchor exploration and hesitation against matched
FLEX0 windows. Surprise and motor difficulty can also cause interference.
Plot success and recall across actual demands. Estimate timing thresholds
only when validated delays bracket the criterion. These do not estimate
computational operations. Retain week 1 and retention as separate tests.

## 12. Shared behavioural measures

| Measure | Scoring rule |
|---|---|
| Adaptation latency | First appropriate correction minus first informative observation |
| Decision latency | Route commitment minus first informative observation |
| Exploration | Count heading reversals, scans, pauses and backtracking separately before commitment |
| Collision rate | Independent contact onsets per metre travelled, with raw counts and distance |
| Completion time | Active time from start to goal, recording censoring and pauses |
| Path efficiency | Shortest feasible distance divided by actual distance on successful trials |
| Immediate transfer | First exposure to a fresh variant before coaching |
| Recovery | Change over repeated trials with matched feedback and exposure |
| Retention | First assessment after the no-practice interval before relearning |

Lock movement thresholds, minimum durations, gate locations and contact
debouncing in SI units. Count sustained contact once. Flag zero-distance
trials separately. For a dynamic layout, score the remaining path from
the change pose using the updated geometry or a time-aware reference.
Do not substitute straight-line distance or the pilot centreline ratio.
Report success alongside conditional efficiency. Flag impossible ratios.

Use trial-relative seconds in the comparison export. Preserve native
sample and simulation clocks. Record layout_change, probe_anchor,
first_informative_observation, first_exploration, first_correction,
route_commitment, contact_start, contact_end and termination reason.
For audio, map first_informative_audio to first_informative_observation.
For abstract input, compare observations at identical poses and noise
with and without the change using a locked observation criterion.
For the matched event window, anchor both variants to the same approach
landmark. Define first exploration by locked scan or reversal criteria,
correction by sustained valid movement and commitment by the first
directional branch-gate crossing. Do not score any route switch as a
correct response merely because the participant or model changed course.
Mark modality and avoid direct latency comparisons across unlike clocks
or cue definitions. Never use layout activation as sensory exposure.

FLEX0 uses the matched anchor for event windows and has no change
latency. Flag absent evidence, anticipation, contact-first responses
and non-required corrections separately. Right-censor absent required
responses at the last observed time. Report zero-distance collision
rates as undefined. Define switching as a departure from the practised
branch at a matched choice point with at least two feasible alternatives.
Score false shortcut rejection among committed FLEX8 choices only.

## 13. Analysis and prediction handoff

Apply section 7 in the spatial practice group. The parent study's
experience and cue-combination outcomes retain their own analysis plan.
If using a randomised control, estimate the between-arm differences
in A and F separately. Only those comparisons address the additional
effect of assigned training. Preserve allocation in the main group
analysis. Treat actual dose as exploratory.

- Fit trial-level mixed models with participant and layout effects,
  repeated-measure slopes where estimable, and trial order.
  Keep randomised group contrasts separate from exploratory dose effects.
  Account for censored latencies. Report uncertainty and individual
  trajectories. Trials are repeated observations within participants.
- Check whether performance is consistent with flexible automaticity,
  rigid route learning, effortful flexibility or insufficient learning.
  Allow inconclusive results. Avoid classifying people from sparse cells.
- Freeze the manifest, analysis code and prospective CompNeuro predictions
  before opening confirmatory data. Compare predictions on unseen
  participants and layouts. Include simple cue and motor strategies.
  Do not infer a winning mechanism from faster navigation alone.

## 14. Validation and acceptance tests

1. Run the existing test suite and pilot regression checks before and
   after implementation. Record exact commands and outcomes.
2. Verify deterministic planning, counterbalancing, intact parent maps,
   no held-out leakage, stable hashes and all nine probes.
3. Check reachability, swept clearance, unchanged controls and branch
   utilities. Test mirrored cases and invalid or unknowable shortcuts.
4. Replay identical fixtures in both projects. Check expected event
   order, headings, collisions, path lengths, first choices and metric
   values within documented tolerances. If the second repository is
   unavailable, supply fixtures and mark cross-project parity pending.
5. Test no change, anticipatory action, absent evidence, contact before
   correction, zero movement, timeout, audio dropout and interruption.
   Resume without relabelling a repeated exposure as a first encounter.
6. Verify that entering every opening and rejecting every opening both
   score zero selectivity. Perfect selective choice scores one.
7. Inject synthetic NAV/DUAL success of 80%/50% early and 90%/80% late.
   Expect costs of 30 and 10 points and a 20-point reduction. Inject
   impaired recall and verify that the automaticity claim is flagged.
8. Check real-device playback timing, speech isolation, optional LSL,
   sample continuity and clock drift. Mark unperformed hardware and BLV
   accessibility checks pending. Synthetic tests cannot validate either.

## 15. Deliverables and implementation order

First deliver a runnable vertical slice covering FLEX0, FLEX2, FLEX7 and FLEX8,
NAV, DUAL_HIGH, MEM_HIGH, early and late visits, replay and scoring.
Then complete the remaining probes, low-load assessment, stationary
timing, transfer, retention and optional EEG integration.

Provide the following with the implementation.

- Independent commands for plan preview, validation, synthetic run,
  supervised visit, resume, replay, export, acquisition QC and report.
  Document actual commands in README.md once implemented.
- Versioned settings, shared manifest schema, example maps, synthetic
  fixtures, expected scores and a field-by-field CompNeuro crosswalk.
- Operator guide, accessible participant scripts, break and stop rules,
  event dictionary, timing validation and known limitations.
- Trial, visit and group exports with raw denominators, missingness,
  QC flags, anonymised participant IDs and configuration hashes.
- Four aligned figures showing learning trajectories, dual-task cost
  with recall, flexibility by probe and event-aligned responses to change.
- Tests and a concise validation report distinguishing implemented,
  simulated, hardware-verified and participant-validated features.

Keep the existing pilot usable throughout development. Do not launch a
human study, alter enrolled visits or claim validation from software
checks. The final test is whether attention demands fall while useful
responses to new spatial information are preserved.
