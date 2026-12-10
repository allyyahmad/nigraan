import { test as base, expect, type BrowserContext, type Locator, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { createHmac } from "node:crypto";
import { fileURLToPath } from "node:url";

/**
 * What the journeys against the running stack share: whether the stack is up,
 * signing in, and a session reused across tests that are not about signing in.
 *
 * Every sign-in is a full bcrypt check at cost 12 (NFR-SEC-1): a quarter of a
 * second on an idle machine, and 11 s measured while the demo stack's pipeline
 * and camera simulator held the CPU at 100%. With each test signing itself in,
 * a run made about ten of them against a 10 s wait and failed on load alone.
 * So a test that is about the session signs in through the form and waits for
 * bcrypt; any other test asks for an `account` and starts already signed in.
 */

// 127.0.0.1, as the dev server's proxy: Docker Desktop's IPv6 forward for
// `localhost` stalls now and then while IPv4 answers (seen 2026-12-09). These
// direct calls carry bearer tokens; a page's cookies come through the dev server.
export const API = process.env.NIGRAAN_API ?? "http://127.0.0.1:8000/api/v1";
export const PASSWORD = "nigraan-dev-1234";

/**
 * FR-M01-12: administrators and security command give an authenticator code
 * at sign-in. The seed enrols the two development accounts with this published
 * secret (`app/seed.py`), so a test computes the code as a phone would.
 */
export const DEV_TOTP_SECRET = "NIGRAANDEVSEEDTOTPKEY234567ABCDE";
export const SECOND_FACTOR: ReadonlySet<Account> = new Set(["admin", "command"]);

function base32(secret: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of secret.replace(/[\s=]/g, "").toUpperCase())
    bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  const bytes = bits.match(/.{8}/g) ?? [];
  return Buffer.from(bytes.map((b) => parseInt(b, 2)));
}

/** RFC 6238: the six-digit code `offset` thirty-second periods from now. */
export function totpCode(secret = DEV_TOTP_SECRET, offset = 0): string {
  const counter = Math.floor(Date.now() / 1000 / 30) + offset;
  const message = Buffer.alloc(8);
  message.writeBigUInt64BE(BigInt(counter));
  const digest = createHmac("sha1", base32(secret)).update(message).digest();
  const at = digest[digest.length - 1] & 0x0f;
  const value = (digest.readUInt32BE(at) & 0x7fffffff) % 1_000_000;
  return String(value).padStart(6, "0");
}

/**
 * A command against the stack's Redis, for the session-limit journeys: they
 * move a session's own record back in time, which is what the server reads.
 */
export function redis(...args: string[]): string {
  const root = fileURLToPath(new URL("../..", import.meta.url));
  return execFileSync("docker", ["compose", "exec", "-T", "redis", "redis-cli", ...args], {
    cwd: root,
    encoding: "utf8",
  }).trim();
}

