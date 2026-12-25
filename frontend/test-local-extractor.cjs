// Run with: node frontend/test-local-extractor.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
require("./field-rules.js");
require("./local-extractor.js");

const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "../backend/tests/dataset_20_cases.json"), "utf8"));
for (const item of cases) {
  const analysis = globalThis.BriefReadyLocal.analyse({ client_text: item.text, project_type: "web" }).analysis;
  assert.deepEqual(analysis.confirmed.map((x) => x.field).sort(), [...item.confirmed].sort(), `${item.id} confirmed`);
  assert.deepEqual(analysis.unclear.map((x) => x.field).sort(), [...item.unclear].sort(), `${item.id} unclear`);
  assert.deepEqual(analysis.unclear.filter((x) => x.conflict).map((x) => x.field).sort(), [...item.conflicts].sort(), `${item.id} conflicts`);
}

const updated = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a bakery website with online ordering. Launch in two weeks; launch in two months.",
  project_type: "web", reply_text: "Launch in two months. Budget between $4,000 and $6,000. Follow brand guidelines.",
}).analysis;
assert.equal(updated.confirmed.find((x) => x.field === "launch_date").value, "two months");
assert.match(updated.confirmed.find((x) => x.field === "budget").value, /between/);
assert.match(updated.confirmed.find((x) => x.field === "core_features").value, /online ordering/);

const question = globalThis.BriefReadyLocal.analyse({
  client_text: "Can you share brand guidelines or a design reference?",
  project_type: "web",
}).analysis;
assert.equal(question.confirmed.some((x) => x.field === "design_style"), false);
assert.equal(question.unclear.find((x) => x.field === "design_style").verification, "unsupported");

const overlapping = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a modern bakery website.",
  project_type: "web",
}).analysis;
assert.equal(overlapping.unclear.some((x) => x.field === "deliverable" && x.conflict), false);
const bakeryReply = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a modern bakery website with online ordering.",
  project_type: "web",
  reply_text: "The website should have five pages. We will provide images and written content.",
}).analysis;
assert.equal(bakeryReply.confirmed.find((x) => x.field === "deliverable").value, "modern bakery website");
assert.match(bakeryReply.confirmed.find((x) => x.field === "core_features").value, /online ordering/);

const replacementReply = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  reply_text: "Actually, we want a mobile app instead of a website.",
}).analysis;
assert.equal(replacementReply.confirmed.find((x) => x.field === "deliverable").value, "mobile app");
assert.equal(replacementReply.unclear.some((x) => x.field === "deliverable"), false);
assert.equal(replacementReply.confirmed.find((x) => x.field === "deliverable").evidence.some((x) => x.active === false), true);

const changedDeliverable = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  reply_text: "Actually, we need a mobile app.",
}).analysis;
assert.equal(changedDeliverable.unclear.find((x) => x.field === "deliverable").conflict, true);


const resolvedDeliverable = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  prior_replies: ["Actually, we want a mobile app instead of a website."],
  reply_text: "Correction: we will use a website after all.",
}).analysis;
assert.equal(resolvedDeliverable.unclear.some((x) => x.field === "deliverable"), false);
assert.equal(resolvedDeliverable.confirmed.find((x) => x.field === "deliverable").value, "website");
assert.equal(resolvedDeliverable.confirmed.find((x) => x.field === "deliverable").evidence.some((x) => x.active === false), true);

console.log(`Browser-only extractor passed ${cases.length} labelled cases and reply checks.`);

const dayFirstDate = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website with a launch date of 1 March 2027.",
  project_type: "web", reply_text: "Actually, the launch date is 1 April 2027.",
}).analysis;
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").value, "1 April 2027");
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.some((x) => x.source === "client"), true);
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.some((x) => x.source === "reply"), true);
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.find((x) => x.source === "client").active, false);
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.find((x) => x.source === "reply").active, true);
const unresolvedQuestions = globalThis.BriefReadyLocal.analyse({
  client_text: "We need both a website and a mobile app.",
  project_type: "web",
}).analysis;
assert.deepEqual(unresolvedQuestions.questions.map((x) => x.field), ["deliverable"]);
const brandingQuestions = globalThis.BriefReadyLocal.analyse({ client_text: "We need a new brand identity.", project_type: "branding" }).analysis;
assert.equal(brandingQuestions.missing.find((x) => x.field === "core_features").label, "Brand assets");
assert.match(brandingQuestions.questions.map((x) => x.text).join(" "), /brand personality/i);
assert.doesNotMatch(brandingQuestions.questions.map((x) => x.text).join(" "), /website pages/i);
const resolvedQuestions = globalThis.BriefReadyLocal.analyse({
  client_text: "We need both a website and a mobile app.",
  project_type: "web",
  reply_text: "Correction: we only need a website.",
}).analysis;
assert.equal(resolvedQuestions.unclear.some((x) => x.field === "deliverable"), false);
assert.equal(resolvedQuestions.confirmed.find((x) => x.field === "deliverable").value, "website");
assert.ok(resolvedQuestions.questions.every((x) => x.field !== "deliverable"));

const autoMobile = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website for our business.",
  project_type: "web",
  reply_text: "Actually, we want a mobile app instead of a website.",
});
assert.equal(autoMobile.project_type, "mobile");
assert.equal(autoMobile.analysis.missing.some((x) => x.field === "platform"), true);
assert.equal(autoMobile.analysis.missing.some((x) => x.field === "page_count"), false);
assert.match(autoMobile.analysis.questions.map((x) => x.text).join(" "), /iOS, Android/i);
assert.doesNotMatch(autoMobile.analysis.questions.map((x) => x.text).join(" "), /website include/i);

const autoWeb = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a mobile app.",
  project_type: "mobile",
  reply_text: "Correction: we need a website instead of a mobile app.",
});
assert.equal(autoWeb.project_type, "web");
assert.equal(autoWeb.analysis.missing.some((x) => x.field === "page_count"), true);
assert.equal(autoWeb.analysis.missing.some((x) => x.field === "platform"), false);

const autoBranding = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  reply_text: "Correction: we need a brand identity instead of a website.",
});
assert.equal(autoBranding.project_type, "branding");
assert.equal(autoBranding.analysis.missing.some((x) => x.field === "usage"), true);
assert.equal(autoBranding.analysis.missing.some((x) => x.field === "page_count" || x.field === "platform"), false);

const ambiguousType = globalThis.BriefReadyLocal.analyse({
  client_text: "We need both a website and a mobile app.",
  project_type: "web",
});
assert.equal(ambiguousType.project_type, "web");
