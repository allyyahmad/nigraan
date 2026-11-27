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

The web server listens on `127.0.0.1:8080` only. From outside, people come
through the tunnel. If it listened on every interface, someone on the LAN could
send `CF-Connecting-IP` themselves.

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
