# Longitudinal engineering protocol v1.0

This is a separate AudioMaze study. The supplied proposal settings are
unvalidated. These commands do not enrol anyone. See the primary brief
in documentation/AudioMaze_Experiment_Instructions.md and the existing
PILOT, METHODS, ACQUISITION, EEG_SYNCHRONISATION and TIMING_VALIDATION
documents for the underlying equipment, sound design and provenance.

## Installation and release checks

The pilot hashes every root Python file. The longitudinal modules live
together in one directory to keep the pilot source set unchanged. Run
`python -m longitudinal` from the root. Use the pilot environment.
Copy config/ as a unit. Use the global --settings option before the
subcommand on every new run. Keep the pilot defaults for gain, depth,
sample rate, 50 ms blocks and measured KEMAR assets. Select one scanner
in default.json and one movement mode in pilot.json. Set the study
schedule and thresholds in longitudinal.json. Only final PCM is supported
in this mode. Configure acquisition.json and lsl.json before freezing.

1. Use the README pilot regression commands. Run longitudinal validate
   and inspect plan JSONs for every assigned sequence. Freeze code, maps,
   source and plan hashes, settings, allocation, speech, prompts, margins,
   exclusions, analysis and prospective model predictions separately
   before any confirmatory data access. Archive the environment too.
2. Prepare digits 0.wav through 9.wav with the bank command or an approved
   offline recording. Use 48 kHz mono PCM16, at most one second each.
   The bank command creates a new directory, voice label and SHA-256
   inventory. Imported recordings need their own licence and provenance.
   The visit checks wave format and non-silence, verifies bank.json when
   present and locks all ten hashes. Each recording is duplicated to
   stereo at gain 0.5 before the common listening gain. No synthesis runs
   during trials. Inspect timing, intelligibility, tails and loudness.
3. Before recruitment, arrange co-design and checks with blind and
   low-vision collaborators. Obtain institutional approval and accessible
   consent before any human use. Arrange a trained reader. The reader
   speaks the prompts below between trials. Keep the operator terminal
   and transcription dialog private. The keypad window contains no map.
4. Check device index with `python run.py devices`. Verify channel order,
   audibility of both sides, physical level, scan direction, speech,
   knock and signal with the actual output. Follow the supervised gain
   procedure in PILOT.md. Use one of 0.5, 0.75 or 1.0 across visits.
   No personal depth adjustment. Verify keypad repeat and focus handling.
   Use --device INDEX at visit and resume. Log physical settings, breaks,
   consent, intervention and deviations separately in approved storage.
5. Run timing and LSL checks per TIMING_VALIDATION.md. Inspect loopback
   onset, drift, speech isolation, queued audio at goal, key latency,
   actual retention, response-signal delay and dropout. LSL is optional.
   For required LSL start LabRecorder when prompted and archive XDF with
   each recording. Preserve native clocks across restarts. Do not pool
   differing protocols, banks, intervention assignments or simulated data.

## Scheduling

Use a stable pseudonym and a unique, prospectively assigned sequence
number per participant. Run one visit per new external directory. Review
the planned stage and assignment before starting. Scheduling and elapsed
calendar intervals are supervised by the operator. The software accepts
out-of-order visits for engineering and recovery. Exports flag missing
visits. They reject duplicate stages and inconsistent sequence or gain.

| --stage | Procedure |
|---|---|
| familiarisation | Read introduction, show keypad by touch, practise a separate ribbon |
| screening | Independent judgements, timing and both memory levels |
| baseline | Equal reference-route exposure, then acquisition tests |
| practice | First practice block on stable parents |
| early | Day 1 immediately after practice, assessment and full routes |
| home-W-I | Week W, session I, both one-based, e.g. home-2-3 |
| week1 | Before refresher, after the first week of home practice |
| late | Week 4 before refresher, transfer after familiar tests |
| retention | Proposed week 5 after seven practice-free days |

Default home dose is three sessions of 900 scheduled seconds per week
for four weeks. Observe actual dose and failures to learn. Keep slow
learners in follow-up. Home stages currently require the same operator
workflow. Full routes allow 90 s and maintain silence after success.
Early completion reduces active time. Retries and feedback remain visible.
Week 1 and late include refresher practice after reports. Week 4
remapping uses a separate block. Rotations of the list assign identity,
reversed depth and changed envelope to familiar and novel routes.

After retention and experience reports, adaptation_repeats defaults to
two rounds of the same eight NAV changes with feedback. Set it to zero
to end at the uncoached assessment. The recovery summary keeps each
exposure index separate. Missed initial versions suppress their repeats.

