# Methods record — Auditory Maze Lab v0.4.2

19 December 2026. Implementation specification, not human results.
Use this scaffold with the exact saved session config, maps, plan,
and evidence ledger to prepare a publication. Original passive audio
parameters and adaptations are documented in reference_demo_methods.md;
the live code retains mappings but stochastic draw order and trial
termination differ. All sounds are generated, not authors' recordings.

## Virtual environment and task

Seated keyboard-based egocentric navigation in metric 2D polygons,
with optional interior obstacle polygons. Bundled original map bank:
60 maps, 12 each of L, M, W, S and U, original identifiers and
train (24), validation (6), test_parent (6), test_family (24) splits.
Add four straight corridor width/constriction maps and three
asymmetric or obstacle maps. Exact original L_000_r1 33 poses are
retained for offline replay, not prescribed during interactive trials.

Default start/target are first/last centreline vertices inset 0.35 m
toward adjacent vertex, with initial heading along first segment.
Plan can override start, heading and goal. Body radius 0.15 m.
Default smooth mode: hold up/down to translate ±0.60 m/s and
left/right to rotate ±60 degrees/s; release stops that command.
Opposing commands cancel; translation and turning can occur together.
Discrete mode retains ±0.25 m translation and ±30-degree rotation.
Smooth integration uses monotonic time and substeps of at most 10 ms;
translation uses mid-interval heading, heading wraps to [-π, π).
An interval longer than 100 ms while input is held is discarded and
held commands clear, preventing a delayed teleport; actual scheduler
gaps are logged. Timing is not guaranteed real-time.
In both modes a translation is rejected if the swept disc intersects
or leaves free space or crosses an obstacle; rotation can still occur. Success: target within 0.35 m and collision-
free swept segment to target. The pilot applies a 90 s timeout.
A synthetic knock marks blocked translation (see contact feedback below). Experimental audio ends on arrival,
timeout or abort; procedural cues are played separately.
Investigator view is disabled by default; no visual geometry for
participant sessions. Configure feedback consistently.

Ray intersection: for p+t*u(theta) and each polygon segment,
choose smallest positive t whose intersection is on the segment.
Positive egocentric azimuth is left. Encoders receive only a ray
range function; no map ID, target position, correct response or
global route. The action control reduces local ranges to direction
of highest smoothed clearance rather than a full geometry signal.

Stationary screening uses two response keys for side, width,
forward depth and local opening direction as documented below.

Navigation metrics are measured from event histories, including
time, paths, step attempts, collisions, total rotation, lateral
deviation and final distance. The straight-line lower-bound
efficiency is not shortest feasible path efficiency in a nonconvex
maze. Centreline ratio is a reference, not an optimality measure
(especially with obstacles). See DATA_DICTIONARY.md.

## Audio signal path and calibration

48,000 Hz, 2 channels, 50 ms render blocks (2400 samples).
Synthesis and overlap-add in float64; output via sounddevice
PortAudio Float32 stereo. Producer queue up to 3 blocks, using
latest immutable pose/map snapshot. Callback copies blocks,
stamps timing, substitutes silence for the spatial stream on underrun,
and overlays a precomputed contact sound during navigation; no disk I/O.
Software-delivered waveform optionally recorded 24-bit PCM.
Sample scheduling uses integer sample counts independent of GUI
polling (~20 ms). There is no hard real-time guarantee; queueing
can introduce ~150 ms of stale inputs plus driver/hardware and
encoding-specific latency. Record actual timing with loopback.

A/B use linear interpolation of measured normal-pinna horizontal
MIT KEMAR HRIRs (Gardner & Martin 1994), 72 azimuths, fixed common
normalisation by largest absolute-sum across filters; original 44.1
kHz resampled polyphase 160/147 to 48 kHz, 558 taps/ear.
ITD and ILD preserved; no ear-wise normalization, personalized
HRTF, measured reflections, direct head-tracking or elevation HRTF.
C defaults to equal-power pan over ±50 degrees; D/E pan over ±90 degrees:
p=clip(theta/90,-1,1); gL=sqrt((1+p)/2), gR=sqrt((1-p)/2).
Positive azimuth left.