/** A statement against the stack's database, as its owner, for tidying up what a journey made. */
export function sql(statement: string): string {
  const root = fileURLToPath(new URL("../..", import.meta.url));
  return execFileSync(
    "docker",
    ["compose", "exec", "-T", "postgres", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA'],
    { cwd: root, encoding: "utf8", input: statement },
  ).trim();
}

/**
 * Publish a detection to the stream, exactly as the pipeline does
 * (`DEMO_SCRIPT.md` §2): the triage consumer turns it into an incident and the
 * socket announces it. `source` PANIC makes it CRITICAL; a MODEL Robbery at
 * high confidence, HIGH.
 */
export function publishDetection(
  cameraId: string,
  crimeClass: string,
  source = "MODEL",
  confidence = 0.93,
): string {
  const root = fileURLToPath(new URL("../..", import.meta.url));
  const script = [
    "import asyncio, uuid, redis.asyncio as aioredis",
    "from datetime import datetime, timezone",
    "from app.core.config import settings",
    "from app.models.incident import CrimeClass, IncidentSource",
    "from app.pipeline.events import DetectionEvent, publish",
    "async def go():",
    "    r = aioredis.from_url(settings.REDIS_URL)",
    `    print(await publish(r, DetectionEvent(camera_id=uuid.UUID('${cameraId}'), source=IncidentSource.${source}, crime_class=CrimeClass.${crimeClass}, confidence=${confidence}, detection_time=datetime.now(timezone.utc))))`,
    "    await r.aclose()",
    "asyncio.run(go())",
  ].join(String.fromCharCode(10));
  return execFileSync("docker", ["compose", "exec", "-T", "api", "python", "-c", script], {
    cwd: root,
    encoding: "utf8",
  }).trim();
}

/** A service's log lines since a moment, for journeys that check what the pipeline did. */
/**
 * The alert card a test raised, brought to the front as an operator would: "Later" on
 * any other card in front of it. The live estate raises its own alerts while a test runs
 * (a fight on a perimeter camera, an intrusion after the zone schedule starts), and the
 * card shows the oldest first, so a test's own HIGH can arrive behind one.
 */
export async function cardFor(page: Page, name: string | RegExp, timeout = 30_000): Promise<Locator> {
  const wanted = page.getByRole("alert", { name });
  const front = page.getByRole("alert", { name: /^(High|Medium) alert: / });
  const until = Date.now() + timeout;
  while (Date.now() < until) {
    if (await wanted.isVisible()) return wanted;
    if (await front.isVisible()) {
      await front.getByRole("button", { name: "Later" }).click();
      continue;
    }
    await page.waitForTimeout(250);
  }
  await expect(wanted).toBeVisible({ timeout: 1_000 });
  return wanted;
}

export function logsSince(service: string, since: Date): string {
  const root = fileURLToPath(new URL("../..", import.meta.url));
  return execFileSync("docker", ["compose", "logs", service, "--since", since.toISOString(), "--no-color"], {
    cwd: root,
    encoding: "utf8",
  });
}

/** The session id the page's access cookie carries (FR-M01-16). */
export async function sessionIdOf(context: BrowserContext): Promise<string> {
  const access = (await context.cookies()).find((c) => c.name === "nigraan_access");
  if (!access) throw new Error("no access cookie");
  const payload = JSON.parse(Buffer.from(access.value.split(".")[1], "base64url").toString());
  return payload.sid as string;
}

/**
 * Seeded accounts (`app/seed.py`), one per role. `manager` belongs to the
 * revocation journey alone, because revoking an account signs out every
 * session it has, including another test's; `revocation.spec.ts` checks that
 * no other spec uses it.
 */
export type Account = "operator" | "command" | "manager" | "admin";

export const HOME: Record<Account, RegExp> = {
  operator: /\/operator$/,
  command: /\/command$/,
  manager: /\/analytics$/,
  admin: /\/admin\/accounts$/,
};

/** How long a sign-in may take: bcrypt on a machine also running the stack. */
export const SIGN_IN_TIMEOUT = 30_000;

/**
 * A reused session is replaced after ten minutes. The page renews its access
 * cookie a minute before the fifteen-minute expiry by rotating the refresh
 * token, and a second page presenting the rotated-out token after the grace
 * window would read as theft and revoke the account. Ten minutes keeps every
 * reused session clear of that.
 */
const REUSE_FOR_MS = 10 * 60_000;

type Saved = Awaited<ReturnType<BrowserContext["storageState"]>>;

export const test = base.extend<
  { account: Account | undefined },
  { stackUp: boolean; sessionFor: (account: Account) => Promise<Saved> }
>({
  account: [undefined, { option: true }],

  stackUp: [
    async ({ playwright }, use) => {
      const request = await playwright.request.newContext();
      const up = await request
        .get(API.replace("/api/v1", "/health"), { timeout: 3000 })
        .then((r) => r.ok())
        .catch(() => false);
      await request.dispose();
      await use(up);
    },
    { scope: "worker" },
  ],

  sessionFor: [
    async ({ playwright }, use, workerInfo) => {
      const baseURL = workerInfo.project.use.baseURL;
      const made = new Map<Account, { saved: Saved; at: number }>();
      await use(async (account) => {
        const reuse = made.get(account);
        if (reuse && Date.now() - reuse.at < REUSE_FOR_MS) return reuse.saved;
        // Through the dev server's proxy, so the cookies belong to the page's origin.
        const request = await playwright.request.newContext({ baseURL });
        const response = await request.post("/api/v1/auth/session", {
          data: { email: `${account}@nigraan.example`, password: PASSWORD },
          timeout: SIGN_IN_TIMEOUT,
        });
        expect(response.status(), `signing in as ${account}`).toBe(200);
        if ((await response.json()).step === "code") {
          let done = false;
          for await (const code of candidateCodes()) {
            const given = await request.post("/api/v1/auth/session/code", { data: { code } });
            if (given.ok()) {
              done = true;
              break;
            }
          }
          expect(done, `the code for ${account}`).toBe(true);
        }
        const saved = await request.storageState();
        await request.dispose();
        made.set(account, { saved, at: Date.now() });
        return saved;
      });
    },
    { scope: "worker" },
  ],

  storageState: async ({ account, stackUp, sessionFor, storageState }, use) => {
    await use(account && stackUp ? await sessionFor(account) : storageState);
  },
});

export { expect };

/** Skip, saying why, where there is no stack (CI has none). */
export function needsStack(): void {
  test.beforeEach(({ stackUp }) => {
    test.skip(!stackUp, `no API at ${API}; run make demo`);
  });
}

/** Sign in through the form, for the tests that are about the session itself. */
export async function signInThroughTheForm(page: Page, account: Account): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`${account}@nigraan.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
  if (SECOND_FACTOR.has(account)) await giveTheCode(page);
  await expect(page).toHaveURL(HOME[account], { timeout: SIGN_IN_TIMEOUT });
}

/**
 * The codes worth trying for the development authenticator: this period's,
 * then the next and the last (the server accepts one either side). A code is
 * accepted once, so parallel tests can spend all three inside one period; the
 * second round waits for a fresh one.
 */
export async function* candidateCodes(secret = DEV_TOTP_SECRET): AsyncGenerator<string> {
  for (const round of [0, 1]) {
    if (round === 1) await new Promise((r) => setTimeout(r, (30 - ((Date.now() / 1000) % 30) + 1) * 1000));
    for (const offset of [0, 1, -1]) yield totpCode(secret, offset);
  }
}

/**
 * On the code page: a fresh code, trying the next if one was just used. The
 * page checks a code the moment its sixth digit is in, so filling the box is
 * the submission.
 */
export async function giveTheCode(page: Page, secret = DEV_TOTP_SECRET): Promise<void> {
  await expect(page).toHaveURL(/\/sign-in\/code$/, { timeout: SIGN_IN_TIMEOUT });
  for await (const code of candidateCodes(secret)) {
    const [answer] = await Promise.all([
      page.waitForResponse((r) => r.url().endsWith("/auth/session/code"), { timeout: SIGN_IN_TIMEOUT }),
      page.getByLabel("Six-digit code").fill(code),
    ]);
    if (answer.ok()) return;
  }
  throw new Error("no code was accepted");
}