Default design pilot has 24 segments plus MEM_HIGH per assessment.
Controls are dedicated to FLEX2, 6, 7 and 8. Set design to full for
all eight pairs under each of NAV, DUAL_LOW and DUAL_HIGH plus both
memory controls. Enable cue_combination independently. Assess burden,
floor, ceiling, meaningful decline and precision before locking.

The optional randomise_arm setting assigns one spatial and one active
comparison participant per pair of consecutive lists (0/1, 2/3, ...).
Keep the seed and allocation list concealed. Run the spatial practice
first. Supply --yoke PATH_TO_PAIRED_SPATIAL_VISIT to the comparison
visit for practice, home, week1 and late. Use the same digital gain.
Both receive the same envelope variations and feedback timing. Only
the comparison group judges the timbre of the matched recording.
Both groups complete the same assessment tasks. Movement control
differs too. Without random assignment interpret longitudinal change
descriptively. Do not infer causality from actual practice dose.

## Reader script

Use the same wording at each visit. Confirm understanding without
coaching. Give equal minimal instruction and no hints about changes.

> You can pause between trials, ask for help with the controls or stop
> at any time. Press Escape to stop. Space starts the next trial when
> you are ready. Sound sweeps from left to right. Higher tones usually
> mean a nearer surface. You may hear different sounds in a later block.
> Use up and down for forward and backward. Left and right turn you.
> A knock means movement was blocked. Aim to pass through the route
> to the far end. When sound stops, wait for the tone.

Demonstrate holding and releasing arrows for smooth mode or tapping for
discrete mode. Check each direction, hearing access, memory entry, and
the response signal independently. Document unsuccessful checks.

> If you hear digits, remember them in order. Moving and remembering
> are equally important. After the tone, enter the digits in order.
> Space leaves one position blank. Return ends recall. You can also
> tell me the digits and I will enter them. On memory-only trials,
> listen without moving, then recall the digits after the tone.

> On listening trials wait for the tone. Use left for left or the first
> sound and right for right or the second sound. Answer even if unsure.

Read the task before Space. Use only the applicable question.

| Task | Question |
|---|---|
| side | Which wall was closer? |
| width | Which space was wider? |
| depth | Which front wall was closer? |
| opening | Which side had the opening? |
| history | Which wall were you nearer at the beginning? |
| history_free | Which wall were you nearer at the end? |
| cue | Which side was indicated? |
| timbre | Was the tone like the first or second practice sound? |

Before timbre practice demonstrate the locked original and shortened
ramp in that order using investigator-prepared examples. Explain the
higher and lower feedback tones as success and unsuccessful practice.
Do not give corrective help on assessment trials.

For experience, read “What did you notice?” then “How did you decide?”
before any interpretation. Preserve mixed answers verbatim without
identifiers. Ask for three independent 1–7 ratings from very little to
very much. Ask about effort, deliberate translation from sound, then
experiencing an opening in external space. Reports are separate outcomes.
Transcripts are sensitive. The restricted folder uses owner-only POSIX
permissions. Use approved encrypted storage and local access controls.
Avoid including native journals or transcripts in shared exports.

## Breaks and stopping

Wait for Space between trials and offer a break at least every six trials.
F8 skips the upcoming trial. Escape aborts the current attempt or stops at
a boundary. Honour discomfort, withdrawal or a request to stop immediately.
F9 at a boundary records withdrawal and blocks resume. If withdrawal occurs
during a trial stop immediately, record it separately and do not resume.
Follow local data-disposition rules. After a technical interruption check
the device and logs. Resume only after resolution and agreement. Keep one
process per visit. Completed steps are retained. Every interrupted start
increments exposure even if it stopped before the first scan.

## Boundaries of this implementation

Static local changes are assessed on new, short standardised courses.
Full-route training uses original L/S/U train maps plus independent M/W
ribbons. All original M/W maps remain in test_family. Local reference
approaches are rehearsed separately. Transfer families are new ribbons.
No moving walls, human compute budgets or CompNeuro training are included.
The delay comparison supplies accuracy and compliance, without estimating
an unvalidated timing threshold. Do not interpret cue conflicts before
testing masking, localisation and response reliability. Sparse cue fits
may be unavailable. Timing and device-specific behaviour need bench tests.
The software provides no evidence for physical realism, neural mechanisms,
lower metabolic expenditure, conscious experience or MRI readiness.
