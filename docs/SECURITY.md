# Security — threat model and requirement status

**Written for:** a reviewer or a successor maintainer deciding whether this
system is safe to put in front of a real housing society, and an examiner
checking NFR-SEC against the code rather than against intent.

Task 6.10. The security requirements were scattered across `SRS_v2.md` §6.4
(NFR-SEC-1 to -13), `MODULES_v2.md`'s M01 risk table, and BDR-005. This
consolidates them — and, more usefully, **states which are implemented and
which are not**, each checked against the code rather than recalled.

**Every row in §3 was verified by reading the implementation**, and the ones
that could be run were run. **Five of the thirteen fall short**, including one
gap that was not recorded anywhere before this file existed (§4.1).

A security document that describes the design rather than the build is worse
than none, because it is the document somebody trusts.

---

## 1. What is being protected, and from whom

Nigraan watches the common areas of a Pakistani gated housing society and
raises alerts to a control room. That makes the assets unusually concrete:

| Asset | Why it matters |
|---|---|
| **Footage of residents** | The primary asset. Video of identifiable people going about private life in a semi-private space — including children, domestic staff and visitors who never consented to anything |
| **Unblurred originals** | Faces are blurred for operators; the originals exist briefly, under audit, for a reviewer with cause. They are the most sensitive bytes in the system |
| **Incident history** | Who was where, when, and what the system thought they were doing. A pattern-of-life record for every resident |
| **Camera credentials** | RTSP URLs with embedded passwords. Whoever holds these watches the estate directly, bypassing every control here |
| **The alert path itself** | Availability *is* a security property for this system. An attacker who silences alerts has defeated it as thoroughly as one who steals footage |

The realistic adversaries, in the order they should worry a deployer:

1. **A curious or malicious insider** — a guard or operator who looks up a
   neighbour, or a resident with a grudge. **This is the likeliest threat and
   the one the design spends most effort on**, because it needs no technical
   skill, only access that has been legitimately granted.
2. **A disgruntled former employee** whose account was not disabled.
3. **Someone on the estate LAN** — a resident with the WiFi password, a
   contractor. The network is not a trust boundary.
4. **An attacker who wants the alerts to stop**, whether to cover an entry or
   simply to cause harm. Denial of service against the control room.
5. **Remote attackers over the internet**, last deliberately: this deployment
   is LAN-only with no inbound exposure, which removes most of the internet's
   attention and none of the above.

**Not in scope**: a state-level adversary, physical seizure of the host, or an
attacker with root on the edge machine. Anyone holding the box holds the
footage; nothing in software changes that, and pretending otherwise would be
the kind of claim this document exists to avoid.

---

## 2. The controls that do the most work

Three design decisions carry a disproportionate share of the security of this
system. They are worth stating separately from the requirement table because
they are *structural* — they remove classes of attack rather than filtering
instances.

### 2.1 BDR-005 — the assistant composes no SQL

The natural-language assistant answers questions like *"how many incidents at
the north gate last week?"*. The obvious implementation lets a model write SQL;
that implementation has an injection class that no amount of filtering closes.

**The model never composes SQL.** Eight fixed, parameterised templates live in
`app/assistant/templates.py` behind a `MappingProxyType`, and a keyword resolver
picks one. The model's only role is phrasing the *answer*.

**Both halves are asserted structurally rather than by convention**, which is
what makes them hold against future edits:

- `test_every_template_sql_is_a_literal_constant` walks the AST of
  `templates.py` and fails if any `sql=` argument is anything but a plain string
  constant. Not *"the SQL looks safe"* — the SQL **cannot be built**. Any
  interpolation at all reintroduces the class, and it would be reintroduced by
  somebody reasonable solving a real problem.
- A second AST test fails if `app/assistant/service.py` so much as *imports* a
  narrator, so the query path cannot reach a model however the code is edited.

### 2.2 Enumerative redaction, not subtractive

Where data may leave the premises (FR-M12-13's optional cloud generation, off by
default), `app/assistant/locality.py` builds the outbound payload from a
`CLOUD_SAFE_KEYS` allow-list rather than deleting sensitive fields from a full
one.

The difference decides what happens when somebody adds a field. A subtractive
redactor leaks every new field by default; an enumerative one drops it. **The
failure mode of the safe design is a missing field, and of the unsafe design a
leaked one.**

