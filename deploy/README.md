# Public access

The system runs on the control-room machine, beside the cameras. Video never
leaves the site. To reach the console and the guard app from anywhere, the
machine opens an outgoing tunnel to Cloudflare: no port forwarding, no public IP,
and HTTPS with Cloudflare's certificate.

```
browser / guard app ──► Cloudflare ──► cloudflared ──► web ──┬─► api     /api, /socket.io, /.well-known, /health
                          (HTTPS)       (compose)    (Caddy) ├─► minio   /<bucket>/…  signed evidence links
                                                             └─► the built console
```

Everything goes through one address, so the browser sees a single origin:
first-party cookies and no CORS.

## Try it now, with no domain: a quick tunnel

```
python scripts/public_access.py quick
```

This builds the console, starts the web server and a temporary tunnel, and prints
an address like `https://<words>.trycloudflare.com`. Open it on any device, on
any network. In the guard app: **Settings > Server address**, then the printed
`…/api/v1` address.

The address changes every time the tunnel starts. When you're finished:

```
python scripts/public_access.py stop
```

## The permanent tunnel, once the domain is bought

1. Add the domain to Cloudflare (free plan) and change its nameservers at the
   registrar to the two Cloudflare gives you.
2. In the Cloudflare dashboard: **Zero Trust > Networks > Tunnels > Create a
   tunnel**, type *Cloudflared*. Copy the **token** it shows.
3. In the tunnel's **Public Hostname** tab, add one hostname, for example
   `app.<yourdomain>`. Set the service to **HTTP** and the URL to `web:80`.
4. Put these in `.env` at the repository root:

   ```
   CLOUDFLARE_TUNNEL_TOKEN=<the token>
   PUBLIC_URL=https://app.<yourdomain>
   MINIO_PUBLIC_ENDPOINT=https://app.<yourdomain>
   CLIENT_IP_HEADER=CF-Connecting-IP
   ```

5. Build the console and start everything:

   ```
   pnpm -C nigraan-frontend build
   docker compose --profile public --profile tunnel up -d
   ```

6. The guard app: **Settings > Server address**, `https://app.<yourdomain>/api/v1`,
   or build the app with `EXPO_PUBLIC_API_URL` set to it.

The permanent address doesn't change, and the tunnel starts again by itself after
a restart.

## What each setting does

| Setting | Why |
|---|---|
| `PUBLIC_URL` | Allowed as a browser origin for the API and its live socket; the base of emailed links (invitations, password resets) |
| `MINIO_PUBLIC_ENDPOINT` | Evidence links are signed for this address; a signature covers the host, so it must be the one the browser uses |
| `CLIENT_IP_HEADER=CF-Connecting-IP` | The caller's real address. The sign-in rate limit is keyed on it, and Cloudflare's edge overwrites this header so a caller can't forge it |
| `CLOUDFLARE_TUNNEL_TOKEN` | Ties `cloudflared` to the tunnel made in the dashboard |
| `SMTP_*`, `MAIL_FROM` | How email is sent: Mailpit by default, Brevo or any relay in a deployment (below) |
| `PUSH_ENABLED`, `EXPO_ACCESS_TOKEN` | Push to the guard app through Expo (below); on by default |

The web server listens on `127.0.0.1:8080` only. From outside, people come
through the tunnel. If it listened on every interface, someone on the LAN could
send `CF-Connecting-IP` themselves.

## Demo mode: recording and presenting

```
make demo-up        # build the console, start the stack as deployed
make demo-reset     # a clean estate with 90 days of history
make dev-up         # back to development
```

`docker-compose.demo.yml` is laid over the normal stack, so there is one
definition of the system. In demo mode:

| | Development | Demo mode |
|---|---|---|
| API | reloads on every edit, polling the source tree | no reload |
| `DEBUG` | on: every SQL statement logged, `/docs` open | off |
| Console | the development server, :5173 | the built console, http://localhost:8080 |
| Email | Mailpit, whatever `.env` says | real, from `.env.demo` |

`.env.demo` holds what only the demo uses: the real SMTP settings and
`MAIL_REDIRECTS`. Git ignores it. Development never reads it, so the tests
cannot email a real inbox.

**Don't mix the two.** A plain `docker compose up` while in demo mode puts the
containers it touches back into development settings. Use `make demo-up` again,
or `make dev-up` on purpose.

