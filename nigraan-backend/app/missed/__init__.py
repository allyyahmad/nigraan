"""FR-M07-08 — the operator's report that the system missed something real.

The counterweight to every other signal this project collects. Dismissals and
verifications measure *precision*: of the things we alerted on, how many were
real. Nothing else measures **recall** — of the things that were real, how many
did we alert on — and a cascade of four gates can lose recall at every one of
them (risk R11). Without this the active-learning loop sees only false positives
and biases the model toward silence.
"""
