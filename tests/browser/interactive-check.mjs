import { chromium } from "playwright";
import assert from "node:assert/strict";

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: {width: 1440, height: 1000},
  reducedMotion: "reduce"
});

try {
  await page.goto("http://127.0.0.1:4173/");

  for (const stage of [
    "Source", "Inspect", "Execute", "Package", "Deliver"
  ]) {
    await page.locator(".demo-stages")
      .getByRole("button", {name: new RegExp(stage)})
      .click();

    await page.locator(".workflow-result").waitFor();
    assert.ok(await page.locator(".result-records").isVisible());

    console.log("[PASS] Workflow output:", stage);
  }

  await page.getByRole("button", {
    name: "View health response", exact: true
  }).click();

  assert.deepEqual(
    JSON.parse(await page.locator(".delivery-health").innerText()),
    {status: "ok"}
  );

  console.log("[PASS] Application health preview");

  const features = page.locator(".feature-interaction");
  assert.equal(await features.count(), 4);

  for (let i = 0; i < 4; i++) {
    await features.nth(i).click();
    await page.locator(".feature-expanded").waitFor();

    assert.equal(
      await features.nth(i).getAttribute("aria-expanded"),
      "true"
    );

    console.log("[PASS] Infrastructure control", i + 1);
  }

  const controls = page.locator("button.assurance-layer");
  assert.equal(await controls.count(), 5);

  const titles = new Set();

  for (let i = 0; i < 5; i++) {
    await controls.nth(i).click();

    assert.equal(
      await controls.nth(i).getAttribute("aria-pressed"),
      "true"
    );

    titles.add(
      await page.locator(".assurance-inspector h3").innerText()
    );

    console.log("[PASS] Assurance control", i + 1);
  }

  assert.equal(titles.size, 5);

  console.log("ALL 15 INTERACTIVE CHECKS PASSED");
} finally {
  await browser.close();
}
