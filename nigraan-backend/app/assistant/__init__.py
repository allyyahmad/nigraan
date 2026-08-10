"""M12 — Security Intelligence Assistant.

Intent router → pre-written parameterised SQL templates → read-only role.
The model selects a template id and fills slots; it never composes SQL.
See BDR-005, FR-M12-02.
"""