### 2.3 The original is destroyed, and the destruction is audited

FR-M05-04b: unblurred originals are deleted 30 days after capture, one audit
entry per record — not one per sweep, because the question an audit answers is
*what happened to this incident's footage*, and a line saying "deleted 143
originals" cannot answer it.

Task 6.7 extended this to the backup, which is where such guarantees usually
quietly die: the evidence mirror **propagates deletions**, so an original
destroyed on the live system disappears from the secondary disk on the next
run. An add-only backup would have kept it a further 28 days on a disk whose
stated purpose is to be carried off-site.

### 2.4 Reached from outside, and links into an account (2026-11-27)

The final demo puts the system on the internet, through a Cloudflare Tunnel
(`deploy/README.md`), and adds email links that let a person set a password.
Each opens a way in, so each is narrow:

- **No inbound port.** The machine dials out to Cloudflare; the web server
  listens on `127.0.0.1:8080` only, so nothing on the LAN or the internet
  reaches it except through the tunnel, and HTTPS on the public side is
  Cloudflare's.
- **The caller's address is trusted only from Cloudflare.** With
  `CLIENT_IP_HEADER=CF-Connecting-IP`, the sign-in rate limit and the audit log
  read the address Cloudflare's edge writes, and ignore `X-Forwarded-For`,
  which any caller can set: trusted behind the tunnel, it would give every
  request a fresh rate-limit budget.
- **Only the public address is an allowed origin**, for REST and the live
  socket alike (`PUBLIC_URL`).
- **A reset link** works once, for 30 minutes, and ends every session the
  account had; the person is emailed that their password changed. *Forgotten
  your password?* answers the same words for every address, and sends after
  the answer, so neither the words nor the time say who has an account. Three
  emails an hour per account, on top of the per-address limit on `/auth/*`.
  A locked or deactivated account gets no working link, and an authenticator,
  where the role has one, is still asked for at the next sign-in.
- **Only the SHA-256 of a link's token is stored**, and the read-only role
  cannot read even that (migration 028). The token travels after the link's
  `#` and in request bodies, so it never reaches an access log, a proxy or a
  `Referer` header.
- **An invitation** works once, for 3 days; a newer link, or a password an
  administrator sets, stops the old one working.

---

## 3. NFR-SEC status, checked against the code

