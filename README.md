# Auditory Maze Lab 0.4.2
19 December 2026 | Supervised feasibility pilot

The default visit teaches five sounds in counterbalanced blocks, screens
108 forced choices, then assesses 10 navigation trials. Personal depth
tuning, participant assignment and metric answers have left the pilot.
One listening gain is entered at setup. All participants hear A–E.

## Start here

Extract the entire archive. Open a terminal inside auditory_maze_lab.
Use Python 3.10–3.12 with Tk, a stereo headphone output supporting
48 kHz and PortAudio. Linux may require python3-tk and libportaudio2.
Use an institution-approved storage directory outside the source tree.

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python run.py devices
    python run.py demo-check
    python run.py demo --protocol C --scene brief
    python run.py plan --sequence 0 --out preview.json
    python run.py pilot --participant P001 --sequence 0 --gain 0.5

PowerShell activation is .venv\Scripts\Activate.ps1. The pilot writes
to ../auditory_maze_data by default. Use --output PATH and --device INDEX
as needed. The printed visit directory is also the recovery path.
Prepare audio before seating the participant. Rendering can take minutes,
especially liquid texture. Each visit needs storage for full stimulus
WAVs and live recordings. Check physical volume and audibility first.

    python run.py resume --data VISIT_DIRECTORY
    python run.py report --data ../auditory_maze_data --out ../reports
    python run.py export --data VISIT_DIRECTORY --out ../visit_export
    python run.py validate-stimuli --out ../stimulus_qc.json
    python run.py qc
    python -m pip install pytest
    python -m pytest -q

Report and export both produce folders of CSVs. The supplied reports in
examples/synthetic_results are artificial data for checking file layout.

## Configuration

Copy config/ to a study folder. Edit psychophysics.json for repetitions,
interval and response durations, silence, jitter and levels. Edit
pilot.json for motion, navigation repetitions, timeouts and pause rule.
The --settings directory supplies those files, questionnaire.json and
optionally default.json. Change C_scan.spatialisation to centre, pan,
or hrtf; pan is the default. Change boundary_contact.enabled to false
to disable the knock and restore full navigation spatial gain.
Keep the study-wide configuration locked and validate before enrollment.

    python run.py --settings ../study plan --sequence 2 --out ../plan.json
    python run.py --settings ../study validate-stimuli --out ../validation.json
    python run.py --settings ../study pilot --participant P002 --sequence 2

Check validation and freeze a single study hash across participants.
The software flags different settings by hash and separates reports.
Review any changed hash before pooling. Do not edit a visit lock.

Standalone familiarise, screen and navigate accept the same participant
options. Only pilot interleaves each demonstration with its scored block.
Standalone screen skips instruction and practice. Pilot defaults to
audio-only. --video enables demonstration overlays only. demo defaults
to audiovisual, with --audio-only available. Use demo-list for scene names.
The historical investigator library is optional.

Read docs/PILOT.md before administration. See docs/METHODS.md,
PSYCHOPHYSICS.md, ANALYSIS.md, DATA_DICTIONARY.md, DEMONSTRATIONS.md,
VERIFICATION.md and evidence_ledger.csv. The archive contains a Git bundle.
A clone needs generated media copied from the release or regenerated
with `python run.py demo-render --all` using FFmpeg and ffprobe.
The v0.3.1 tag retains previous workflows. Keep enrolled cohorts on their
original software. Live timing, BLV accessibility and hardware support
require local verification. Native acquisition and optional LSL streaming are included; EEG acquisition
and XDF recording require external LabRecorder and an EEG bridge.

## Speech configuration and EEG-ready acquisition

The supplied original Edge TTS Natasha recordings are preserved in an
immutable default speech bank. Edit the global `speech.rate` (e.g.
`"+15%"`) or voice in the study's default.json. Render a new fixed bank
before enrollment, then validate it. There is no synthesis/network call
during participant playback.

    python run.py --settings ../study speech-render
    python run.py --settings ../study speech-check