Constant per-mode gain from earlier demo retained in default config;
reference_calibrated.json independently calibrates streaming code.
3.65 s reference at 1 m for every requested ray (E alternates
uniform depth and linear 0.4–3.5 m angled field each 350 ms);
seed 20261217. Target RMS -30 dBFS (0.0316228), across both channels.
No per-ear, per-trial or geometry-wise normalization. Output gain
1.0; fail-safe cap ±0.95 with clipped samples explicitly logged.
Digital target is not acoustic SPL, subjective loudness or equal
information capacity. Perform physical level calibration and
psychophysical screening; trial QC failures must be retained.

## Procedural auditory cues (non-spatial; outside trials)

Identical stereo sine-wave sequences signal readiness and successful
goal arrival. Ready: two 660 Hz tones of 120 ms separated by 80 ms.
Goal: 523.25, 659.25 and 783.99 Hz tones of 120, 120 and 320 ms,
respectively, separated by 70 ms. Each tone has 12 ms raised-cosine
onset/offset ramps; each cue includes 25 ms leading and 50 ms trailing
silence. Default peak 0.06 full scale, multiplied by global audio
output gain, with no directional or distance variation. Total
waveform duration 395 ms (ready) and 775 ms (goal). Sequential
goal then ready uses an additional 250 ms inter-cue wait after
stream drain; host scheduling and device delays are variable.

Play ready before the first and each actual next trial, goal only
after a successful navigation outcome and after experimental audio
stops. A final success has a goal cue but no ready cue. No goal
cue for error, timeout, abort or stationary response. The application
locks trial start until cue playback drains, with retry after
failure. Cues never enter trial PCM, sonification or trial duration.
Cue stream start/drain are software timestamps, NOT measured
acoustic onset/offset. Separate session-level logs and WAV assets
retain exact patterns, hashes and trial associations, with failures
or disabled cues explicitly logged. See DATA_DICTIONARY.md.
The goal cue reveals terminal success (not a guidance signal);
advertise this contingency in participant instructions and keep
it consistent across conditions. For no-feedback studies disable
procedural cues, or explicitly revise the cue protocol. Actual
headphone SPL and temporal perception require bench and participant
validation. This procedural design is a software choice, not part
of the five literature-derived encoding algorithms.

## Conditions and complete parameters

See config/default.json for all editable numbers. The following
specifies mathematical mappings and scheduling conventions.

### A — Foveated active depth probe

EyeCane narrow active sampling (Chebat et al., 2015), ecological
spectral/gain depth cues (Maimon et al., 2024), and central cue
prioritisation (Zhu et al., 2023) motivate this proposed hybrid.
Not an established multiray protocol.

