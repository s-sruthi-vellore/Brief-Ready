// Run with: node frontend/test-workspace-store.cjs
const assert = require("node:assert/strict");
require("./workspace-store.js");

function memoryStorage() {
  const values = new Map();
  return {
    getItem: (key) => values.has(key) ? values.get(key) : null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  };
}

const storage = memoryStorage();
const store = globalThis.BriefReadyStore.create(storage);
const draft = {
  clientText: "We need a website.",
  projectType: "web",
  replyText: "Budget $5,000.",
  response: { project_type: "web", analysis: { confirmed: [] } },
};
assert.equal(store.load(), null);
assert.equal(store.save(draft), true);
assert.deepEqual(store.load(), draft);
assert.equal(store.clear(), true);
assert.equal(store.load(), null);

const corrupt = memoryStorage();
corrupt.setItem("briefready.workspace.v1", "{not-json");
assert.equal(globalThis.BriefReadyStore.create(corrupt).load(), null);

const oldVersion = memoryStorage();
oldVersion.setItem("briefready.workspace.v1", JSON.stringify({ version: 0, value: draft }));
assert.equal(globalThis.BriefReadyStore.create(oldVersion).load(), null);

const failing = {
  getItem() { throw new Error("blocked"); },
  setItem() { throw new Error("quota"); },
  removeItem() { throw new Error("blocked"); },
};
const unavailable = globalThis.BriefReadyStore.create(failing);
assert.equal(unavailable.save(draft), false);
assert.equal(unavailable.load(), null);
assert.equal(unavailable.clear(), false);

console.log("Workspace persistence passed save, restore, clear, corrupt-data, version, and storage-failure checks.");
