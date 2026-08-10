"""M13 — Zone CRUD: polygons, active schedules, guard-zone flags.

Owns the `zones` table. Polygon *drawing* happens in the operator UI (M07);
this package owns the records and publishes changes to `config:pipeline` so
M03 hot-reloads within 5 s. See FR-M13-04.
"""
