"use strict";

var STATUSES = {
  scoping: 1,
  needs_answer: 1,
  changes_requested: 1,
  running: 1,
  review: 1,
  merged: 1,
  failed: 1
};

var tasks = new Map();
var order = [];
var seen = new Set();
var clock = 0;
var stickTop = false;
var sentPins = [];
var draftPin = null;
var commentOn = false;
var recorder = null;
var micStream = null;
var micChunks = [];
var toastTimer = 0;
var barBusy = false;
var activeVersion = "current";
var revertBusy = false;
var versionsSupported = true;
var versionState = {
  initial: { exists: true, label: "Initial project", updated_at: null, commit: null },
  previous: { exists: false, label: "", updated_at: null, commit: null },
  current: { exists: true, label: "Current version", updated_at: null, commit: null },
  can_revert: false
};

var conn = document.getElementById("conn");
var engineerBtn = document.getElementById("engineer");
var tabInitial = document.getElementById("tab-initial");
var tabPrevious = document.getElementById("tab-previous");
var tabCurrent = document.getElementById("tab-current");
var revertBtn = document.getElementById("revert-btn");
var versionNote = document.getElementById("version-note");
var versionNoteText = document.getElementById("version-note-text");
var jumpCurrentBtn = document.getElementById("jump-current");
var versionEmpty = document.getElementById("version-empty");
var overlayHint = document.getElementById("overlay-hint");
var commentToggle = document.getElementById("comment-toggle");
var overlay = document.getElementById("overlay");
var composer = document.getElementById("composer");
var pinText = document.getElementById("pin-text");
var pinCancel = document.getElementById("pin-cancel");
var pinSend = document.getElementById("pin-send");
var feed = document.getElementById("feed");
var empty = document.getElementById("empty");
var cards = document.getElementById("cards");
var form = document.getElementById("bar");
var draftBox = document.getElementById("draft");
var sendBtn = document.getElementById("send");
var micBtn = document.getElementById("mic");
var shotBtn = document.getElementById("shot");
var fileInput = document.getElementById("file");
var toastEl = document.getElementById("toast");
var liveFrame = document.getElementById("live");
var themeBtn = document.getElementById("theme-toggle");

function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  if (typeof url !== "string" || !url) return "";
  if (url.indexOf("/") === 0 && url.indexOf("//") !== 0 && url.indexOf(" ") === -1 && url.indexOf("\\") === -1) return url;
  if (/^https?:\/\//.test(url)) return url;
  return "";
}

function statusName(status) {
  return Object.prototype.hasOwnProperty.call(STATUSES, status) ? status : "scoping";
}

function blankTask(id) {
  return {
    id: id,
    source: "comment",
    raw_input: "",
    title: "",
    scope: "",
    acceptance: [],
    question: null,
    status: "scoping",
    branch: "",
    session_id: "",
    preview_url: "",
    before_png: "",
    after_png: "",
    history: [],
    pin: null
  };
}

function ensure(id) {
  var slot = tasks.get(id);
  if (slot) return slot;
  slot = {
    task: blankTask(id),
    progress: [],
    error: "",
    taskAt: 0,
    changesOpen: false,
    draftAnswer: "",
    draftChanges: "",
    busy: "",
    puttingLive: false,
    awaitingFailureNote: false
  };
  tasks.set(id, slot);
  order.unshift(id);
  stickTop = true;
  return slot;
}

function toast(message) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(function () { toastEl.hidden = true; }, 4000);
}

function versionUrl(slot) {
  if (slot === "initial") return "/versions/initial/?t=" + Date.now();
  if (slot === "previous") return "/versions/previous/?t=" + Date.now();
  return "/live/?t=" + Date.now();
}

function isEmptyVersionView() {
  if (!versionsSupported && activeVersion !== "current") return true;
  return activeVersion === "previous" && !(versionState.previous && versionState.previous.exists);
}

