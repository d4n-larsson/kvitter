// The acceptance tests (voke build browser) against the running stack (voke build up): the pages in Chromium
// (accept/browser.spec.js), then what only the whole stack shows (accept/stack.spec.js), whose last
// test runs the vo tests (vo spec status). Each file's tests run in order and stop at the first that
// fails; a failed test keeps its trace in test-results/ (npx playwright show-trace FILE).
const { defineConfig } = require("@playwright/test");
const { spawnSync } = require("node:child_process");

// vo is found before the first test, not after the last.
const vo = process.env.VO || "vo";
if (spawnSync(vo, ["help"], { stdio: "ignore" }).error) {
    throw new Error(`vo: ${JSON.stringify(vo)} is not found; put vo on PATH or give its path: voke build accept VO=path/to/vo`);
}

module.exports = defineConfig({
    testDir: "accept",
    workers: 1,
    maxFailures: 1,
    timeout: 180_000,
    expect: { timeout: 5_000 },
    reporter: [["list"]],
    use: {
        actionTimeout: 5_000,
        navigationTimeout: 5_000,
        trace: "retain-on-failure",
    },
    projects: [
        { name: "pages", testMatch: "browser.spec.js" },
        { name: "stack", testMatch: "stack.spec.js", dependencies: ["pages"] },
    ],
});
