# Research Questions and Hypotheses (Frozen)

1. **RQ1:** Can an adaptive inference scheduler (`AdaptiveCameraScheduler`) support resource-bounded multi-camera crowd monitoring on CPU hardware (`N=1..6`, `0` starvation, `0` timeouts)? -> **`EXPERIMENTALLY SUPPORTED`** (`n=5` trials/config).
2. **RQ2:** Does ATZRI `7+1` respond differently from occupancy-only scoring across multi-signal controlled scenarios and suppress stale-weather false alarms? -> **`MECHANISTICALLY SUPPORTED`** (`10` synthetic scenarios; benign video specificity `1.0000`; real hazard recall `NOT VALIDATED`).
3. **RQ3:** Can camera-scoped ByteTrack and RAM-only `FrameRingBuffer` operate without persistent camera media or biometrics? -> **`EXPERIMENTALLY SUPPORTED` (architectural/runtime)** (`0` biometric imports, `0` Stage 11–13 media writes).
4. **RQ4:** What trade-offs exist between EMA temporal smoothing (`alpha=0.35`), boundary noise suppression, and alert responsiveness? -> **`EXPERIMENTALLY SUPPORTED` (simulation)** (`55%` noise SD cut, flips `25->1`, `+1` step `HIGH`, `+5` steps `CRITICAL`).

Full hypotheses and variables in [stage14_3_research_questions_hypotheses.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_3_research_questions_hypotheses.md).
