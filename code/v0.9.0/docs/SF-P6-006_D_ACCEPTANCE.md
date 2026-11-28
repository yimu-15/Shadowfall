# SF-P6-006-D acceptance protocol
Run from Windows repository root with both verified B2 services available and the
WSL keepalive job running. Reserve both registries for this experiment.
`python -B tools/deploy/recovery_candidate.py --confirm-linux-sigkill`
The flag authorizes three intentional SIGKILLs of the named, verified Linux
Compose container; no other container or Windows process is stopped.
Real monotonic 300-second idle TTL on both platforms: two sessions per platform,
health count 2 before expiry, refresh only the control at about 280 s, idle GET
404 after at least 305 s from creation response, refreshed control GET 200,
count 1 then 0 after DELETE, reference replay after expiry. Health checks may
perform lazy purge and do not refresh idle sessions. Not an exact expiry-time
measurement or evidence of independent timer cleanup.
Three Linux process-crash trials: partial public session, SIGKILL exit 137
(not OOM), observed transport failure, explicit docker start same container,
bounded readiness polling, old session 404, fresh frozen-reference replay,
Windows sentinel preserved, zero residual sessions. Manual start-to-ready
and kill-to-ready intervals are controller observations, not automatic RTO.
No retries of submissions, no private labels, no source or model modification.
A failure leaves the run incomplete; preserve events.jsonl and console logs.
If container is stopped, inspect then explicitly restore the named container
before any further experiment. Do not rerun automatically.
Acceptance: both TTL tests pass, all three crash trials pass, post-health equals
C provenance with sessions=0, report/COMPLETE and events hashes match.
