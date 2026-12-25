(function (root) {
  "use strict";
  const VERSION = 1;
  function create(storage, key = "briefready.workspace.v1") {
    return {
      save(value) {
        try {
          storage.setItem(key, JSON.stringify({ version: VERSION, savedAt: new Date().toISOString(), value }));
          return true;
        } catch (_) { return false; }
      },
      load() {
        try {
          const raw = storage.getItem(key);
          if (!raw) return null;
          const record = JSON.parse(raw);
          if (record?.version !== VERSION || !record.value || typeof record.value !== "object") return null;
          return record.value;
        } catch (_) { return null; }
      },
      clear() {
        try { storage.removeItem(key); return true; }
        catch (_) { return false; }
      },
    };
  }
  root.BriefReadyStore = { create };
})(typeof globalThis !== "undefined" ? globalThis : window);