function renderVersionUi(reloadFrame) {
  var tabs = [tabInitial, tabPrevious, tabCurrent];
  tabs.forEach(function (btn) {
    if (!btn) return;
    var slot = btn.dataset.version;
    var selected = slot === activeVersion;
    btn.classList.toggle("active", selected);
    btn.setAttribute("aria-selected", selected ? "true" : "false");
  });
  if (tabPrevious) {
    var hasPrev = Boolean(versionsSupported && versionState.previous && versionState.previous.exists);
    tabPrevious.classList.toggle("is-empty", !hasPrev);
  }
  if (revertBtn) {
    var canRevert = Boolean(versionsSupported && versionState.can_revert && !revertBusy);
    revertBtn.disabled = !canRevert;
    revertBtn.title = canRevert
      ? "Return to the previous version and make it current (deletes the current version)"
      : "No previous version available";
  }
  var emptyView = isEmptyVersionView();
  if (liveFrame) {
    liveFrame.hidden = emptyView;
    if (!emptyView && reloadFrame) {
      liveFrame.src = versionUrl(activeVersion);
    }
  }
  if (versionEmpty) {
    versionEmpty.hidden = !emptyView;
    var titleEl = versionEmpty.querySelector(".version-empty-title");
    var copyEl = versionEmpty.querySelector(".version-empty-copy");
    if (!versionsSupported && activeVersion !== "current") {
      if (titleEl) titleEl.textContent = "Version history unavailable";
      if (copyEl) copyEl.textContent = "Version snapshots are unavailable in fake preview mode.";
    } else {
      if (titleEl) titleEl.textContent = "No previous version";
      if (copyEl) copyEl.textContent = "Nothing is on the Previous tab right now. Once a change is approved, the version before it is saved here.";
    }
  }
  if (versionNote && versionNoteText) {
    if (activeVersion === "current") {
      versionNote.hidden = true;
    } else {
      versionNote.hidden = false;
      if (activeVersion === "initial") {
        versionNoteText.textContent = "Viewing initial project (before changes). Client requests still apply to Current.";
      } else if (emptyView) {
        versionNoteText.textContent = "No previous version saved. Client requests still apply to Current.";
      } else {
        versionNoteText.textContent = "Viewing previous version. Client requests still apply to Current.";
      }
    }
  }
  if (overlayHint) {
    overlayHint.textContent = activeVersion === "current"
      ? "Click the spot you want to talk about"
      : "Click the spot you want to talk about (applies to Current version)";
  }
  if (commentToggle) {
    commentToggle.disabled = emptyView;
    if (emptyView && commentOn) setCommentMode(false);
  }
  renderPins();
}

function setActiveVersion(slot) {
  if (slot !== "initial" && slot !== "previous" && slot !== "current") return;
  activeVersion = slot;
  if (isEmptyVersionView() && commentOn) setCommentMode(false);
  renderVersionUi(true);
}

function fetchVersions(reloadIfRelevant) {
  return fetch("/versions", { headers: { "Accept": "application/json" } }).then(function (res) {
    if (res.status === 404) {
      versionsSupported = false;
      renderVersionUi(false);
      return;
    }
    if (!res.ok) return;
    return res.json().then(function (data) {
      if (!data) return;
      versionsSupported = true;
      versionState = data;
      var shouldReload = Boolean(reloadIfRelevant) && (activeVersion === "current" || activeVersion === "previous");
      renderVersionUi(shouldReload);
    });
  }).catch(function () {
    /* ignore transient version fetch errors */
  });
}

function revertToPrevious() {
  if (!versionsSupported || !versionState.can_revert || revertBusy) return;
  revertBusy = true;
  renderVersionUi(false);
  postJson("/versions/revert").then(function (result) {
    if (result.status === 409) {
      toast("No previous version to restore.");
      return fetchVersions(false);
    }
    if (!result.ok || !result.body) {
      toast("Couldn't return to the previous version. Try again.");
      return;
    }
    versionState = result.body;
    activeVersion = "current";
    renderVersionUi(true);
    toast("Returned to the previous version. Current version was deleted.");
  }).catch(function () {
    toast("Couldn't return to the previous version. Try again.");
  }).then(function () {
    revertBusy = false;
    renderVersionUi(false);
  });
}

function reloadLive() {
  if (activeVersion === "current" && liveFrame) {
    liveFrame.src = versionUrl("current");
  }
  fetchVersions(activeVersion === "previous");
}

function applyTask(task, at) {
  if (!task || !task.id) return;
  var slot = ensure(task.id);
  if (at < slot.taskAt) return;
  slot.taskAt = at;
  slot.task = task;
  slot.awaitingFailureNote = false;
  render();
}

