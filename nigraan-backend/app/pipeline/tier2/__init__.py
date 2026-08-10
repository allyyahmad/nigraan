"""Tier-2 temporal classifier — VideoMAE over the 16-frame buffer.

Assigns one of FOUR classes (Fighting, Assault, Robbery, Shooting) plus a
confidence. Intrusion is NOT among them — it comes from pipeline/zones.
Runs on roughly 1 % of windows.
"""
