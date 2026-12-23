# Engineering validation, 23 December 2026

Base checkout 46260435a74339a5d9910e084088b95a1ebe8108 equals v0.4.2.
There were no tracked departures at the start. The implementation adds
a separate command, settings, tests, fixtures and documentation. It
leaves root Python files, existing data, maps and assets unchanged.

## Regression

Ran in the maze Python 3.11 environment with temporary test dependencies.
The initial environment lacked pytest and OpenCV. After supplying these,
baseline `pytest -q` gave 64 passed and one optional LSL skip. The
following commands were run before and after, replacing LABEL with
before/after and CHECK with pre/post respectively.

    python run.py plan --sequence 0 --out /private/tmp/aml-LABEL.json
    python run.py demo-check
    python run.py speech-check
    python run.py qc
    python run.py validate-stimuli --out /private/tmp/aml-CHECK.json

Both runs verified 56 spatial and five contact demonstrations, the
original speech bank and 67 map endpoints. All five audio QC modes
reported zero clipped samples. The pilot plan and 54 stimulus validation
rows (zero flagged) matched byte for byte with cmp. SHA-256 digests follow.

    plan  6df5231443f7be7aebea8b1c79b8d545e6bdf44944129504ad21fd59d27352ca
    QC    206d91c74c613d86b2bd31fcfab9973aa998b7cd87b4bceb6932d014c71eb44d

With optional pylsl installed the local port restriction initially
prevented outlet creation. The native LSL integration test passed with
local networking enabled. The final suite used the same permission.

    PYTHONPATH=/private/tmp/aml-lsl:/private/tmp/aml-pytest pytest -q

**85 passed**. Includes the original synthetic 140-step visit test,
all probes and both movement modes, score arithmetic, missingness,
interruption and retry, PCM replay, yoking, cue rendering and exports.

## Longitudinal software checks

The following use the README command interface with temporary paths.

    python -m longitudinal plan --stage early --out /private/tmp/aml-plan-new.json
    python -m longitudinal validate
    python -m longitudinal bank --out /private/tmp/aml-bank-1
    D=/private/tmp/aml-engine04
    python -m longitudinal synthetic --stage early --data "$D/early" --limit 53
    python -m longitudinal synthetic --stage late --data "$D/late" --limit 53
    python -m longitudinal qc --data "$D/early"
    python -m longitudinal qc --data "$D/late"
    python -m longitudinal replay --data "$D/early"
    python -m longitudinal export --data "$D/late" --out /private/tmp/aml-export04
    python -m longitudinal report --data "$D" --out /private/tmp/aml-report04
    R=/private/tmp/aml-restart03
    python -m longitudinal synthetic --data "$R" --stage screening --limit 29
    python -m longitudinal resume --data "$R"
    python -m longitudinal qc --data "$R"

* Default list 0 validation returned 80 distinct changes across the five
  assessments. A separate full design preflight with cue combination
  enabled on list 4 returned 120. The local Samantha voice produced ten
  hashed digit WAVs. Synthetic runs use deterministic tones for digits.
* Screening resumed from 29 of 30 scheduled steps and passed native QC.
* Both partial visits delivered 53 attempts each at 48 kHz, gain 0.5.
  Each had 159 audio segments and no native QC errors or warnings.
  Report regeneration verified PCM replay for all 48 navigation segments.
  All changed segments crossed the proposed digital evidence threshold.
  The generated trial, visit, group and individual summaries included
  undelivered steps. Four SVG panels parsed successfully.
* The synthetic driver simply moves forward. Its output differs from
  the independent 100-start scoring fixture. The fixture reproduced
  D_R of 30 and 10 points, A = 20, F = 15, I = 15 and 5, J = −10,
  F_S = 60. Always entering and always avoiding yielded zero.
* A separate artificial 36-person, three-family smoke test exercised
  the optional mixed fit and bootstrap. This checks execution only.
  One-second paired practice and passive control playback matched by
  waveform hash. No participant or enrolled pilot visit was opened.

## Pending and out of scope for this check

The accompanying CompNeuro instructions and repository were unavailable.
Cross-project fixture replay, matching model inputs and budgets, and
prospective predictions remain pending. The path library approximates
optimality. Tiny geometric differences guarantee distinct fixture hashes,
without establishing perceptual novelty or comparable difficulty.
The plan includes stable practice and a separately tested post-retention
adaptation schedule. Dynamic perturbations remain outside this version.
The supplied summaries are exploratory. No confirmatory margins, power
or recruitment decisions, mechanism selection or validated thresholds
follow from these checks.

Physical stereo order, SPL, speech isolation, audibility, clock drift,
buffer latency, sustained live performance, keyboard handling, BLV
co-design, fatigue, recall feasibility, masking, human recognition of
branch utility and acoustic evidence criteria are unverified. Real
headphones, human participants, EEG hardware, LabRecorder XDF and MRI
were not tested. Local LSL transport does not establish EEG precision.

## Example plots

These partial simulation results exercise the plotting code. Blank cells
represent missing assessments or unpaired probes. The forward-only driver
did not scan or discriminate between loads. Its coincident values are
offset slightly on the horizontal axis to keep each series visible.

![Synthetic success](../examples/longitudinal/spatial-learning.svg)
![Synthetic costs](../examples/longitudinal/spatial-cost.svg)
![Synthetic penalties](../examples/longitudinal/spatial-flexibility.svg)
![Synthetic scans](../examples/longitudinal/spatial-anchor.svg)