function rawText(raw) {
  if (raw == null) return "";
  if (typeof raw === "string") return raw;
  try { return JSON.stringify(raw); } catch (err) { return ""; }
}

function heading(task) {
  if (task.title) return task.title;
  if (task.raw_input) return task.raw_input;
  return "New request";
}

function quote(task) {
  if (!task.raw_input || !task.title) return "";
  if (task.title.indexOf(String(task.raw_input).slice(0, 40)) !== -1) return "";
  return task.raw_input;
}

function statusLabel(slot) {
  var status = slot.task.status;
  if (status === "scoping") return "Understanding your request…";
  if (status === "needs_answer") return "A question for you";
  if (status === "running" && slot.puttingLive) return "Putting it live…";
  if (status === "running") return "Working on it…";
  if (status === "changes_requested") return "Updating your change…";
  if (status === "review") return "Ready for your review";
  if (status === "merged") return "Live on the site";
  if (status === "failed") return "Needs attention";
  return "Working on it…";
}

function sourceLabel(task) {
  if (task.source === "voice") return "Voice note";
  if (task.source === "screenshot") return "Screenshot";
  return "Comment";
}

function pinLabel(pin) {
  if (!pin) return "";
  if (pin.selector) {
    var name = String(pin.selector).replace(/^#/, "").replace(/[-_]/g, " ");
    return "On the " + name + " section";
  }
  return "Pinned on the page";
}

function failureMessage(slot) {
  if (slot.awaitingFailureNote) return "Something went wrong.";
  var history = slot.task.history || [];
  if (history.length) return history[history.length - 1];
  return "Something went wrong.";
}

function cardHtml(slot) {
  var task = slot.task;
  var status = statusName(task.status);
  var parts = [];
  var quoted = quote(task);
  var where = pinLabel(task.pin);
  var steps = slot.progress.filter(function (step) { return step.text; });
  var canAnswer = status === "needs_answer" && !slot.busy;
  var canReview = status === "review" && !slot.busy;
  parts.push('<article class="card" id="card-' + esc(task.id) + '" data-id="' + esc(task.id) + '">');
  parts.push('<span class="chip ' + status + '">' + esc(statusLabel(slot)) + "</span>");
  parts.push("<h3>" + esc(heading(task)) + "</h3>");
  if (quoted) parts.push('<p class="quote">' + esc(quoted) + "</p>");
  parts.push('<p class="meta">' + esc(sourceLabel(task)) + (where ? " · " + esc(where) : "") + "</p>");
  if (task.scope && status !== "scoping") parts.push('<p class="scope">' + esc(task.scope) + "</p>");
  if (steps.length && status !== "failed") {
    parts.push('<ol class="steps">');
    steps.forEach(function (step) { parts.push("<li>" + esc(step.text) + "</li>"); });
    parts.push("</ol>");
  }
  if (status === "needs_answer") {
    parts.push('<div class="question">');
    parts.push('<p class="q-label">We need one detail</p>');
    parts.push("<p>" + esc(task.question || "") + "</p>");
    parts.push('<label class="sr" for="answer-' + esc(task.id) + '">Your answer</label>');
    parts.push('<textarea id="answer-' + esc(task.id) + '" data-field="answer" maxlength="2000" placeholder="Your answer">' + esc(slot.draftAnswer) + "</textarea>");
    parts.push('<div class="inline-actions"><button type="button" class="btn btn-primary" data-action="send-answer"' + (canAnswer ? "" : " disabled") + ">Send answer</button></div>");
    parts.push("</div>");
  }
  if (status === "review") parts.push(reviewHtml(slot, canReview));
  if (status === "merged") parts.push('<p class="live-banner">Live on the site</p>');
  if (status === "failed") parts.push('<p class="fail">' + esc(failureMessage(slot)) + "</p>");
  if ((task.acceptance || []).length && (status === "review" || status === "merged")) {
    parts.push('<p class="see-label">What you should see</p><ul class="see">');
    task.acceptance.forEach(function (item) { parts.push("<li>" + esc(item) + "</li>"); });
    parts.push("</ul>");
  }
  parts.push(engineerHtml(slot));
  parts.push("</article>");
  return parts.join("");
}

function reviewHtml(slot, canReview) {
  var task = slot.task;
  var before = safeUrl(task.before_png);
  var after = safeUrl(task.after_png);
  var preview = safeUrl(task.preview_url);
  var html = "";
  var disabled = canReview ? "" : " disabled";
  if (before && after) {
    html += '<div class="shots"><figure><figcaption>Before</figcaption><img alt="Before" src="' + esc(before) + '"></figure>';
    html += '<figure><figcaption>After</figcaption><img alt="After" src="' + esc(after) + '"></figure></div>';
  } else if (preview) {
    html += '<p class="preview-link"><a href="' + esc(preview) + '" target="_blank" rel="noopener">Open the updated page</a></p>';
    html += '<iframe class="mini" title="Updated page" src="' + esc(preview) + '"></iframe>';
  }
  html += '<div class="actions">';
  html += '<button type="button" class="btn approve" data-action="approve"' + disabled + ">Approve</button>";
  html += '<button type="button" class="btn" data-action="toggle-changes"' + disabled + ">Request changes</button>";
  html += "</div>";
  if (slot.changesOpen) {
    html += '<div class="changes">';
    html += '<label class="sr" for="changes-' + esc(task.id) + '">What should be different?</label>';
    html += '<textarea id="changes-' + esc(task.id) + '" data-field="changes" maxlength="2000" placeholder="What should be different?">' + esc(slot.draftChanges) + "</textarea>";
    html += '<div class="inline-actions"><button type="button" class="btn btn-primary" data-action="send-changes"' + disabled + ">Send changes</button></div>";
    html += "</div>";
  }
  return html;
}

function engineerHtml(slot) {
  var task = slot.task;
  var raws = slot.progress.map(function (step) { return rawText(step.raw); }).filter(Boolean);
  var html = '<div class="engineer">';
  html += "<p>Branch: " + esc(task.branch || "—") + "</p>";
  html += "<p>Session: " + esc(task.session_id || "—") + "</p>";
  if (slot.error) html += "<p>Error: " + esc(slot.error) + "</p>";
  raws.forEach(function (line) { html += "<pre>" + esc(line) + "</pre>"; });
  html += "</div>";
  return html;
}

function captureFocus() {
  var el = document.activeElement;
  if (!el || !el.dataset) return null;
  var field = el.dataset.field;
  if (field !== "answer" && field !== "changes") return null;
  var card = el.closest ? el.closest(".card") : null;
  if (!card) return null;
  return { id: card.getAttribute("data-id"), field: field, start: el.selectionStart, end: el.selectionEnd };
}

function restoreFocus(saved) {
  if (!saved) return;
  var card = document.getElementById("card-" + saved.id);
  if (!card) return;
  var el = card.querySelector('[data-field="' + saved.field + '"]');
  if (!el) return;
  el.focus();
  if (typeof el.setSelectionRange === "function" && saved.start != null) {
    try { el.setSelectionRange(saved.start, saved.end); } catch (err) { /* caret restore is optional */ }
  }
}

function render() {
  var saved = captureFocus();
  if (empty) empty.hidden = order.length !== 0;
  if (cards) {
    cards.innerHTML = order.map(function (id) { return cardHtml(tasks.get(id)); }).join("");
  }
  if (stickTop && feed) feed.scrollTop = 0;
  stickTop = false;
  restoreFocus(saved);
  renderPins();
}

function renderPins() {
  var root = document.getElementById("pins");
  if (!root) return;
  if (activeVersion !== "current" && !draftPin) {
    root.innerHTML = "";
    return;
  }
  var html = activeVersion === "current"
    ? sentPins.map(function (pin, index) { return pinHtml(pin, index + 1); }).join("")
    : "";
  if (draftPin) html += pinHtml(draftPin, (activeVersion === "current" ? sentPins.length : 0) + 1);
  root.innerHTML = html;
}

function pinHtml(pin, number) {
  var x = Math.max(0, Math.min(1, Number(pin.viewX) || 0));
  var y = Math.max(0, Math.min(1, Number(pin.viewY) || 0));
  return '<span class="pin" style="--x:' + x.toFixed(4) + ";--y:" + y.toFixed(4) + '">' + number + "</span>";
}

function patchSlot(slot) {
  slot.taskAt = ++clock;
}

function applyEvent(event) {
  if (!event || !event.id || seen.has(event.id)) return;
  seen.add(event.id);
  var data = event.data || {};
  var dirty = false;
  if (data.task && data.task.id) {
    var stamped = ++clock;
    var fromEvent = ensure(data.task.id);
    if (stamped >= fromEvent.taskAt) {
      fromEvent.taskAt = stamped;
      fromEvent.task = data.task;
      fromEvent.awaitingFailureNote = false;
      dirty = true;
    }
  }
  if (!event.task_id) {
    if (dirty) render();
    return;
  }
  var slot = ensure(event.task_id);
  if (event.type === "run.progress") {
    slot.progress.push({ text: data.text || "", raw: data.raw });
    dirty = true;
  } else if (event.type === "run.started") {
    if (slot.task.status !== "merged" && slot.task.status !== "failed") {
      patchSlot(slot);
      slot.task.status = "running";
      if (data.branch) slot.task.branch = data.branch;
      if (data.session_id) slot.task.session_id = data.session_id;
      dirty = true;
    }
  } else if (event.type === "run.finished") {
    if (data.session_id) slot.task.session_id = data.session_id;
    dirty = true;
  } else if (event.type === "run.failed") {
    patchSlot(slot);
    slot.error = data.error || "";
    slot.task.status = "failed";
    slot.puttingLive = false;
    slot.busy = "";
    slot.awaitingFailureNote = true;
    dirty = true;
    hydrate(event.task_id);
  } else if (event.type === "task.answered") {
    patchSlot(slot);
    slot.busy = "";
    slot.draftAnswer = "";
    if (slot.task.status !== "merged" && slot.task.status !== "failed") {
      slot.task.status = "scoping";
      slot.task.question = null;
    }
    dirty = true;
  } else if (event.type === "task.approved") {
    if (slot.task.status !== "merged" && slot.task.status !== "failed") {
      patchSlot(slot);
      slot.puttingLive = true;
      slot.task.status = "running";
      slot.busy = "";
      dirty = true;
    }
  } else if (event.type === "task.changes_requested") {
    patchSlot(slot);
    slot.puttingLive = false;
    slot.changesOpen = false;
    slot.draftChanges = "";
    slot.busy = "";
    if (slot.task.status !== "merged" && slot.task.status !== "failed") slot.task.status = "changes_requested";
    dirty = true;
  } else if (event.type === "task.question") {
    if (data.question) slot.task.question = data.question;
    dirty = true;
  } else if (event.type === "preview.ready") {
    if (slot.task.status !== "merged" && slot.task.status !== "failed") {
      patchSlot(slot);
      slot.task.status = "review";
      slot.puttingLive = false;
      slot.busy = "";
      if (data.preview_url) slot.task.preview_url = data.preview_url;
      if (typeof data.before_png === "string") slot.task.before_png = data.before_png;
      if (typeof data.after_png === "string") slot.task.after_png = data.after_png;
      dirty = true;
    }
  } else if (event.type === "task.merged") {
    patchSlot(slot);
    slot.puttingLive = false;
    slot.busy = "";
    if (!data.task) slot.task.status = "merged";
    reloadLive();
    dirty = true;
  }
  if (dirty) render();
}

function hydrate(id) {
  fetch("/tasks/" + encodeURIComponent(id)).then(function (res) {
    if (!res.ok) throw new Error("missing");
    return res.json();
  }).then(function (task) {
    applyTask(task, ++clock);
  }).catch(function () {
    var slot = tasks.get(id);
    if (!slot) return;
    slot.awaitingFailureNote = false;
    render();
  });
}

function readJson(res) {
  return res.text().then(function (text) {
    var body = null;
    if (text) {
      try { body = JSON.parse(text); } catch (err) { body = null; }
    }
    return { ok: res.ok, status: res.status, body: body };
  });
}

function postJson(url, payload) {
  var opts = { method: "POST", headers: { "Accept": "application/json" } };
  if (payload !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(payload);
  }
  return fetch(url, opts).then(readJson);
}

function taskPath(id, action) {
  return "/tasks/" + encodeURIComponent(id) + "/" + action;
}

function sendFeedback(fd) {
  var at = ++clock;
  return fetch("/feedback", { method: "POST", body: fd }).then(readJson).then(function (result) {
    if (result.status === 400) {
      toast("Add a note, a voice recording, or a screenshot.");
      return false;
    }
    if (!result.ok) {
      toast("Couldn't send that. Try again.");
      return false;
    }
    if (result.body) applyTask(result.body, at);
    toast("Sent. We're on it.");
    return true;
  }).catch(function () {
    toast("Couldn't send that. Try again.");
    return false;
  });
}

function approve(id) {
  var slot = tasks.get(id);
  if (!slot || slot.task.status !== "review" || slot.busy) return;
  slot.busy = "approve";
  render();
  var at = ++clock;
  postJson(taskPath(id, "approve")).then(function (result) {
    if (result.status === 409) {
      toast("Approve is only available while a change is ready for review.");
      return;
    }
    if (!result.ok) {
      toast("Couldn't approve that. Try again.");
      return;
    }
    if (result.body) applyTask(result.body, at);
  }).catch(function () {
    toast("Couldn't approve that. Try again.");
  }).then(function () {
    var current = tasks.get(id);
    if (!current) return;
    current.busy = "";
    render();
  });
}

function sendAnswer(id) {
  var slot = tasks.get(id);
  if (!slot || slot.task.status !== "needs_answer" || slot.busy) return;
  var answer = slot.draftAnswer.trim();
  if (!answer) {
    toast("Write an answer first.");
    return;
  }
  slot.busy = "answer";
  render();
  var at = ++clock;
  postJson(taskPath(id, "answer"), { answer: answer }).then(function (result) {
    if (result.status === 409) {
      toast("That question is already closed.");
      return;
    }
    if (!result.ok) {
      toast("Couldn't send that answer. Try again.");
      return;
    }
    slot.draftAnswer = "";
    if (result.body) applyTask(result.body, at);
  }).catch(function () {
    toast("Couldn't send that answer. Try again.");
  }).then(function () {
    var current = tasks.get(id);
    if (!current) return;
    current.busy = "";
    render();
  });
}

function toggleChanges(id) {
  var slot = tasks.get(id);
  if (!slot || slot.task.status !== "review" || slot.busy) return;
  slot.changesOpen = !slot.changesOpen;
  render();
  if (slot.changesOpen) {
    var box = document.getElementById("changes-" + id);
    if (box) box.focus();
  }
}

function sendChanges(id) {
  var slot = tasks.get(id);
  if (!slot || slot.task.status !== "review" || slot.busy) return;
  var feedback = slot.draftChanges.trim();
  if (!feedback) {
    toast("Say what should be different.");
    return;
  }
  slot.busy = "changes";
  render();
  var at = ++clock;
  postJson(taskPath(id, "request-changes"), { feedback: feedback }).then(function (result) {
    if (result.status === 409) {
      toast("Request changes is only available while a change is ready for review.");
      return;
    }
    if (!result.ok) {
      toast("Couldn't send that. Try again.");
      return;
    }
    slot.draftChanges = "";
    slot.changesOpen = false;
    if (result.body) applyTask(result.body, at);
  }).catch(function () {
    toast("Couldn't send that. Try again.");
  }).then(function () {
    var current = tasks.get(id);
    if (!current) return;
    current.busy = "";
    render();
  });
}

function submitDraft() {
  if (barBusy) return;
  var text = draftBox.value.trim();
  if (!text) {
    toast("Write what you want changed.");
    return;
  }
  var fd = new FormData();
  fd.set("text", text);
  barBusy = true;
  sendBtn.disabled = true;
  sendFeedback(fd).then(function (ok) {
    if (ok) draftBox.value = "";
  }).then(function () {
    barBusy = false;
    sendBtn.disabled = false;
    draftBox.focus();
  });
}

function setCommentMode(on) {
  if (on && isEmptyVersionView()) return;
  commentOn = on;
  commentToggle.setAttribute("aria-pressed", on ? "true" : "false");
  commentToggle.classList.toggle("on", on);
  overlay.hidden = !on;
  if (!on) {
    composer.hidden = true;
    draftPin = null;
    renderPins();
  }
}

function readPin(event) {
  var rect = liveFrame.getBoundingClientRect();
  var width = rect.width || 1;
  var height = rect.height || 1;
  var vx = event.clientX - rect.left;
  var vy = event.clientY - rect.top;
  var viewX = Math.max(0, Math.min(1, vx / width));
  var viewY = Math.max(0, Math.min(1, vy / height));
  var pinX = viewX;
  var pinY = viewY;
  var selector = "";
  try {
    var doc = liveFrame.contentDocument;
    if (doc && doc.elementFromPoint) {
      var el = doc.elementFromPoint(vx, vy);
      var withId = el && el.closest ? el.closest("[id]") : null;
      if (withId && withId.id) selector = "#" + withId.id;
      var root = doc.documentElement;
      var win = doc.defaultView;
      var pageX = vx + (win ? win.scrollX : 0);
      var pageY = vy + (win ? win.scrollY : 0);
      var pageW = Math.max(root.scrollWidth, width, 1);
      var pageH = Math.max(root.scrollHeight, height, 1);
      pinX = Math.max(0, Math.min(1, pageX / pageW));
      pinY = Math.max(0, Math.min(1, pageY / pageH));
    }
  } catch (err) {
    selector = "";
  }
  return { viewX: viewX, viewY: viewY, pinX: pinX, pinY: pinY, selector: selector };
}

function placePin(info) {
  draftPin = info;
  composer.hidden = false;
  composer.style.setProperty("--x", String(info.viewX));
  composer.style.setProperty("--y", String(info.viewY));
  composer.classList.toggle("flip-x", info.viewX > 0.58);
  composer.classList.toggle("flip-y", info.viewY > 0.58);
  renderPins();
  pinText.focus();
}

function submitPin() {
  if (!draftPin) return;
  var text = pinText.value.trim();
  if (!text) {
    toast("Write a comment first.");
    return;
  }
  var fd = new FormData();
  var kept = { viewX: draftPin.viewX, viewY: draftPin.viewY };
  fd.set("text", text);
  fd.set("pin_x", String(draftPin.pinX));
  fd.set("pin_y", String(draftPin.pinY));
  fd.set("selector", draftPin.selector || "");
  pinSend.disabled = true;
  sendFeedback(fd).then(function (ok) {
    pinSend.disabled = false;
    if (!ok) return;
    if (activeVersion === "current") sentPins.push(kept);
    pinText.value = "";
    setCommentMode(false);
  });
}

function stopMicTracks() {
  if (!micStream) return;
  micStream.getTracks().forEach(function (track) { track.stop(); });
  micStream = null;
}

function toggleMic() {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    return;
  }
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    toast("Voice notes aren't available in this browser. Type your request instead.");
    return;
  }
  navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
    micStream = stream;
    var type = "";
    if (window.MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported("audio/webm")) type = "audio/webm";
    try {
      recorder = type ? new MediaRecorder(stream, { mimeType: type }) : new MediaRecorder(stream);
    } catch (err) {
      stopMicTracks();
      toast("Voice notes aren't available in this browser. Type your request instead.");
      return;
    }
    micChunks = [];
    recorder.ondataavailable = function (e) {
      if (e.data && e.data.size) micChunks.push(e.data);
    };
    recorder.onstop = function () {
      var blobType = recorder.mimeType || "audio/webm";
      var blob = new Blob(micChunks, { type: blobType });
      stopMicTracks();
      micBtn.classList.remove("recording");
      micBtn.setAttribute("aria-pressed", "false");
      micBtn.textContent = "Mic";
      if (!blob.size) {
        toast("We didn't catch any audio. Try again.");
        return;
      }
      var fd = new FormData();
      fd.set("audio", blob, "note.webm");
      var text = draftBox.value.trim();
      if (text) fd.set("text", text);
      sendFeedback(fd).then(function (ok) {
        if (ok && text) draftBox.value = "";
      });
    };
    recorder.start();
    micBtn.classList.add("recording");
    micBtn.setAttribute("aria-pressed", "true");
    micBtn.textContent = "Stop";
  }).catch(function () {
    toast("We couldn't use the microphone. Type your request instead.");
  });
}

