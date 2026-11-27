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

The web server listens on `127.0.0.1:8080` only. From outside, people come
through the tunnel. If it listened on every interface, someone on the LAN could
send `CF-Connecting-IP` themselves.

## Email while developing: Mailpit

Every email the system sends lands in a web inbox at <http://localhost:8025>,
and nothing reaches a real mailbox. A deployment points the SMTP settings at the
real provider (Brevo) instead.
