import { test as base, expect, type BrowserContext, type Page } from "@playwright/test";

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

export const API = process.env.NIGRAAN_API ?? "http://localhost:8000/api/v1";
export const PASSWORD = "nigraan-dev-1234";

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
  admin: /\/admin$/,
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
  await expect(page).toHaveURL(HOME[account], { timeout: SIGN_IN_TIMEOUT });
}
