"""Weapon sub-detector — a priority signal, not an alert source.

Runs at reduced rate on B2-passing frames. A non-suppressed hit raises an
EXISTING alert one priority level and annotates evidence. It never creates
an alert alone, and never sets CRITICAL without corroboration (BDR-007).

Suppression is the deterministic zone-and-shift rule, not appearance matching.
"""