function sendScreenshot(file) {
  if (!file) return;
  var fd = new FormData();
  fd.set("image", file, file.name || "screenshot.png");
  var text = draftBox.value.trim();
  if (text) fd.set("text", text);
  sendFeedback(fd).then(function (ok) {
    if (ok && text) draftBox.value = "";
  });
}

function savedTheme() {
  try {
    var saved = localStorage.getItem("warroom-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch (err) {}
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) return "dark";
  return "light";
}

function applyTheme(theme) {
  var dark = theme === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  if (!themeBtn) return;
  themeBtn.textContent = dark ? "☀ Light" : "☾ Dark";
  themeBtn.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
}

function toggleTheme() {
  var next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  try { localStorage.setItem("warroom-theme", next); } catch (err) {}
}

applyTheme(savedTheme());
if (themeBtn) themeBtn.addEventListener("click", toggleTheme);

engineerBtn.addEventListener("click", function () {
  var on = document.body.classList.toggle("show-engineer");
  engineerBtn.setAttribute("aria-pressed", on ? "true" : "false");
});

commentToggle.addEventListener("click", function () {
  setCommentMode(!commentOn);
});

overlay.addEventListener("click", function (event) {
  if (!commentOn) return;
  placePin(readPin(event));
});

pinCancel.addEventListener("click", function () {
  composer.hidden = true;
  draftPin = null;
  pinText.value = "";
  renderPins();
});

pinSend.addEventListener("click", submitPin);

pinText.addEventListener("keydown", function (event) {
  if (event.key === "Escape") {
    event.preventDefault();
    pinCancel.click();
  } else if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submitPin();
  }
});

