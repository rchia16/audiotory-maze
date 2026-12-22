# Analysis plan for feasibility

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

Contact attempts, blocked duration, cue requests and callback-dispatched
cues are separate outcomes. Assess recovery intervals (censor failures)
and rotation during recovery; examine repeated blocked attempts and
cooldown suppression. Review undelivered or incomplete cues separately
from navigation performance. Binary knock feedback can support reactive
wall-following, so a decline in completion time alone does not establish
spatial understanding. No additional comparison experiment is included;
do not pool investigator practice records with participants.
