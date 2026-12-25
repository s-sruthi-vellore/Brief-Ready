// End-to-end smoke test for the real FastAPI + browser workflow.
// CI starts the API at http://127.0.0.1:8000 before running this file.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: "http://127.0.0.1:8000" });
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    page.setDefaultNavigationTimeout(15000);
    await page.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
    await page.waitForFunction(() => document.querySelector("#mode-note")?.innerText.includes("API"));
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true,
      "mobile layout should not overflow horizontally");
    const unlabeledControls = await page.locator("input, textarea, select").evaluateAll((nodes) =>
      nodes.filter((node) => !node.labels?.length && !node.getAttribute("aria-label")).map((node) => node.id || node.tagName));
    assert.deepEqual(unlabeledControls, [], "form controls should have accessible labels");
    const unnamedButtons = await page.locator("button").evaluateAll((nodes) =>
      nodes.filter((node) => !node.innerText.trim() && !node.getAttribute("aria-label") && !node.getAttribute("title")).length);
    assert.equal(unnamedButtons, 0, "buttons should have accessible names");

    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.workspace.optin.v1")), null,
      "client data must not be stored before the user opts in");
    await page.locator("#local-save-toggle").click();
    assert.equal(await page.locator("#local-save-toggle").getAttribute("aria-pressed"), "true");
    await page.locator("#client-text").fill("We need a website for our business. Budget $5,000.");
    await page.locator("#project-type").selectOption("web");
    await page.locator("#analyse-button").click();
    await page.waitForFunction(() => document.querySelector("#review-content .readiness"));
    assert.match(await page.locator("#questions").innerText(), /website include/i);

    await page.getByRole("button", { name: "Edit Budget" }).click();
    await page.locator("#edit-value").fill("$5,000");
    await page.locator("#edit-source").selectOption("client");
    await page.locator("#edit-quote").fill("Budget $5,000.");
    await page.locator("#edit-form button[type=submit]").click();
    await page.waitForFunction(() => document.querySelector("#review-content").innerText.includes("Reviewed"));
    await page.locator("#copy-brief").click();
    await page.waitForFunction(() => document.querySelector("#toast").textContent === "Brief copied.");
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /Budget: \$5,000/);

    await page.locator("#reply-text").fill("Actually, we want a mobile app instead of a website.");
    const replyControlsOverlap = await page.evaluate(() => {
      const textarea = document.querySelector("#reply-text").getBoundingClientRect();
      const button = document.querySelector("#reply-button").getBoundingClientRect();
      return textarea.left < button.right && textarea.right > button.left &&
        textarea.top < button.bottom && textarea.bottom > button.top;
    });
    assert.equal(replyControlsOverlap, false, "reply textarea and submit button must not overlap on mobile");
    await page.locator("#reply-button").click();
    await page.waitForFunction(() => document.querySelector("#project-type").value === "mobile");
    const questions = await page.locator("#questions").innerText();
    assert.match(questions, /iOS, Android/i);
    assert.doesNotMatch(questions, /website include/i);
    assert.match(await page.locator("#review-content").innerText(), /Target platforms/i);
    await page.locator("#copy-questions").click();
    await page.waitForFunction(() => document.querySelector("#toast").textContent === "Questions copied for messaging.");
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /iOS, Android/i);
    await page.locator("#copy-brief").click();
    await page.waitForFunction(() => document.querySelector("#toast").textContent === "Brief copied.");
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /mobile project/i);

    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.locator("#project-type").inputValue(), "mobile");
    assert.equal(await page.locator("#client-text").inputValue(), "We need a website for our business. Budget $5,000.");
    assert.match(await page.locator("#questions").innerText(), /iOS, Android/i);
    assert.equal(await page.locator("#reply-history").isVisible(), true, "reply history should be available after reload");
    await page.locator("#reply-history summary").click();
    assert.match(await page.locator("#history-content").innerText(), /Actually, we want a mobile app/i);

    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#local-save-toggle").click();
    assert.equal(await page.locator("#local-save-toggle").getAttribute("aria-pressed"), "false");
    assert.equal(await page.locator("#client-text").inputValue(), "We need a website for our business. Budget $5,000.",
      "stopping local saving should not erase the active tab");
    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.workspace.optin.v1")), null,
      "opt-out should remove the saved client workspace");
    // Regression: the bakery workflow must show each source sentence only once
    // per field, even if the extractor returns duplicate evidence candidates.
    const bakeryPage = await context.newPage();
    await bakeryPage.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
    await bakeryPage.locator("#client-text").fill(
      "I own a bakery called Sweet Treats. I want a website where customers can view cakes, check prices and order online. " +
      "I also need online payment and home delivery. The website should work on mobile phones. " +
      "My budget is ₹30,000 and I want it completed within 20 days."
    );
    await bakeryPage.locator("#project-type").selectOption("web");
    await bakeryPage.locator("#analyse-button").click();
    await bakeryPage.waitForFunction(() => document.querySelector("#review-content .readiness"));
    await bakeryPage.locator("#reply-text").fill(
      "Yes, I need an admin panel to manage cakes and prices. Customers should also be able to track their orders. " +
      "Use a pink and white theme with a simple design."
    );
    const bakeryReplyGeometry = await bakeryPage.evaluate(() => {
      const textarea = document.querySelector("#reply-text");
      const button = document.querySelector("#reply-button");
      const form = document.querySelector("#reply-form");
      const rect = (node) => {
        const r = node.getBoundingClientRect();
        const s = getComputedStyle(node);
        return { x: r.x, y: r.y, top: r.top, right: r.right, bottom: r.bottom, left: r.left,
          width: r.width, height: r.height, position: s.position, display: s.display,
          zIndex: s.zIndex, gridRow: s.gridRow, margin: s.margin };
      };
      const b = button.getBoundingClientRect();
      return {
        form: rect(form), textarea: rect(textarea), button: rect(button),
        hitAtButtonCenter: document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2)?.outerHTML.slice(0, 300)
      };
    });
    console.log("BAKERY REPLY GEOMETRY", JSON.stringify(bakeryReplyGeometry));
    await bakeryPage.locator("#reply-button").click();
    await bakeryPage.waitForFunction(() =>
      [...document.querySelectorAll(".field-card .field-value")].some((node) => node.textContent.includes("pink and white theme"))
    );
    const bakeryEvidence = await bakeryPage.evaluate(() => {
      const normalize = (value) => value.normalize("NFKC")
        .replace(/[\u200B-\u200D\uFEFF]/g, "")
        .replace(/[\u00A0\u2007\u202F]/g, " ")
        .replace(/[“”]/g, '"').replace(/[‘’]/g, "'")
        .replace(/\s+/g, " ").replace(/[.,;:!?]+$/g, "").trim().toLocaleLowerCase();
      const cards = [...document.querySelectorAll(".field-card")];
      const findCard = (label) => cards.find((card) =>
        card.querySelector(".field-name")?.textContent.trim().startsWith(label));
      const duplicates = [];
      for (const card of cards) {
        const label = card.querySelector(".field-name")?.textContent.trim() || "unknown";
        const quotes = [...card.querySelectorAll(".quote span")].map((node) => normalize(node.textContent));
        for (const quote of new Set(quotes.filter((value, index) => quotes.indexOf(value) !== index))) {
          duplicates.push(label + ": " + quote);
        }
      }
      const deliverable = findCard("Deliverable");
      const features = findCard("Core features");
      const design = findCard("Design style");
      return {
        duplicates,
        deliverableQuotes: [...(deliverable?.querySelectorAll(".quote span") || [])].map((node) => node.textContent),
        features: features?.querySelector(".field-value")?.textContent || "",
        design: design?.querySelector(".field-value")?.textContent || "",
      };
    });
    assert.deepEqual(bakeryEvidence.duplicates, [], "each evidence sentence should appear once per field");
    assert.equal(bakeryEvidence.deliverableQuotes.some((quote) => /mobile phones/i.test(quote)), false,
      "mobile compatibility must not appear as deliverable evidence");
    assert.match(bakeryEvidence.features, /view cakes/i);
    assert.match(bakeryEvidence.features, /track orders/i);
    assert.match(bakeryEvidence.design, /pink and white theme/i);
    await bakeryPage.close();

    console.log("Playwright mobile E2E passed: privacy default, opt-in saving, capture, analysis, deliverable switch, reload restore, history, accessibility labels, and opt-out clear.");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
