"use strict";
// All board text is inserted with textContent, never as HTML.
(function () {
  var REFRESH_MS = 3000;
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }

  function ago(seconds) {
    if (seconds < 60) return "just now";
    if (seconds < 3600) return Math.floor(seconds / 60) + " min ago";
    if (seconds < 86400) return Math.floor(seconds / 3600) + " h ago";
    return Math.floor(seconds / 86400) + " d ago";
  }

  function card(t) {
    var c = el("article", "card");
    c.appendChild(el("div", "id", t.id));
    c.appendChild(el("div", "title", t.title || "(untitled)"));
    var meta = el("div", "meta");
    meta.appendChild(el("span", "chip " + t.status, t.status.replace(/_/g, " ") || "no status"));
    if (t.owner) meta.appendChild(document.createTextNode(t.owner));
    c.appendChild(meta);
    if (t.depends && t.depends !== "-" && t.depends !== "—") c.appendChild(el("div", "meta", "Depends on " + t.depends));
    if (t.evidence) c.appendChild(el("div", "meta", "Evidence: " + t.evidence));
    return c;
  }

  function render(d) {
    $("project").textContent = "· " + d.project;
    $("empty").hidden = d.exists;
    $("board").hidden = !d.exists;

    var counts = $("counts");
    counts.replaceChildren();
    var byCol = {};
    d.columns.forEach(function (c) { byCol[c.key] = []; });
    d.tasks.forEach(function (t) { (byCol[t.column] || byCol.todo).push(t); });
    if (d.exists) {
      d.columns.forEach(function (c) {
        var box = el("div", "count");
        box.appendChild(el("b", null, String(byCol[c.key].length)));
        box.appendChild(el("span", null, c.label));
        counts.appendChild(box);
      });
    }

    var board = $("board");
    board.replaceChildren();
    d.columns.forEach(function (c) {
      var col = el("div", "col");
      var h = el("h3", null, c.label);
      h.appendChild(el("span", null, String(byCol[c.key].length)));
      col.appendChild(h);
      if (!byCol[c.key].length) col.appendChild(el("p", "col-empty", "Nothing here"));
      byCol[c.key].forEach(function (t) { col.appendChild(card(t)); });
      board.appendChild(col);
    });

    var needs = d.needs_ceo.slice();
    d.tasks.forEach(function (t) {
      if (t.status === "blocked" || t.status === "failed") needs.push(t.id + " is " + t.status + ": " + (t.title || ""));
    });
    $("needs").hidden = needs.length === 0;
    var nl = $("needs-list");
    nl.replaceChildren();
    needs.forEach(function (n) { nl.appendChild(el("li", null, n)); });

    var log = $("log-list");
    log.replaceChildren();
    d.log.forEach(function (line) { log.appendChild(el("li", null, line)); });
    $("log-empty").hidden = d.log.length > 0;

    $("updated").textContent = d.updated
      ? "Board changed " + ago(Math.max(0, d.now - d.updated))
      : "Waiting for .ai-office/board.md";
  }

  function setLive(ok) {
    $("status-dot").className = "dot " + (ok ? "live" : "down");
    $("offline").hidden = ok;
  }

  function tick() {
    if (document.hidden) return;
    fetch("/api/board", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { render(d); setLive(true); })
      .catch(function () { setLive(false); });
  }

  tick();
  setInterval(tick, REFRESH_MS);
  document.addEventListener("visibilitychange", tick);
})();