87 ms fixed seeded noise per 100 ms slot, 180–15000 Hz second-order
Butterworth bandpass, normalized to carrier max sample, 8 ms
raised-cosine edges. Directions 0, ±5, ±10, ±15, ±30, ±50 degrees.
Three-slot triplet k: centre, inner[k mod 6], then outer[k//2 mod 4]
if k even else inner[(k+3) mod 6]. Inner = [5,-5,10,-10,15,-15];
outer = [30,-30,50,-50]. Centre repeats 300 ms; KEMAR bearing.
Clamp x=clip(d,0.4,3.5). Interpolate ln(fc) at (0.4,24000),
(1.95,5000),(3.5,800) m/Hz, Q interpolated 1/1/0.7;
RBJ low-pass filter fc capped 0.49*fs. Gain=0.4/x.
Cutoff/Q anchors drawn from Maimon speech-based mapping; distance
anchors, inverse gain, carrier and schedule are design choices.
EyeCane originally encoded intensity/pulse rate differently.

### B — Sectorised liquid texture

Spagnol et al. (2018) fluid synthesis, originally uniform 3x5
image sectors with elevation-dependent bubble radius. Live 9
horizontal unequal sectors [-60,-35,-20,-10,-5,5,10,20,35,60]
degrees, 1-degree rays at bin centres. Update stats every 350 ms.
rho=fraction of rays <=3.5 m; dbar=mean hit depth. No hits -> silent.
lambda=500*rho^2 events/s, Dmax=(1-dbar/3.5)^2.
Bernoulli p=lambda/fs; radius r uniform 1–5 mm, D uniform [0,Dmax].
f0=3/r, zeta=0.13/r+0.0072/r^1.5.
Pressure = D*r^1.5*exp(-zeta*t)*sin(2*pi*f0*(t+0.5*s*t^2)),
s=0.5*zeta if D>0.5 else zero. Duration min(7/zeta,0.22 s).
Probability units corrected to event per sample. Sum bubbles
at sector centre before KEMAR convolution (linearity); overlap-add
retains tails. Vectorized stochastic draws differ from original
demo RNG ordering. Angular density substitutes for pixel occupancy,
no elevation.

### C — Serial range scan

Meijer (1992) vOICe serial scanning principle. Original encodes
vertical image position as pitch, brightness as amplitude. Here
pitch is range, a proposed adaptation.

Freeze 11 rays each 500 ms sweep. Left to right +50 to -50,
direction list [50,30,15,10,5,0,-5,-10,-15,-30,-50].
Onset = 0.01+0.48*(50-theta)/100 s. 20 ms sine, 8 ms ramps.
x=clip(d,0.4,3.5); f=500*10^(1-(x-0.4)/3.1) Hz.
C0 is diotic, C1 adds equal-power stereo pan and C2 uses measured generic KEMAR HRIRs. Angle remains encoded by time in all three. Retained snapshot throughout sweep;
last scheduled tones can be cut by trial termination.

### D — Stereosonic click–pop

Massiceti et al. (2018), reported 900 rays, 90x90 degree field,
1.75 s click cadence, 3 m limit. In our 2D maze assume infinitely
tall walls; 30x30 angle centres -43.5..43.5 degrees 3-degree pitch.
Range d3=d2/cos(elevation); return only if <=3 m.
6 ms seeded broadband Hann-windowed click, gain 18.
Each accepted pop delay=0.45*d3 s, gain=0.35+0.65*(1-d3/3).
Pop waveform sin(2*pi*(690*t-1700*t^2))*exp(-t/0.011),
55 ms duration, 1.5 ms edges. Stereo pan by azimuth.
Original numerical delay/gain curves and carriers unavailable;
these values are reconstruction choices. No floor/ceiling,
BRIR or wave propagation. Time-stretched distance coding,
NOT natural physical echolocation.

### E — Traversable-path action control

Hu et al. (2020), section 3.4 Table 3. 59 horizontal rays
-29..29 degrees, 1-degree spacing, cap 3.5 m. Seven-point
moving-average smoothing edge padded. Bearing a of maximal
smoothed clearance; near-ties choose closest forward. Update
350 ms. Flute bearing=3a, pitch 440*2^(abs(a)/30) Hz;
phase continuous, harmonics [1,0.17,0.05], 18 ms edges at update.
Gain dB piecewise linear: (-30,0),(-10,-20),(-5,-70),
(5,-70),(10,-20),(30,0). Drop only |a|<10 degrees:
gain (-10,-70),(-5,0),(5,0),(10,-70); inter-onset interval
(1.5 m,0.5 s),(2 m,1 s),(3.5 m,2 s), held at endpoints.
Drop sin(2*pi*(520*t+3200*t^2))*exp(-t/0.02), 80 ms, 2 ms
edges. Fractional event phase carried, reset during steering.
Local clearance substitutes for original RGB-D ground curve;
synthetic flute/drop rather than original samples. Not full
spatial representation, no lateral-estimation trials.

## Perturbations and timing

Geometry independent of sound mapping: original map variants,
explicit poses, static obstacle or time-based map switch with same
centreline. Invalid new body or goal pose aborts; no teleport.
Actual switch time and audio pose revision logged. Already queued
sounds/returns may remain. Reverse_depth maps clamped d to lo+hi-d,
preserving bearing and presence/density: A/C 0.4..3.5 m, B mean
hit depth 0..3.5 m, D accepted return depth 0..3 m. No E remapping.
Reverse is an experimental perturbation, not matched discriminability.

Session copies config/plan/map specs; software/HRIR hashes and
Python/Numpy/SciPy versions, trial-specific seeds and pseudonym.
Input time = perf_counter_ns; trial start after playback startup,
first estimated DAC time logged separately. PortAudio estimate =
callback monotonic now + DAC time - stream current time.
Neither estimate establishes physical acoustic onset. Block logs
give source and delivered sample indices, pose, revision, event
onsets, clipping, underflow and timing. For delayed events translate
source sample into its delivered block; don't use generation time.
B stores aggregate rates/counts, deterministic reconstruction uses
original seeds, config, code and block poses. PCM records software
buffers delivered to PortAudio, including possible final scheduled
buffers aborted before physical output. EEG triggers, physical
timing loopback and MRI validation not implemented.

Software cannot establish metabolic expenditure or neural mechanism.
Compare learning, retention, transfer and dual-task interference
experimentally; the latter requires additional implementation.
Separate improved mapping decoding, motor strategy, spatial
representation and perceptual automaticity. No participant results.



## Pilot design and configuration

The supervised study uses a fixed identity mapping with exponent 1,
standard digital synthesis and a single recorded comfortable gain.
All participants encounter A–E. The ten five-condition Williams
orders rotate and reverse the sequence to balance first-order carryover
over a complete set. A single scripted 30-second demonstration precedes
one feedback practice item in each protocol block, with optional replay
and one repeat after an error. The 108 scored responses have no accuracy
feedback. Five 1–7 ratings follow each block. After a rest, navigation
uses the sequence offset by three modulo ten. One doorway and one
right or left bend per protocol have 8 m reference paths, 2 m nominal
corridors and 1 m door openings. Door centres and corner positions
vary with sequence and mode. Five positions and two mirrors per task
are balanced across the ten sequences. Door trials always precede bends.
Extra navigation repetitions cycle variants. Usability follows each
protocol. Preference and verbal strategy are recorded last. These
choices are provisional. No individual mapping optimisation occurs.
The bundled master engine, visit metadata, plan, pre-gain stimuli,
application version, source hashes and HRIR are retained. Pilot geometry
files are example exports. Generator code defines the actual scenes.
Only the navigation task uses the interactive audio engine. In
stationary judgements pre-rendered signals are played using sounddevice.

## Geometry, trial generation and acoustic checks

The listener faces +x at (0,0). Positive y points to the listener's
left. All units are metres except the angular opening extent in degrees.
Only the ray callback is supplied to the unchanged identity encoder.
The observer is stationary. Tasks use two possible responses.

| Task | Standard levels | Geometry and answer |
|---|---|---|
| side | 0.40, 0.25, 0.10 | Move the midline of a 2 m corridor by the specified magnitude. Choose nearer wall. |
| width | 1.00, 0.60, 0.30 | Compare widths c ± difference/2 at constant 5 m forward clearance. Choose wider interval. |
| depth | 1.00, 0.60, 0.30 | Compare frontal radii c ± difference/2. Choose nearer interval. |
| opening | 30, 20, 10 | Mirror an opening with inner edge 11° from centre, wall plane x=2, recess to x=4. Choose side of opening. |

Level indices specify order in the JSON. Labels easy to hard are
hypotheses. Generate an even number R of repetitions per level.
The scored count equals R times [4(side levels + width levels) +
5(depth levels + opening levels)]. R=2 gives 108. Each level balances
answers 1 and 2. A paired trial shares the same seed across intervals.
Reference centres alternate with (zero-based level + floor(rep/2))
modulo the number of centres. Default width centres are 1.85, 2.15.
Depth centres are 2.10, 2.30. At R=2 there is one centre per level,
so level and reference are partially confounded. Use four repetitions
to cross both centres within each level. Avoid interpreting a fitted
slope from the feasibility screen.

A flat end wall initially produced identical steering cues at different
depths. The final depth surface is the front half of an ellipse with
fixed lateral radius 1.35, sampled at one-degree increments. Its
forward radius varies within [1.5,3] so E stays aligned and drop
intervals can differ. Shape curvature co-varies with depth. E therefore
provides restricted forward clearance information. An initial narrow
opening between scan bearings also produced identical C stimuli.
The revised aperture spans 15° eccentricity at all default extents.
These changes modify task geometry while leaving synthesis unchanged.
Side and width are omitted for E. The opening is a local recess and
does not establish passage to a distant goal.

For each task, level and reference pair, render the two alternative
scenes using matched seeds 53, 77 and 95. Inspect exact equality,
silence, digital RMS per scene, RMS difference, finite samples, peak
and clipping. The validator flags equality or silence and stops on
clipping or invalid geometry. The actual session also pre-renders
its own seeded waveforms. These checks detect gross failures only.
Inspect large level differences, temporal cues, sensor saturation
and salience by ear. A nonzero difference need not be audible.
The validator does not estimate human thresholds or equalise loudness.
In E, pitch, gain and pan vary with direction. The smallest opening
can yield the most audible flute. Do not assume monotonically
increasing difficulty without human results.

Intervals are configured in 50 ms increments, at least 1.75 seconds.
Default 3.5 s supports two D snapshots and seven C sweeps. C's final
20 ms tone starts at 3.49 s and its last 10 ms are truncated at the
window boundary. The same fixed cutoff applies to other sound tails.
The 0.5 s silence separates two intervals. The uniform jitter of
0.75–1.25 s follows scored responses before the next spoken prompt.
RT is measured from the host request for the response tone. Actual
sound onset requires loopback. Decisions can begin well before this
request. Check latency and keyboard auto-repeat on the target device.

The data record can support a later psychophysical design. Prior work
on interval bias (Yeshurun et al., 2008, doi:10.1016/j.visres.2008.05.008)
motivates checking order. Wichmann and Hill (2001,
doi:10.3758/BF03194544) discuss fitting and sampling considerations.
Neither validates this pilot dose or auditory geometry.

## Analysis plan for feasibility

Use python run.py report --data ROOT --out REPORTS. Specify either one
visit or a directory containing visits. The command writes per-visit
and pooled CSVs separated by configuration hash. Review visits.csv
first. Do not count repeat visits as independent people. Avoid pooling
separate stages or different gains/modalities without review. Assess
completeness against the ordered lock. Keep interruptions and timeouts.

Primary descriptions are accuracy by protocol and task and proportion
completing each navigation geometry. Accuracy includes omissions as
incorrect. Report omissions separately. Compare conditional accuracy
excluding omissions as a sensitivity check. Coded 1 means left or first.
Tabulate response bias by answer, interval order, level, protocol order
and exposure index. A 0.5 chance rate assumes a response. Report median
post-cue RT on correct trials with original distributions. Review early
presses separately. Accuracy and latency may trade off. Wilson 95%
intervals in CSVs describe binomial trial counts only. Repeated trials
are correlated. Use participant-clustered uncertainty for formal cohort
inference. Six judgements cannot reliably rank individual protocols.

Compare doorway crossing error, timeouts, path, blocked time and
correction proxies. Report time with censoring distinguished. The
summary median includes timeouts. Examine technical gaps and failed
attempts in source logs. Condition-specific ratings are exploratory.
Inspect raw distributions, ordinal medians and strategy text separately.
Record exclusions before reviewing comparative results. Keep all raw
rows. No automated winner, latent-state estimate or metabolic inference.

Separate navigation skill, explicit comprehension and spatial transfer.
Motor economy can reflect practice or conservative movement. E carries
local action guidance and some distance information. It is an imperfect
control for spatial knowledge. Plan matched-information follow-up
experiments using held-out geometries, transfer after remapping and
dual-task or retention probes. Formal learning requires a separate
prospective analysis, sample-size justification and preferably new
participants. Screening itself creates exposure.

## Pilot records 0.4.1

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

## v0.4.1 contact feedback and scan rendering specification

All settings in config/default.json are study-wide, not participant
calibration. The pilot remains A–E, with C1 selected before enrollment,
108 scored forced choices, 5 practice judgements, 10 navigation trials,
and 140 planned steps. No comparison experiment was added. A separate
investigator practice command permits any map and chosen C renderer.
All pre-existing ready and success cue synthesis is unchanged.

### Boundary contact

A successful rotation is allowed even if a translation is blocked.
The knock indicates a rejected swept-disc translation, not proximity,
wall bearing, obstacle category, or a measured physical collision.
A 100 ms diotic damped-resonance waveform is synthesized at 48 kHz.
Its mono signal before normalization is:

    y(t) = exp(-t/0.024) * sum(a_i * sin(2*pi*f_i*t))
           + 0.18 * exp(-t/0.007) * N(0,1)

where frequencies are 310, 830, 1470 Hz, amplitudes 1, 0.48, 0.24,
NumPy default_rng seed 4101, linear attack and terminal taper 2 ms.
Normalize the entire mono waveform to peak 0.18 FS, multiply by the
session output gain, and copy to both channels. At pilot gain 0.5
the cue peaks at 0.09 FS; these are digital amplitude units, not SPL.
The resonant transient is intentionally unlike the ready double tone
and goal melody; it is designed to be noticeable, not validated audible
or comfortable. Assess masking, startle, detection and interpretation
with each protocol/headphone before participant use.

For smooth movement, the first blocked nonzero translation command
starts a contact bout. Holding the same blocked command does not
repeat the cue. Releasing or changing the translation command, timing
gap, focus loss, successful translation or trial end closes the bout.
A new blocked attempt may trigger another knock only when at least
250 ms have passed since the previous request. Suppressed attempts
do not queue a delayed knock. Discrete blocked translation actions
each form a new attempt subject to the same cooldown. Rotation alone
does not trigger a knock. A recovery interval runs from the first
blocked attempt until the next accepted translation, including pauses,
retries and rotations; it is right-censored at trial termination.

With boundary_contact.enabled true, every live navigation audio block
(including unaffected blocks) receives a constant spatial gain of 0.75.
The callback adds the precomputed knock to both channels at the next
available callback block start, with carryover into following blocks.
Given the spatial ceiling 0.95 and cue peak 0.18, combined worst-case
peak is 0.75*0.95+0.18 = 0.8925 FS at gain 1.0. No per-ear normalization,
AGC or replacement of depth audio; no extra cue latency from the
producer's three-block queue. A spatial underrun substitutes zeros for
that stream, but a knock may still be mixed. Callback overlap requests
are dropped and logged, not mixed concurrently. Actual physical latency
and headphone SPL require hardware measurement. When disabled, contact
behaviour is still logged; spatial gain returns to 1.0. Stationary
screening and passive demonstrations have no contact mix except the
explicit contact demonstration set.

Digitally scheduled requests and callback starts are separate records.
Application event times are monotonic ns, not EEG triggers. In
audio_blocks.jsonl the contact start includes contact_id, request time,
delivered sample index and estimated DAC ns. The callback records
dropped requests, spatial_gain, mixed_peak and mix flag. On stop,
pending requests and any incomplete knock tail are flagged. As in prior
versions, the WAV records PCM24 quantized software output buffers;
final aborted buffers may not be acoustically delivered. Replay uses
logged block-level contact starts and reconstructs the same mix, even
across a spatial underrun. Review contact delivery alongside audio QC
rather than equating a scheduled request with a heard sound.

Collision audio has precedent in virtual EyeCane navigation
(Levy-Tzedek et al., 2016, https://doi.org/10.1371/journal.pone.0151593)
and blocked-movement error tones in virtual echo-acoustic navigation
(Dodsworth, Norman & Thaler, 2020,
https://doi.org/10.1016/j.cognition.2020.104185).
The waveform, cooldown, mix and bout definitions here are new design
choices, not replicas. The knock provides binary action feedback,
which may permit wall following without decoding geometry. Therefore
report contacts and recoveries and investigate transfer to cue-free
navigation in later mechanistic work. The cue is not a metric-depth
measurement. Discrete contact counts cannot be equated to raw smooth
blocked ticks; durations and attempts should be reported separately.

### C0, C1 and C2 spatial representation

For all variants, panning or filtering follows the same 11 bearings,
snapshot time, pitch-depth equation, tone length, ramp, seed and master
gain. C0 duplicates the mono waveform with 1/sqrt(2) per ear, preserving
v0.4.0 PCM. C1 (default) uses p=clip(theta/50,-1,1), left gain
sqrt((1+p)/2), right gain sqrt((1-p)/2). Thus positive angles pan left.
The sum of squared gains is one; energy is preserved per isolated
tone, not necessarily over overlapping tones or perceptual loudness.
C2 convolves each tone with the interpolated horizontal KEMAR HRIR for
its sampled bearing, retaining filter tails in the pending buffer.
The same fixed gain is used, not per-variant loudness normalization.
C2 can add angle-dependent spectral cues and energy changes; generic
HRIRs are not individualised and panning is not full binaural rendering.
The vOICe time and stereo scan motivate C1 as a candidate; its original
pitch maps elevation, not distance (Meijer 1992,
https://doi.org/10.1109/10.121642; Graulty et al. 2018,
https://www.reed.edu/psychology/scalp/assets/journal-articles/Graulty_etal_2018_JCogNeuro.pdf).
No superiority claim is made. C1 is the approved engineering default.

Static perceptual stimuli do not contain knock feedback. The same
chosen C mapping is used for C's spoken instruction, brief WAV/video,
forced choices, and live navigation. Study hashes freeze the renderer,
source, speech, stimulus assets and settings; selected spatialisation
is explicit in visit result rows and nested navigation summaries.
C0 historical media remain byte-identical and retain original source
and configuration hashes under reference/v0.4.0/. New C1/C2
demonstrations and all contact demos are generated from the actual
encoder, aligned at 60 fps to 800 audio samples per frame, with
visual event persistence to aid interpretation. Lossless PCM24 masters
are accompanying assets; AAC video streams are for illustration.

## v0.4.2: behavioural, sensory and audio acquisition

The pilot design, movement physics and five sound encodings remain
unchanged. Speech is synthesised before enrollment using Edge TTS with
globally configured voice, rate, pitch, volume and gain; the immutable
bank manifest contains exact transcripts, durations and hashes.
The locked bank identifier and study settings accompany each visit.
The participant may choose only the previously approved listening gain.

Continuous pose is sampled at nominal 100 Hz including stationary
periods; actual timestamps and integration events are retained.
Encoder observations are the exact returned ray depths at generation
time (listener-relative angles, world pose, sample indices and map
revision), and the source cues and realised output sample mapping are
recorded separately. Every audio stream is captured as stereo PCM24
at the 48-kHz callback sample rate; optional spatial, feedback and
speech stems are additive to within PCM24 quantisation. The original
navigation replay records are preserved. No time gap between distinct
streams is represented by artificial silence. For perceptual tasks the
response window uses the estimated response-tone DAC time when available,
and records the software request time and actual keyboard timestamp.

A parent-owned acquisition writer maintains stable LSL outlets during
each recording, including the navigation subprocess. It retains a
bracketed pairing of the monotonic and LSL clocks and explicit event
timestamps with immutable visit/trial/attempt/segment identifiers.
The optional EEG stream and XDF are acquired externally in LabRecorder.
Native acquisition is independent of LSL availability. Required LSL
errors invalidate the recording. PortAudio callback times and estimated
DAC times do not establish physical acoustic onset; perform local
physical loopback before EEG-based timing inference. See the accompanying
data schema, acquisition and timing documents for exact fields and
procedure. This infrastructure enables future hypotheses on spatial
representation, not evidence for recruitment or automaticity by itself.
