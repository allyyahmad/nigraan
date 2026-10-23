import { expectAccessible } from "./a11y";
import { expect, test } from "./fixtures";

/**
 * Sign-in is the one screen every user sees (F2, scene 1). It renders without
 * the API, and its panel says which system this is and whether the server
 * answers, from the public discovery document.
 */

for (const theme of ["dark", "light"]) {
  test(`the sign-in page is accessible in the ${theme} theme`, async ({ page }) => {
    // The panel keeps the camera frame's dark colours in the light theme too,
    // so both themes are audited, after the server check has settled.
    await page.addInitScript((t) => window.localStorage.setItem("nigraan.theme", t), theme);
    await page.goto("/login");
    await expect(page.getByRole("button", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("complementary", { name: "This system" }).getByRole("status")).not.toHaveText(
      "Checking",
    );
    await expectAccessible(page);
  });
}

test("the panel names this system and says its server answers", async ({ page, request, stackUp }) => {
  test.skip(!stackUp, "no API; the unreachable case is the next test");
  const { site } = await (await request.get("/.well-known/nigraan.json")).json();
  await page.goto("/login");
  const panel = page.getByRole("complementary", { name: "This system" });
  await expect(panel.getByRole("status")).toHaveText("Reachable");
  await expect(panel).toContainText(site);
  await expect(panel.locator("time")).toHaveText(/^\d{2}:\d{2}:\d{2}$/);
});

test("a server that does not answer is shown, with what to do about it", async ({ page }) => {
  await page.route("**/.well-known/nigraan.json", (route) => route.abort());
  await page.goto("/login");
  const panel = page.getByRole("complementary", { name: "This system" });
  await expect(panel.getByRole("status")).toHaveText("Not reachable");
  await expect(panel).toContainText("Unknown");
  await expect(panel).toContainText("Signing in needs the server.");
});

test("the cursor starts in Email, and the tab names the page", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByLabel("Email")).toBeFocused();
  await expect(page).toHaveTitle("Sign in · Nigraan");
});

test("Caps Lock is named while typing the password, and not after", async ({ page }) => {
  await page.goto("/login");
  const password = page.getByLabel("Password", { exact: true });
  await password.focus();
  // A key reported with Caps Lock on, as the keyboard would send it.
  await password.dispatchEvent("keydown", { key: "A", modifierCapsLock: true });
  await expect(page.getByText("Caps Lock is on")).toBeVisible();
  await expect(password).toHaveAttribute("aria-describedby", "caps-lock");
  await password.dispatchEvent("keydown", { key: "a", modifierCapsLock: false });
  await expect(page.getByText("Caps Lock is on")).toHaveCount(0);
});

test("a refused password is emptied with the cursor back in it; the email stays", async ({
  page,
  stackUp,
}) => {
  test.skip(!stackUp, "needs the API to refuse the password");
  await page.goto("/login");
  // An address with no account: the same refusal as a wrong password.
  await page.getByLabel("Email").fill("nobody@nigraan.example");
  const password = page.getByLabel("Password", { exact: true });
  await password.fill("not-the-password");
  const form = page.getByRole("heading", { name: "Sign in" });
  const before = await form.boundingBox();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Email or password is incorrect");
  // Both boxes are marked, and say why, until either is typed in again.
  await expect(password).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByLabel("Email")).toHaveAttribute("aria-describedby", "sign-in-problem");
  await expect(password).toHaveValue("");
  await expect(password).toBeFocused();
  await expect(page.getByLabel("Email")).toHaveValue("nobody@nigraan.example");
  // The error grows the form downwards; nothing above it moves.
  expect((await form.boundingBox())?.y).toBe(before?.y);
});

test("in a narrow window the panel folds to one row and the form is on the first screen", async ({
  page,
}) => {
  await page.setViewportSize({ width: 900, height: 720 });
  await page.goto("/login");
  const panel = page.getByRole("complementary", { name: "This system" });
  await expect(panel.getByRole("status")).toBeVisible();
  expect((await panel.boundingBox())!.height).toBeLessThan(100);
  await expect(page.getByRole("button", { name: "Sign in" })).toBeInViewport();
});