Configure acquisition.json and lsl.json in the same study settings
folder. The behavioural pilot defaults to native recording with LSL
disabled. For EEG, enable and require LSL, then start LabRecorder when
the visit opens its outlets (see docs/EEG_SYNCHRONISATION.md).

    python run.py lsl-check
    python run.py lsl-test --duration 30
    python run.py timing-test
    python run.py acquisition-check --data VISIT_DIRECTORY
    python simulate_acquisition.py --out ../synthetic-example

Read docs/ACQUISITION.md, DATA_SCHEMA.md, SPEECH_CONFIGURATION.md,
EEG_SYNCHRONISATION.md and TIMING_VALIDATION.md. The example is synthetic;
there is no claimed physical latency, human or EEG validation.

## Investigator-only listening and navigation

The five original encodings are retained. The scanner now defaults to
C1 (equal-power stereo panning). C0 and C2 use the same angular/depth
samples and timing, but respectively identical channels and KEMAR HRIRs.

    python run.py demo --protocol C --scene L_maze --spatialisation centre
    python run.py demo --protocol C --scene L_maze --spatialisation pan
    python run.py demo --protocol C --scene L_maze --spatialisation hrtf
    python run.py practice --protocol C --spatialisation pan --map L_000
    python run.py practice --protocol C --spatialisation hrtf --map L_000 --audio-only
    python run.py practice --protocol A --movement discrete --map M_000

Practice defaults to an investigator-visible map; add --audio-only to
remove visual information. One selected map and protocol per invocation,
not an additional comparison experiment. Practice records are stored in
a separate practice directory and do not enter pilot visit reports.
For formal visits, select the mode in a copied config/default.json
before starting; there is no participant parameter calibration.
The formal default remains C1 and the 140-step visit is unchanged.

Contact demonstrations and lossless masters are in
demonstrations/media/boundary_contact/. Original C0 files are in
demonstrations/media/C_scan/; C1 and C2 use the _pan and _hrtf suffixes.

## Opt-in longitudinal study

Run from the repository root. This separate engineering study leaves
the v0.4.2 commands and locks intact. Read [operator instructions and
limitations](docs/LONGITUDINAL.md), [exchange fields](docs/COMPARISON.md)
and [software checks](docs/LONGITUDINAL_VALIDATION.md) first.

Preview and test without audio hardware. The example stops after the 28
stationary and 25 segment or memory trials at each assessment. Use new
directories. Allow several hundred MB per partial visit.

    python -m longitudinal plan --stage early --sequence 0 --out ../plan.json
    python -m longitudinal validate
    python -m longitudinal synthetic --stage early --data ../sim/early --limit 53
    python -m longitudinal synthetic --stage late --data ../sim/late --limit 53
    python -m longitudinal qc --data ../sim/early
    python -m longitudinal replay --data ../sim/early
    python -m longitudinal export --data ../sim --out ../comparison
    python -m longitudinal report --data ../sim --out ../figures
    python -m longitudinal resume --data ../sim/early

Resume continues the locked mode, including any remaining full routes.
The optional mixed model uses pandas, patsy and statsmodels. Install
with `python -m pip install pandas patsy statsmodels` for group analysis.

For supervised engineering checks only, prepare fixed speech first.
The bank command uses an installed macOS voice offline. Other systems
can supply checked WAVs as described in the operator guide.

    python -m longitudinal bank --voice Samantha --out ../digits
    python -m longitudinal visit --stage familiarisation --participant X01 \
        --sequence 0 --gain 0.5 --bank ../digits --data ../study/X01/intro
    python -m longitudinal resume --data ../study/X01/intro

Never place these visits in a pilot folder. Keep data outside the
repository. Use `python -m longitudinal --settings ../config-copy plan`
with the same plan arguments to preview custom settings.
