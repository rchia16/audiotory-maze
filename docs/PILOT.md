# Supervised pilot | 0.4.2

## Before the participant arrives

For v0.4.2, first verify the locked speech bank and acquisition config.
Follow ACQUISITION.md and EEG_SYNCHRONISATION.md for native and optional
LSL recording. EEG is not required for the baseline feasibility pilot.
No trial schedule, response alternatives or individual calibration
has been added. If using required LSL, allow the investigator to start
LabRecorder before the session-start marker; allow extra preparation
time for master traces and QC. After the visit, run acquisition-check.


Check ethics approval and accessible consent materials. Allocate one
of ten sequence IDs 0–9 prospectively, repeating complete sets across
participants. Run the stimulus validation command on any changed design,
inspect the outputs, listen for cues and confirm the frozen study hash.
Use the same device, physical volume protocol, movement and presentation
policy throughout an arm. Measure SPL and stereo channel orientation,
check response latency and repeat behaviour on the local keypad.
The listener selects a comfortable level under supervision. Digital
multipliers are 0.50, 0.75 or 1.00. Record physical settings, hearing,
residual vision, onset of vision loss, navigation and sensory substitution
experience separately. Keep identifying information out of free text.

    python run.py pilot --participant P001 --sequence 0 --gain 0.5

The command pre-renders scored and practice WAVs and prints a unique
visit path. Start it early. Spoken prompts begin when preparation finishes.
Allow 75–90 minutes initially. Aim for about one hour. The 54 single and
54 paired judgements alone take 594 seconds of signal plus 27 seconds of
inter-interval silence. A further 108 seconds of expected jitter, speech,
ready and response tones, time to start and answer, and device startup
make 18–25 minutes a planning estimate for screening. Total time is
self-paced. The 10 navigation trials can time out at 15 minutes combined,
excluding instructions, setup, ratings and breaks.

## Participant-facing introduction

“You will hear five ways of describing a virtual space. Listen to each
example. Sometimes we ask which side is closer or open. Sometimes we
play two examples and ask which is wider or closer. Use the left key for
left or first, and the right key for right or second. Wait for the response
tone. You may ask for a break or stop at any time.”

## Administration

1. Allow about 10 minutes for equipment and consent. Demonstrate the
   physical keypad. The program prompts left and right key checks.
   Explain Space, Escape, the double ready beep and the 880 Hz response
   tone. Allow about three minutes for controls. The navigation reminder
   and goal cue are played at the break.
2. Allow 5–8 minutes total for the teaching material across blocks.
   Each block includes a short spoken explanation, a 30-second example
   (wall, lateral shift, opening) and a replay option. Space advances,
   R repeats once by default. One opening-direction practice question
   uses a 24-degree opening. An incorrect answer or omission triggers
   another explanation and one repeat by default. Corrective feedback
   is confined to practice. Training on this one question does not
   guarantee comprehension of every task.
3. The same protocol immediately enters its scored block. A–D have
   24 judgements each and E has 12. No scored feedback. A spoken
   question and ready signal precede each trial. Space starts playback.
   Wait for the response tone and answer with the arrow keys. The
   response window defaults to five seconds. Early choices are logged
   and a fresh response is required. Pause between trials as needed.
4. Collect ease, confidence, effort, comfort and fatigue on keys 1–7,
   low to high. Give the participant time to respond after narration.
   After all blocks the program waits for Space at the break.
5. Explain holding or tapping arrows according to the configured mode.
   Up and down move forward and backward. Left and right rotate.
   A rising chime signals arrival. A short centred knock means a translation
   was blocked: release, turn or move away. The software plays the knock
   once at the break, if enabled. Each
   protocol includes one doorway and one bend by default. There are
   no compulsory practice mazes. Avoid route hints. Following each
   pair collect perceived usability on a 1–7 scale.
6. Record preferred encoding using 1 pulses, 2 bubbles, 3 scan, 4 pops,
   5 flute. Transcribe the participant's interpretation strategy in
   the investigator dialog. A cancelled text dialog leaves it missing.
   Ask about discomfort and cue ambiguity during debrief. Review
   summaries and record assistance or deviations separately.

## Interruptions and recovery

Escape ends a visit or aborts active navigation. Honour withdrawal
and discomfort immediately. Retain failed attempts. To resume after
an agreed pause use python run.py resume --data VISIT_DIRECTORY.
The control introduction repeats. Completed steps persist. The first
unfinished step restarts, including any partial rating block or trial.
Prior exposure remains in exposure.jsonl and navigation subdirectories.
Do not run simultaneous processes against a visit. If sound failed,
inspect the incident and resolve it before resuming. A timeout counts
as an outcome. Stop and review changes to hearing, device, study code
or recorded gain. Record actual visit times, rest and assistance.
The program does not acquire consent or medical information.

### v0.4.1 safeguards

C1 is the default for instruction, screening and navigation. C0 and C2
are available for investigator testing; choose once at study level
before enrolment if changing the default. Do not allow participant
calibration or introduce additional comparison trials. The neutral
knock indicates blocked movement, not wall direction. Demonstrate the
isolated knock once during the scheduled navigation briefing; check
comfort and noticeability before the visit. If the knock is missed or
confused with a protocol sound, record this and resolve at the pilot
design level rather than tuning individual mappings. Log physical SPL
and stereo orientation checks. Contact cues are absent from scored
stationary stimuli. The pre-existing trial counts remain configurable.
