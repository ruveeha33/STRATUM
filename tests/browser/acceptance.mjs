import { chromium } from "playwright";
import { randomBytes } from "node:crypto";
import assert from "node:assert/strict";
import path from "node:path";

const BASE = "http://127.0.0.1:4173";

const REPORT = path.resolve("../../storage/verification");

const username =
  "acceptance-" + randomBytes(5).toString("hex");

const password =
  randomBytes(20).toString("hex");

const repository =
  "engineering-" + randomBytes(4).toString("hex");

const results = [];
const runtimeErrors = [];
const requestErrors = [];

const browser = await chromium.launch({
  headless: true
});

const context = await browser.newContext({
  viewport: {
    width: 1440,
    height: 1000
  },
  reducedMotion: "reduce"
});

const page = await context.newPage();

page.setDefaultTimeout(12000);

page.on("pageerror", error => {
  runtimeErrors.push(error.message);
});

page.on("response", response => {
  if (
    response.url().includes("/api/v1/") &&
    response.status() >= 500
  ) {
    requestErrors.push(
      `${response.status()} ${response.url()}`
    );
  }
});

async function check(name, action) {
  try {
    await action();

    results.push({
      name,
      status: "PASS"
    });

    console.log(`[PASS] ${name}`);

    return true;
  } catch (error) {
    results.push({
      name,
      status: "FAIL",
      error: error.message
    });

    console.log(`[FAIL] ${name}`);
    console.log(error.message);

    await page.screenshot({
      path: path.join(
        REPORT,
        "failure-" + results.length + ".png"
      ),
      fullPage: true
    }).catch(() => {});

    return false;
  }
}

async function requireCheck(name, action) {
  if (!await check(name, action)) {
    throw new Error(
      "Required test failed: " + name
    );
  }
}

async function screenshot(name) {
  await page.screenshot({
    path: path.join(REPORT, name + ".png"),
    fullPage: true,
    animations: "disabled"
  });
}

async function openTab(name) {
  await page.locator(".repo-tabs")
    .getByRole("button", {
      name,
      exact: true
    }).click();
}

