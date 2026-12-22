import { expect, test } from "@playwright/test";

// Synthetic data only.
const SKILL = "Synthetic e2e skill";
const SOURCE_DOCUMENT = "synthetic-e2e-cv.pdf";

test("adds an imported fact to the candidate profile and verifies it", async ({ page }) => {
  await page.goto("/");

  // The database is reset before each run, but tolerate an existing profile.
  const createProfile = page.getByRole("button", { name: "Create profile" });
  const editProfile = page.getByRole("button", { name: "Edit profile" });
  await expect(createProfile.or(editProfile)).toBeVisible();
  if (await createProfile.isVisible()) {
    await createProfile.click();
  }
  await expect(editProfile).toBeVisible();

  const addFact = page.getByRole("region", { name: "Add a fact" });
  await addFact.getByLabel("Kind").selectOption({ label: "Skill" });
  await addFact.getByLabel("Skill").fill(SKILL);
  await addFact.getByLabel("Taken from a document (needs verifying)").check();
  await addFact.getByLabel("Source document").fill(SOURCE_DOCUMENT);
  await addFact.getByRole("button", { name: "Add fact" }).click();
  await expect(addFact.getByRole("status")).toHaveText("Fact added.");

  const facts = page.getByRole("region", { name: "Facts" });
  const fact = facts.getByRole("listitem").filter({ hasText: SKILL });
  await expect(fact).toHaveCount(1);
  await expect(fact.getByText("Not verified", { exact: true })).toBeVisible();
  await expect(fact).toContainText(`Imported from ${SOURCE_DOCUMENT}`);

  await fact.getByRole("button", { name: `Verify ${SKILL}` }).click();

  await expect(facts.getByRole("status")).toHaveText("Fact verified.");
  await expect(fact.getByText("Verified", { exact: true })).toBeVisible();
  await expect(fact.getByRole("button", { name: /^Verify/ })).toHaveCount(0);

  // The verification was stored by the backend, not only shown by the page.
  await page.reload();
  const reloaded = page
    .getByRole("region", { name: "Facts" })
    .getByRole("listitem")
    .filter({ hasText: SKILL });
  await expect(reloaded.getByText("Verified", { exact: true })).toBeVisible();
  await expect(reloaded).toContainText(`Imported from ${SOURCE_DOCUMENT}`);
});