**One port to the Wi-Fi: 8080.** In demo mode the web server on 8080 is the only
thing reachable from the network; it serves the console, the API, the live
socket and the evidence. Postgres, Redis, MinIO, the API's own port, the camera
streams and Mailpit answer on this laptop only. The guard app's server is the
laptop's Wi-Fi address with `:8080`, which `make demo-up` prints:

```
Phones, Settings > Server: 192.168.1.5:8080
```

A hotspot gives the laptop a new address each time it connects: run
`make demo-up` again after reconnecting, so the evidence links are signed for
the new one (`.env.lan`, written on every start), and update the phones. Keep
`CLIENT_IP_HEADER` unset in demo mode: it is for a tunnel, and with 8080 open to
the Wi-Fi anyone on it could set that header.

**Open the console at `http://localhost:8080`, not `127.0.0.1`.** The session
cookies are Secure, and over plain http only `localhost` is treated as a secure
origin everywhere; it is also the origin the live socket accepts (`PUBLIC_URL`).

**After `make demo-reset`, wait about two minutes before recording.** The reset
restarts the pipeline, which loads its models and seven cameras; until it
settles, everything else is slow (a dispatch took 11.6 s to reach a phone, against
47 ms once settled).

**Testing demo mode** runs the browser journeys against the built console:

```
MAIL_REDIRECTS= docker compose --env-file .env --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile public up -d worker
NIGRAAN_CONSOLE_URL=http://localhost:8080 pnpm -C nigraan-frontend exec playwright test e2e/demo-stories.spec.ts --workers=1
make demo-up
```

The first line switches the email redirects off for the run, or every panic in
the journeys emails a real inbox; `make demo-up` puts them back.

### Running the demo: `make demo-run`

```
make demo-check   # before every session: a green or red line per item
make demo-run     # the chapters one by one
```

`scripts/demo_run.py` runs in a terminal beside the console and the phones. The
pre-flight check covers the services, the console, demo mode, the phones'
address, each camera's health, the Recorded footage camera, the guards on duty,
an empty queue, real email and how fast the API answers. Then, chapter by chapter
(setup, intrusion, response, detection, panic, a camera lost, review), it says
what to show and what to say, waits for Enter, and reports what the system did
and how long it took. It switches the **Recorded footage** camera on for the
detection chapter and off after it; everything else is the presenter's, and it
only reads the API. `--chapters 4,5` runs some of them. Standard-library Python,
so `python scripts/demo_run.py` works without `make`.

### The recorded demo's estate: real cameras

```
make demo-reset-real   # the real cameras, 90 days of closed history, an empty queue
make demo-cameras      # a phone's address changed: update the cameras, nothing else
```

Instead of the simulator's six looping clips, the estate has the real cameras
named in `.env.demo` and one **Recorded footage** camera, switched off, that
plays the simulator's staged clip when an administrator switches it on (Admin >
Cameras) for the chapter that shows crimes being detected:

```
DEMO_CAMERA_1_NAME=Main gate
DEMO_CAMERA_1_URL=rtsp://<phone address>:8080/h264_ulaw.sdp
DEMO_CAMERA_2_NAME=Children's park
DEMO_CAMERA_2_URL=rtsp://<second phone>:8080/h264_ulaw.sdp
```

The second camera is optional. The same ninety days of history are moved onto
these cameras, so analytics and reports have content, and the scheduled zones go
on the switched-off camera, so none fires on a real camera at night. With two
real streams instead of six, the pipeline's CPU falls from about 350% to a few
percent.

A phone as a camera (IP Webcam on Android): 640×480, quality about 50%, at most
15 frames a second, the app open with the screen on; settings apply only after
**Stop server** and **Start server**. At 1080p (about 18 Mbit/s) the wall updated
twice a second and full size took 30 s to start. The pipeline reports healthy
only while a camera streams.

## Email while developing: Mailpit

Every email the system sends lands in a web inbox at <http://localhost:8025>,
and nothing reaches a real mailbox. That is compose's default, so invitations,
password resets, alert emails and the morning briefing can all be tried with no
account anywhere. **System > Email** in the console shows the setup and sends a
test to the administrator.

What the system sends:

| Email | When | To |
|---|---|---|
| Invitation | An administrator makes an account with *Send an invitation* | The new person; the link works once, for 3 days |
| Password reset | *Forgotten your password?* on the sign-in page | The account's address, if there is one; the link works once, for 30 minutes |
| Password changed | A password is set from a reset link | The same person, in case it was not them |
| Alert | An incident of `EMAIL_ALERT_PRIORITIES` (CRITICAL) is verified | Every active account in `EMAIL_ALERT_ROLES` (security command, society manager) |
| Shift briefing | 06:00 every day | The same roles |

