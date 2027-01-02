# Four-arm capture adapter: synthetic qualification

Status: **SYNTHETIC_REPLAY_VERIFIED_NOT_LIVE_QUALIFIED**.

The actual worker loop processes the same recorded native snapshot and 15
contiguous updates in four arms under explicitly synthetic clocks and shared
synthetic transport controls. Independent replay reconstructs native features,
all 4,800 decisions, the worker-specific cutoff packets and both scores. All
1,200 slots per arm remain, including no-feature, stale and missing-metadata
slots. This fixture exercises a complete nonpositive execution gate; separate
actual-worker tests exercise positive activation and first-miss future-only
rollback; contract tests also cover late assessment. None of these are empirical timing observations.

The three original calendars retain their behavior. Every arm performs the same
packet export and scoring work; assembly and assessment finish are measured
before the original activation deadline. Export retains all selected frames and
all 40 expected prefix polls. Evidence incomplete at the two-second cutoff is
censored even when it is known by export time. Exact replay rebuilds this evidence
from raw-source-validated worker events, rejecting packet, score and clock edits.

Offline reproduction (from the repository root):

```sh
python -c 'from research.marketdata.four_arm_report import verify; print(verify()["status"])'
python -m unittest discover -s tests -p test_four_arm_adapter.py -v
```

The public single-attempt entry point is `four_arm_capture.qualify(path, attempt,
allow_public_network=True)`. It defaults to refusing network access, creates an
exclusive output directory and method manifest before network access, and owns
a Linux process group with a 120-second watchdog. This is engineering
qualification only; it never launches the 24-attempt prospective cohort.

**Outstanding:** qualify the parent network/process path and watchdog on the
intended collection host, implement and verify cohort admission/cancellation,
and separately freeze host/runtime/start manifest before prospective collection.
The fixed 50 ms buckets, 5 ms start/finish deadline, 20 ms receipt age, 30 s
metadata expiry, two-second fits, last16/min8 medoid+10 ms, >=250 ms activation
lead, and all gap slots remain unchanged. No study has started, no policy is
promoted, and no trading actions are enabled.