**Five of thirteen fall short**, and one more cannot be judged yet. Two of the
five are deployment steps that no code change would satisfy; three are real
gaps.

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| **NFR-SEC-1** | bcrypt, cost ≥ 12 | **Done** | `BCRYPT_ROUNDS = 12`, `bcrypt.gensalt(rounds=...)` in `app/auth/service.py`. Uses `bcrypt` directly rather than passlib, which is unmaintained and breaks against bcrypt 4.1+ |
| **NFR-SEC-2** | Pre-signed URLs, 1-hour expiry; no public object URLs | **Done** | `ObjectStore.presign()`, `EVIDENCE_URL_TTL = 3600`. The bucket is not public |
| **NFR-SEC-3** | Templated queries through a `GRANT SELECT`-only role; no model-composed SQL | **Half** | **The SQL half is done and proven structurally** (§2.1). **The role is not implemented** — templates execute as the ordinary application user. Tracked as **O-5** |
| **NFR-SEC-4** | JWTs in HttpOnly `SameSite=Strict` cookies; CSRF double-submit | **Done 2026-10-16 (F1, B1)** | The web console's tokens are `HttpOnly` cookies set by `/auth/session`; every state-changing cookie request is checked against a double-submit token; the mobile app keeps bearer tokens in `expo-secure-store`. See §4.1 |
| **NFR-SEC-5** | Socket.IO authenticated, rooms role-gated | **Done** | `app/auth/socket_auth.py` rejects the handshake on a missing, invalid, expired or revoked token; `rooms_for()` derives membership from the current role each sweep rather than accumulating it, so a demotion takes effect |
| **NFR-SEC-6** | Per-IP rate limiting on auth; admin recovery without a working login | **Done** | `AUTH_RATE_LIMIT_PER_MINUTE = 30`, `app/auth/ratelimit.py`, evaluated before lockout per M01-R2. The console path is `app/unlock.py` — `make unlock EMAIL=…` and `make locked`, run through `compose run` so it works when the API is down. **Exercised while writing this**, not assumed |
| **NFR-SEC-7** | HTTPS / TLS 1.3, internal CA | **Not done** | No TLS anywhere: `docker-compose.yml` exposes plain HTTP. A deployment step, and a real one — see §4.2 |
| **NFR-SEC-8** | RTSP URLs encrypted at rest, never logged | **Done, with a correction** | `app/core/crypto.py`. **The SRS says "AES-256 (Fernet)" and that is not what Fernet is** — Fernet's 32-byte key splits into a 16-byte AES-128-CBC key and a 16-byte HMAC-SHA256 key. It is authenticated encryption, which is the property that matters, and it is AES-128. The requirement's wording is wrong, not the implementation |
| **NFR-SEC-9** | Re-ID embeddings contain no facial features | **Not applicable yet** | Re-ID is task **5.10** and does not exist. Must be verified when it lands — tracked as **O-12** |
| **NFR-SEC-10** | Face auto-blur on all evidence; audited unmask with a stated reason | **Done** | `app/evidence/router.py` — unmask requires `SECURITY_COMMAND` or `ADMIN`, a reason in words, and writes `UNMASK_REQUESTED`. **With a measured limit**: at `FACE_DETECT_WIDTH = 320`, a head smaller than ~140 px goes undetected and therefore unblurred. Measured on a face-bearing fixture, not assumed |
| **NFR-SEC-11** | Audit log append-only (no UPDATE/DELETE grants), retained ≥ 90 days | **Partly** | **Nothing in the code updates or deletes an audit row** — verified by grep. But *no grants have been revoked*, so append-only is a property of the application, not of the database, which is not what the requirement asks. No 90-day retention job exists; nothing prunes them either, so the retention floor holds by accident |
| **NFR-SEC-12** | No video or evidence transmitted outside the premises | **Done** | `app/assistant/locality.py`: classification may use the cloud, generation may not; cloud generation is off by default and redacts enumeratively (§2.2). **No cloud client exists at all**, so this currently holds absolutely — tracked as **O-9** |
| **NFR-SEC-13** | API docs gated in production | **Done** | `docs_url="/docs" if settings.DEBUG else None` in `app/main.py`. **`openapi_url` is not gated**, so the schema itself is still served when docs are off — a small hole worth closing |

### M01 risk items

| ID | Risk | Status |
|---|---|---|
| **M01-R2** | Brute force defeats lockout | **Addressed** — the per-IP limiter is evaluated *before* account lockout |
| **M01-R3** | **Lockout used as denial of service against the control room** — an attacker fails five logins per operator account and disables the night shift | **Addressed by design**: progressive delay rather than hard lock for `OPERATOR`. Worth restating because it is the non-obvious one — *the lockout is the attack*, and a stricter policy here would make the system less secure, not more |

---

## 4. The gaps that matter, in order

### 4.1 Tokens in `localStorage` (NFR-SEC-4)

> **Resolved 2026-10-16, F1 part 2 (B1).** The web console now holds no token
> in script's reach: `/auth/session` sets the access and refresh tokens as
> `HttpOnly`, `SameSite=Strict` cookies, and every state-changing cookie
> request must echo a double-submit CSRF token, checked in the one dependency
> every protected route runs (`app/auth/deps.py`). The old `localStorage` key
> is deleted on load. Fixing it found two more defects: `/auth/refresh` revoked
> without issuing a successor, ending sessions about thirty minutes in, and
> sign-out never revoked anything server-side. Both are fixed, and a replayed
> refresh token now revokes every session for its user. The record below is
> kept as written.

**The most significant finding in this document, and it was not recorded
anywhere before it.** NFR-SEC-4 asks for HttpOnly `SameSite=Strict` cookies
with CSRF double-submit tokens. The implementation uses `Authorization: Bearer`
with the token in `localStorage`, which is the pattern the requirement was
written to exclude: any XSS on the dashboard reads the token directly, and
HttpOnly exists precisely to make that impossible.

Mitigating context, none of it a substitute: the dashboard is LAN-only, React
escapes by default, and `ALLOWED_ORIGINS` is a single origin. The exposure is an
XSS away rather than an internet away.

