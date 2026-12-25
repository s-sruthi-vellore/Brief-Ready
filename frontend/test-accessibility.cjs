const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = __dirname;
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
const css = fs.readFileSync(path.join(root, "styles.css"), "utf8");

assert.match(html, /<a class="skip-link" href="#capture">Skip to client request<\/a>/,
  "keyboard users need a skip link to the first workflow step");
assert.match(html, /id="client-text"[^>]*aria-describedby="client-text-help char-count"/,
  "the request textarea must expose its helper and character limit");
assert.match(html, /id="char-count" role="status" aria-live="polite" aria-atomic="true"/,
  "character-count updates must be announced politely");
assert.match(html, /id="analyse-label" aria-live="polite" aria-atomic="true"/,
  "analysis progress label changes must be announced");
assert.match(html, /id="questions" class="question-list" aria-live="polite"/,
  "new client questions must be announced to assistive technology");
assert.match(css, /\.skip-link:focus\s*\{\s*transform:\s*translateY\(0\)/,
  "skip link must become visible when keyboard-focused");
assert.match(css, /\.panel:focus-visible\s*\{\s*outline:/,
  "keyboard focus on workflow panels must remain visible");
assert.match(css, /@media \(max-width: 790px\)/,
  "responsive single-column layout must remain present");

console.log("Accessible workspace navigation checks passed.");