Links in emails start with `PUBLIC_URL`, so set it (see above) before sending
real invitations; without it they point at `http://localhost:5173`, which works
only on this machine.

## Real email: Brevo

Brevo's free plan sends 300 emails a day over plain SMTP. Any SMTP provider
works the same way; only the values in step 4 change.

1. Make a Brevo account at <https://www.brevo.com> (free plan).
2. **Senders, domains and dedicated IPs > Domains > Add a domain**: your domain.
   Brevo shows DNS records (a TXT for the code, DKIM, and DMARC). Add them in
   Cloudflare under **DNS > Records**, then press **Verify** in Brevo. Without
   this, mail sent as your domain lands in spam or is refused.
3. **SMTP & API > SMTP**: note the **login**, then **Generate a new SMTP key**
   and copy it (it is shown once).
4. In `.env` at the repository root:

   ```
   SMTP_HOST=smtp-relay.brevo.com
   SMTP_PORT=587
   SMTP_SECURITY=starttls
   SMTP_USERNAME=<the SMTP login>
   SMTP_PASSWORD=<the SMTP key>
   MAIL_FROM=alerts@<yourdomain>
   MAIL_FROM_NAME=Nigraan
   ```

5. Apply it: `docker compose up -d api worker`.
6. **System > Email > Send a test email to me**. It should arrive within a
   minute. If it does not, the line beside the button says what the server
   answered.

The SMTP key is a password: it stays in `.env`, which git ignores, and the
console never shows it.

## Push to the guard app

An assignment or a panic reaches a guard's phone two ways: the live socket
while the app is open (the first path, and the only one with no internet), and
a push notification that arrives with the app closed or the phone off the
estate's Wi-Fi.

```
worker ──► Expo push service ──► FCM (Android) ──► the guard's phone
```

The server sends through Expo's push service, which hands each message to FCM
with the Firebase credentials uploaded to the Expo project once. So the server
holds no Firebase key, and the same code reaches Expo Go while developing and
the installed app at the demo. Each phone registers its address after sign-in
and clears it on sign-out; a guard's language picks the words (Urdu or English).

What is pushed: a new assignment to the assigned guard, and a panic to every
other guard on duty. A record of each push, and Expo's answer, is in the
incident's notifications like every other channel.

### 1. The Expo project (needed for any push, Expo Go included)

1. Make a free account at <https://expo.dev> (one for the team).
2. In `nigraan-mobile`:

   ```
   npx eas-cli login
   npx eas-cli init
   ```

   `init` creates the project and writes its id into `app.json` under
   `extra.eas.projectId`. Commit that change; the id is not a secret.

That is enough to try push in **Expo Go** on an Android phone (this app is on
Expo SDK 51, whose Expo Go still receives push): `pnpm -C nigraan-mobile start`,
open it in Expo Go, sign in as a guard, allow notifications. **Settings >
Notifications** should say *On*.

### 2. The installed app (the demo): Firebase, once

An installed build reaches FCM through the team's own Firebase project.

1. <https://console.firebase.google.com> > **Add project** (Analytics off is fine).
2. **Add app > Android**, package name `com.nigraan.guardapp`. Download
   `google-services.json` and put it in `nigraan-mobile/` (git ignores it;
   `app.config.js` uses it when it is there).
3. **Project settings > Service accounts > Generate new private key**. This
   JSON is a secret: do not commit it.
4. Upload it to Expo: `npx eas-cli credentials` > Android > production >
   **Google Service Account** > **Manage your Google Service Account Key for
   Push Notifications (FCM V1)** > upload the JSON. (Or on expo.dev: the
   project > Credentials > Android.)
5. Build an APK the guards install:

   ```
   npx eas-cli build --platform android --profile preview
   ```

   It builds on Expo's servers and prints a link to the APK. Open it on each
   guard's phone, install, sign in, and allow notifications.
6. In the app: **Settings > Server**, the public address with `/api/v1`
   (see "The permanent tunnel"), so the phone reaches the server off the LAN.

### Trying it

With a guard signed in and on duty, put the app in the background (or lock the
phone), then dispatch an incident to that guard from the command console. The
notification arrives within seconds; tapping it opens the assignment. A guard
who signs out stops receiving them.

If nothing arrives, the incident's record shows push's answer: *has not
registered* (the phone never signed in with push allowed; **Settings >
Notifications** says why), *no longer registered* (the app was removed; it
registers again at the next sign-in), or Expo's own refusal.
