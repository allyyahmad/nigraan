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