try {

  // =====================================
  // LANDING PAGE
  // =====================================

  await requireCheck(
    "Landing page renders",
    async () => {
      await page.goto(BASE);

      await page.locator(".landing-hero h1")
        .waitFor();

      assert.match(
        await page.locator(".landing-hero h1")
          .innerText(),
        /Build beyond/i
      );

      await screenshot("final-landing-desktop");
    }
  );

  await check(
    "Architecture canvas initialized",
    async () => {
      await page.waitForFunction(() => {
        const canvas = document.querySelector(
          "canvas.landing-architecture"
        );

        return canvas &&
          canvas.width > 0 &&
          canvas.height > 0;
      });
    }
  );

  await check(
    "Interactive workflow stages",
    async () => {
      const titles = [
        ["Source", "Your code. Your infrastructure."],
        ["Inspect", "Security is part of the system."],
        ["Execute", "Every commit becomes a process."],
        ["Package", "Deliver verifiable artifacts."],
        ["Deliver", "Promote with confidence."]
      ];

      for (const [stage, title] of titles) {
        await page.locator(".demo-stages")
          .getByRole("button", {
            name: new RegExp(stage)
          }).click();

        await page.getByRole("heading", {
          name: title,
          exact: true
        }).waitFor();
      }
    }
  );

  await check(
    "Automatic workflow demonstration",
    async () => {
      await page.getByRole("button", {
        name: "Run demonstration",
        exact: true
      }).click();

      await page.getByRole("heading", {
        name: "Security is part of the system.",
        exact: true
      }).waitFor({
        timeout: 15000
      });

      await page.getByRole("button", {
        name: "Pause demonstration",
        exact: true
      }).click();
    }
  );

  // =====================================
  // AUTHENTICATION
  // =====================================

  await requireCheck(
    "Landing to authentication",
    async () => {
      await page.getByRole("button", {
        name: "Launch workspace",
        exact: true
      }).click();

      await page.locator(".auth-form").waitFor();

      await screenshot("final-authentication");
    }
  );

  // Create a real test account using the backend
  // rather than depending on registration form wording.

  await requireCheck(
    "Real account registration API",
    async () => {
      const response = await context.request.post(
        BASE + "/api/v1/auth/register",
        {
          data: {
            username,
            password
          }
        }
      );

      assert.ok(
        response.ok(),
        `Registration returned ${response.status()}`
      );
    }
  );

  await requireCheck(
    "Actual browser login",
    async () => {
      const form = page.locator(".auth-form");

      await form.locator(
        'input:not([type="password"])'
      ).first().fill(username);

      await form.locator(
        'input[type="password"]'
      ).fill(password);

      await form.locator(
        'button[type="submit"], button.primary'
      ).first().click();

      await page.locator(".workspace-hero")
        .waitFor({
          timeout: 20000
        });

      await screenshot("final-workspace-desktop");
    }
  );

  await check(
    "Session restoration after reload",
    async () => {
      await page.reload();

      await page.locator(".workspace-hero")
        .waitFor();
    }
  );

  await check(
    "Home navigation and authenticated return",
    async () => {
      await page.locator(".sidebar-home")
        .click();

      await page.locator(".landing-hero")
        .waitFor();

      await page.getByRole("button", {
        name: "Launch workspace",
        exact: true
      }).click();

      await page.locator(".workspace-hero")
        .waitFor();
    }
  );

  // =====================================
  // REPOSITORY WORKSPACE
  // =====================================

  await requireCheck(
    "Create repository through frontend",
    async () => {
      await page.locator(".topbar")
        .getByRole("button", {
          name: /New repository/i
        }).click();

      const dialog = page.getByRole("dialog");

      await dialog.locator("input")
        .first().fill(repository);

      await dialog.locator("textarea")
        .fill("STRATUM browser acceptance repository");

      await dialog.locator("button.primary")
        .click();

      await page.locator(".system-topology")
        .waitFor();

      assert.ok(
        decodeURIComponent(page.url())
          .includes(repository)
      );
    }
  );

  await check(
    "Repository remains open after data refresh",
    async () => {
      await page.waitForTimeout(11000);

      await page.locator(".system-topology")
        .waitFor();

      assert.ok(
        decodeURIComponent(page.url())
          .includes(repository)
      );

      await screenshot("final-repository");
    }
  );

  await check(
    "Repository deep-link restoration",
    async () => {
      const url = page.url();

      await page.reload();

      await page.locator(".system-topology")
        .waitFor();

      assert.equal(page.url(), url);
    }
  );

  await check(
    "Topology node interaction",
    async () => {
      await page.locator(".topology-node")
        .filter({hasText: "Security"})
        .click();

      await page.getByRole("button", {
        name: "Inspect Security",
        exact: true
      }).click();

      assert.ok(
        decodeURIComponent(page.url())
          .includes("Security")
      );
    }
  );

  for (const tab of [
    "Code",
    "Commits",
    "Pipelines",
    "Releases",
    "Deployments",
    "Security",
    "Issues",
    "Pull requests",
    "Members"
  ]) {
    await check(
      `Repository navigation: ${tab}`,
      async () => {
        await openTab(tab);

        await page.waitForFunction(
          expected =>
            decodeURIComponent(location.hash)
              .endsWith("/" + expected),
          tab
        );

        await page.waitForTimeout(700);

        assert.equal(
          await page.locator(".app-shell").count(),
          1
        );
      }
    );
  }

  // =====================================
  // ISSUE MANAGEMENT
  // =====================================

  await requireCheck(
    "Create real issue",
    async () => {
      await openTab("Issues");

      await page.getByRole("button", {
        name: "New issue",
        exact: true
      }).click();

      const dialog = page.getByRole("dialog");

      await dialog.locator("input")
        .first().fill("Acceptance issue");

      await dialog.locator("textarea")
        .fill("Created through Chromium browser testing");

      const responsePromise =
        page.waitForResponse(response =>
          response.url().endsWith("/issues") &&
          response.request().method() === "POST"
        );

      await dialog.getByRole("button", {
        name: "Confirm",
        exact: true
      }).click();

      const response = await responsePromise;

      assert.ok(
        response.ok(),
        `Issue creation returned ${response.status()}`
      );

      await page.getByText(
        /Acceptance issue/
      ).first().waitFor();
    }
  );

  await check(
    "Issue details and comments",
    async () => {
      await page.getByText(
        /Acceptance issue/
      ).first().click();

      const dialog = page.getByRole("dialog");

      await dialog.getByPlaceholder(
        "Contribute to the discussion…"
      ).fill("Verified browser comment");

      const responsePromise =
        page.waitForResponse(response =>
          response.url().endsWith("/comments") &&
          response.request().method() === "POST"
        );

      await dialog.getByRole("button", {
        name: "Post comment",
        exact: true
      }).click();

      assert.ok(
        (await responsePromise).ok()
      );

      await dialog.getByText(
        "Verified browser comment",
        {exact: true}
      ).waitFor();
    }
  );

  await check(
    "Close and reopen issue",
    async () => {
      const dialog = page.getByRole("dialog");

      await dialog.getByRole("button", {
        name: "Close issue",
        exact: true
      }).click();

      await dialog.getByRole("button", {
        name: "Reopen issue",
        exact: true
      }).waitFor();

      await dialog.getByRole("button", {
        name: "Reopen issue",
        exact: true
      }).click();

      await dialog.getByRole("button", {
        name: "Close issue",
        exact: true
      }).waitFor();

      await page.keyboard.press("Escape");
    }
  );

  // =====================================
  // COLLABORATION
  // =====================================

  const collaborator =
    "collab-" + randomBytes(5).toString("hex");

  await check(
    "Add real repository collaborator",
    async () => {
      await page.keyboard.press("Escape");

      const registration = await context.request.post(
        BASE + "/api/v1/auth/register",
        {
          data: {
            username: collaborator,
            password
          }
        }
      );

      assert.ok(registration.ok());

      await openTab("Members");

      await page.getByRole("button", {
        name: "Add collaborator",
        exact: true
      }).click();

      const dialog = page.getByRole("dialog");

      await dialog.locator("input")
        .first().fill(collaborator);

      await dialog.locator("select")
        .selectOption("writer");

      await dialog.getByRole("button", {
        name: "Confirm",
        exact: true
      }).click();

      await page.getByText(
        collaborator,
        {exact: true}
      ).first().waitFor();
    }
  );

  await check(
    "Change collaborator permission",
    async () => {
      const permission = page.getByLabel(
        `Permission for ${collaborator}`
      );

      const responsePromise =
        page.waitForResponse(response =>
          response.url().endsWith("/members") &&
          response.request().method() === "POST"
        );

      await permission.selectOption("reader");

      assert.ok(
        (await responsePromise).ok()
      );

      await page.waitForFunction(
        name => {
          const element = document.querySelector(
            `select[aria-label="Permission for ${name}"]`
          );

          return element &&
            element.value === "reader";
        },
        collaborator
      );
    }
  );

  await check(
    "Revoke collaborator access",
    async () => {
      page.once("dialog", dialog =>
        dialog.accept()
      );

      const responsePromise =
        page.waitForResponse(response =>
          response.request().method() === "DELETE" &&
          response.url().includes("/members/")
        );

      await page.getByRole("button", {
        name: `Remove ${collaborator}`,
        exact: true
      }).click();

      assert.ok(
        (await responsePromise).ok()
      );

      await page.getByText(
        collaborator,
        {exact: true}
      ).first().waitFor({
        state: "detached"
      });
    }
  );

  // =====================================
  // ACCOUNT AND ACCESS TOKENS
  // =====================================

  await check(
    "Command palette opens and closes",
    async () => {
      await page.keyboard.press("Control+k");

      await page.getByRole("dialog")
        .waitFor();

      await page.keyboard.press("Escape");

      await page.getByRole("dialog")
        .waitFor({state: "hidden"});
    }
  );

  await requireCheck(
    "Account navigation",
    async () => {
      await page.locator(".sidebar")
        .getByRole("button", {
          name: "Account",
          exact: true
        }).click();

      await page.getByRole("heading", {
        name: "Git access token",
        exact: true
      }).waitFor();
    }
  );

  await check(
    "Generate real Git access token",
    async () => {
      await page.getByRole("button", {
        name: "Generate access token",
        exact: true
      }).click();

      const dialog = page.getByRole("dialog");

      await dialog.locator(
        'input[type="password"]'
      ).fill(password);

      await dialog.getByRole("button", {
        name: "Generate token",
        exact: true
      }).click();

      const field = dialog.getByLabel(
        "Generated Git access token"
      );

      await field.waitFor();

      const token = await field.inputValue();

      assert.ok(token.length >= 32);

      // Verify token without logging its value.
      const response = await context.request.get(
        BASE + "/api/v1/auth/me",
        {
          headers: {
            Authorization: `Bearer ${token}`
          }
        }
      );

      assert.ok(response.ok());

      // Revoke the generated test token.
      const revoked = await context.request.post(
        BASE + "/api/v1/auth/logout",
        {
          headers: {
            Authorization: `Bearer ${token}`
          }
        }
      );

      assert.ok(revoked.ok());

      await page.keyboard.press("Escape");
    }
  );

  await check(
    "Account screenshot",
    async () => {
      await page.keyboard.press("Escape");
      await screenshot("final-account");
    }
  );

  // =====================================
  // MOBILE RESPONSIVENESS
  // =====================================

  await check(
    "Mobile landing page and navigation",
    async () => {
      const mobile = await browser.newPage({
        viewport: {
          width: 390,
          height: 844
        },
        reducedMotion: "reduce"
      });

      try {
        await mobile.goto(BASE);

        await mobile.locator(".landing-hero")
          .waitFor();

        await mobile.getByRole("button", {
          name: "Toggle navigation",
          exact: true
        }).click();

        await mobile.locator(".landing-links")
          .getByRole("button", {
            name: "Platform",
            exact: true
          }).waitFor();

        const overflow = await mobile.evaluate(
          () => document.documentElement.scrollWidth >
            innerWidth + 2
        );

        assert.equal(overflow, false);

        await mobile.screenshot({
          path: path.join(
            REPORT,
            "final-landing-mobile.png"
          ),
          fullPage: true
        });

      } finally {
        await mobile.close();
      }
    }
  );

  // =====================================
  // SIGN OUT
  // =====================================

  await check(
    "Logout and session invalidation",
    async () => {
      await page.getByRole("button", {
        name: "Sign out",
        exact: true
      }).click();

      await page.locator(".auth-form")
        .waitFor();

      await page.reload();

      await page.locator(".auth-form")
        .waitFor();
    }
  );

} catch (error) {
  console.log(
    "[BLOCKED] Remaining dependent tests:",
    error.message
  );
} finally {
  await check(
    "No browser runtime exceptions",
    async () => {
      assert.deepEqual(runtimeErrors, []);
    }
  );

  await check(
    "No unexpected API server errors",
    async () => {
      assert.deepEqual(requestErrors, []);
    }
  );

  await browser.close();

  const passed = results.filter(
    r => r.status === "PASS"
  ).length;

  const failed = results.filter(
    r => r.status === "FAIL"
  ).length;

  console.log("\n==================================");
  console.log("STRATUM BROWSER ACCEPTANCE");
  console.log("==================================");
  console.table(results.map(({name,status}) => ({
    name,
    status
  })));

  console.log("Passed:", passed);
  console.log("Failed:", failed);
  console.log("Executed:", results.length);
  console.log("Runtime exceptions:", runtimeErrors);
  console.log("API server errors:", requestErrors);

  process.exitCode = failed ? 1 : 0;
}
