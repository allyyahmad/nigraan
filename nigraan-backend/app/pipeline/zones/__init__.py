"""Zone-and-schedule rule engine — the Intrusion detector.

Point-in-polygon (Shapely) against active zones, combined with a schedule
predicate, evaluated on B2 person detections. No model. Under 1 ms.

Intrusion is a fact about a person, a place and a time — a predicate, not a
visual category (BDR-003).
"""