form.addEventListener("submit", function (event) {
  event.preventDefault();
  submitDraft();
});

draftBox.addEventListener("keydown", function (event) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submitDraft();
  }
});

micBtn.addEventListener("click", toggleMic);

shotBtn.addEventListener("click", function () { fileInput.click(); });

fileInput.addEventListener("change", function () {
  var file = fileInput.files && fileInput.files[0];
  fileInput.value = "";
  if (file) sendScreenshot(file);
});

feed.addEventListener("input", function (event) {
  var card = event.target.closest ? event.target.closest(".card") : null;
  if (!card) return;
  var slot = tasks.get(card.getAttribute("data-id"));
  if (!slot) return;
  if (event.target.dataset.field === "answer") slot.draftAnswer = event.target.value;
  if (event.target.dataset.field === "changes") slot.draftChanges = event.target.value;
});

feed.addEventListener("click", function (event) {
  var btn = event.target.closest ? event.target.closest("button") : null;
  if (!btn) return;
  var card = btn.closest(".card");
  if (!card) return;
  var id = card.getAttribute("data-id");
  var action = btn.dataset.action;
  if (action === "approve") approve(id);
  if (action === "toggle-changes") toggleChanges(id);
  if (action === "send-changes") sendChanges(id);
  if (action === "send-answer") sendAnswer(id);
});

