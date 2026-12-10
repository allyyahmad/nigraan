import { expect, needsStack, PASSWORD, test } from "./fixtures";

/**
 * The project page's screenshots (F8), taken from the running console and
 * guard app so they show the product as it is. Opt in: `CAPTURE_SHOTS=1 npx
 * playwright test e2e/project-shots.spec.ts`; the guard app must be running
 * (`guard-app.spec.ts`). They are written into `public/project/` and
 * committed.
 */

const OUT = "public/project";
const APP = process.env.NIGRAAN_GUARD_APP ?? "http://localhost:8081";

needsStack();
test.skip(!process.env.CAPTURE_SHOTS, "set CAPTURE_SHOTS=1 to retake the project page's screenshots");

test.describe("the operator console", () => {
  test.use({ account: "operator" });
  test("console.png", async ({ page }) => {
    await page.goto("/operator");
    await expect(page.getByRole("banner", { name: "System status" }).getByRole("status")).toHaveText("Live", {
      timeout: 30_000,
    });
    await expect(page.getByRole("img", { name: /, live$/ }).first()).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(3000);
    // The camera pictures blurred, for this picture only: the simulator plays
    // real CCTV footage of people who never agreed to be on a public page.
    // The wall still reads as live cameras; nobody in it can be recognised.
    await page.addStyleTag({ content: "figure img, figure video { filter: blur(9px) saturate(0.85); }" });
    await page.waitForTimeout(300);
    await page.screenshot({ path: `${OUT}/console.png` });
  });
});

test.describe("the command console", () => {
  test.use({ account: "command" });
  test("command.png", async ({ page }) => {
    await page.goto("/command");
    await expect(page.getByRole("region", { name: "Estate map" })).toBeVisible();
    await page.waitForTimeout(4000);
    await page.screenshot({ path: `${OUT}/command.png` });
  });
});

test("guard.png", async ({ browser }) => {
  const context = await browser.newContext({
    viewport: { width: 390, height: 760 },
    isMobile: true,
    geolocation: { latitude: 33.6849, longitude: 73.0479 },
    permissions: ["geolocation"],
  });
  const phone = await context.newPage();
  await phone.goto(APP);
  await phone.getByLabel("Email").fill("guard@nigraan.example");
  await phone.getByLabel("Password").fill(PASSWORD);
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByText("Connected")).toBeVisible({ timeout: 60_000 });
  await phone.waitForTimeout(2000);
  await phone.screenshot({ path: `${OUT}/guard.png` });
  await context.close();
});