**This should be fixed during 6.0**, the frontend restructure, because that is
when the auth flow is being rewritten anyway and doing it twice is the waste.
Bearer-in-`localStorage` is also what makes the mobile app straightforward, so
the fix is plausibly cookies for web and `expo-secure-store` for mobile — which
is exactly what NFR-SEC-4 says.

### 4.2 No TLS (NFR-SEC-7)

Everything is plain HTTP, so credentials and footage cross the estate LAN in
clear text and anyone on the WiFi can read both. The requirement anticipates
this and asks for an **internal CA** rather than self-signed certificates,
with a stated reason worth repeating: self-signed certificates train operators
to click through trust warnings, which costs more than it buys.

A deployment task, not a code change — but not optional, and adversary 3 in §1
is exactly who it is for.

**Closed for access from outside (2026-11-27):** through the Cloudflare
Tunnel, every request from beyond the estate is HTTPS with Cloudflare's
certificate (§2.4). The LAN path, from guard-room PCs and phones on the
estate's WiFi, is still plain HTTP.

### 4.3 The assistant's read-only role (NFR-SEC-3, O-5)

Not implemented. Defensible — BDR-005 removes the class it guards against, and
the requirement itself calls it defence in depth — but **it must not be ticked
off without being built**. It needs a second role, a second engine and a second
DSN.

### 4.4 Audit append-only is an application property (NFR-SEC-11)

Nothing in the code mutates an audit row, and that is genuinely true. It is not
what the requirement asks for: `REVOKE UPDATE, DELETE ON audit_logs` from the
application role would make it true of the *database*, which is the only version
that survives an attacker with a connection string. One migration.

### 4.5 Backups are unencrypted, on the same disk (O-15, O-16)

From task 6.7, repeated here because it belongs in a security document. The
dump carries resident names and the mirror carries footage of them, on a volume
whose purpose is to be carried off-site — and that volume is currently a named
Docker volume on the same physical disk as the database it protects. See
`RESTORE_RUNBOOK.md` §5.

---

## 5. What a deployer must do before the pilot

In priority order, and none of these are code:

1. **Terminate TLS** in front of the API and MediaMTX with an internal CA
   (NFR-SEC-7).
2. **Change every default credential.** `docker-compose.yml` defaults to
   `minioadmin`/`minioadmin` and `nigraan`/`nigraan` for development.
   `python scripts/setup.py` on a brand-new machine writes random ones for the
   database owner, both service roles and MinIO into `.env`; on any other,
   set them in `.env` **before the first start**, because Postgres keeps the
   password it was created with. The seeded accounts share one development
   password and a published authenticator key: replace those accounts with
   real ones (`make empty-estate` keeps only the administrator).
3. **Bind `backups:` to a different physical device**, ideally off-site, and
   encrypt it (O-15, O-16).
4. **Set `DEBUG=false`**, which gates `/docs` (NFR-SEC-13).
5. **Restrict `ALLOWED_ORIGINS`** to the real dashboard origin.
6. **Rehearse the admin recovery path** on the real deployment — `make locked`
   then `make unlock EMAIL=…`. It works here; the thing to confirm on site is
   that whoever is on shift at 3am knows it exists (NFR-SEC-6).
7. **Keep the outside world's secrets out of git.** `CLOUDFLARE_TUNNEL_TOKEN`,
   `SMTP_PASSWORD` (Brevo's SMTP key) and `EXPO_ACCESS_TOKEN` go in `.env`,
   which git ignores; the Firebase service-account key is uploaded to Expo and
   kept nowhere in the repository (`deploy/README.md`).
8. **Behind the tunnel, set `CLIENT_IP_HEADER=CF-Connecting-IP`**, and never
   publish the web server's port beyond `127.0.0.1`: someone who could reach
   it directly could write that header themselves (§2.4).
9. **Verify the email domain** (SPF, DKIM, DMARC) with the provider before
   sending invitations, or they land in spam.

---

## 6. Reporting a vulnerability

This is a Final Year Project at COMSATS University Islamabad, not a product with
a security team. If you find something, open an issue in the repository — or,
for anything affecting a live deployment, contact the maintainer directly rather
than filing it publicly.

---

*Written against the code as of 2026-09-15. Every "Done" in §3 was verified by
reading the implementation; every "Not done" by failing to find one. Re-check
this file whenever a task in §4 lands.*