feed.addEventListener("keydown", function (event) {
  if (event.key !== "Enter" || event.shiftKey) return;
  var field = event.target.dataset ? event.target.dataset.field : "";
  if (field !== "answer" && field !== "changes") return;
  event.preventDefault();
  var card = event.target.closest(".card");
  if (!card) return;
  var id = card.getAttribute("data-id");
  if (field === "answer") sendAnswer(id);
  else sendChanges(id);
});

[tabInitial, tabPrevious, tabCurrent].forEach(function (btn) {
  if (!btn) return;
  btn.addEventListener("click", function () {
    setActiveVersion(btn.dataset.version);
  });
});

if (jumpCurrentBtn) {
  jumpCurrentBtn.addEventListener("click", function () {
    setActiveVersion("current");
  });
}

if (revertBtn) {
  revertBtn.addEventListener("click", revertToPrevious);
}

var stream = new EventSource("/events");
stream.onopen = function () {
  conn.textContent = "Live";
  conn.className = "conn ok";
};
stream.onerror = function () {
  conn.textContent = "Reconnecting…";
  conn.className = "conn";
};
stream.onmessage = function (message) {
  try {
    applyEvent(JSON.parse(message.data));
  } catch (err) {
    /* ignore a malformed event */
  }
};

render();
renderVersionUi(false);
fetchVersions(false);
