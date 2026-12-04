"use strict";
// AI Office dashboard. All text from the project is inserted with textContent, never as HTML.
(function () {
  var REFRESH_MS = 2000;
  var state = null, skew = 0, filter = "all", openAgent = null, rosterKey = "";
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function nowS() { return Date.now() / 1000 + skew; }
  function ago(ts) {
    if (!ts) return "";
    var s = Math.max(0, nowS() - ts);
    if (s < 10) return "just now";
    if (s < 60) return Math.floor(s) + "s ago";
    if (s < 3600) return Math.floor(s / 60) + "m ago";
    if (s < 86400) return Math.floor(s / 3600) + "h ago";
    return Math.floor(s / 86400) + "d ago";
  }
  var WORDS = { qa: "QA", devops: "DevOps", ui: "UI", api: "API" };
  function pretty(name) {
    if (name === "office") return "Office";
    if (name === "ceo") return "You (CEO)";
    return String(name).split("-").map(function (w) { return WORDS[w] || (w.charAt(0).toUpperCase() + w.slice(1)); }).join(" ");
  }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }
  function initials(name) {
    if (name === "office") return "AI";
    if (name === "ceo") return "CEO";
    var p = String(name).split("-");
    return ((p[0] || "?")[0] + (p[1] ? p[1][0] : (p[0][1] || ""))).toUpperCase();
  }
  function areaOf(name) {
    if (name === "ceo") return "ceo";
    var a = state && state.agents.find(function (x) { return x.name === name; });
    return a ? a.area : "development";
  }
  function paint(node, area) { node.style.setProperty("--area", "var(--c-" + area + ")"); return node; }
  function avatar(name, cls) {
    var a = el("div", "avatar" + (cls ? " " + cls : ""), initials(name));
    a.setAttribute("aria-hidden", "true");
    return paint(a, areaOf(name));
  }
  function badge(status) {
    var label = { working: "Working", done: "Finished", idle: "Idle", off: "Not started" }[status] || status;
    return el("span", "badge " + status, label);
  }
  function doingText(a) {
    if (a.status === "working" && a.last) return a.last.detail;
    if (a.status === "done" && a.report) return "Reported: " + a.report.text;
    if (a.status === "done" && a.assignment) return "Done: " + a.assignment.detail;
    if (a.status === "idle") return "Waiting for you";
    return a.description;
  }

  // ---------- header + workflow ----------
  function renderHeader(d) {
    $("project").textContent = d.project;
    document.title = "AI Office · " + d.project;
    var office = d.agents[0];
    var pill = $("office-pill");
    pill.className = "pill " + office.status;
    $("office-state").textContent = office.status === "working" ? "Office is working" : office.status === "idle" ? "Waiting for you" : "Office not started";
    $("updated").textContent = d.updated ? "Updated " + ago(d.updated) : "";
    $("stat-active").textContent = d.agents.filter(function (a) { return a.name !== "office" && a.status === "working"; }).length;
    $("stat-actions").textContent = d.agents.reduce(function (n, a) { return n + a.actions; }, 0);
    $("stat-blocked").textContent = d.blocked;
    var pct = d.progress.total ? Math.round((100 * d.progress.done) / d.progress.total) : 0;
    $("ring-fill").style.strokeDasharray = pct + " 100";
    $("ring-pct").textContent = pct + "%";
    $("ring-sub").textContent = d.progress.done + "/" + d.progress.total + " done";
    $("ring").setAttribute("aria-label", pct + "% of tasks done");
  }

  function renderStages(d) {
    var ol = $("stages");
    ol.replaceChildren();
    var subs = { plan: "planned", assign: "assigned", build: "building", review: "in review", test: "testing", done: "complete" };
    d.stages.forEach(function (s) {
      var li = el("li", "stage" + (s.count ? " has flow" : "") + (s.count && s.key !== "plan" && s.key !== "done" ? " hot" : "") + (s.key === "done" ? " done-stage" : ""));
      li.appendChild(el("div", "node", String(s.count)));
      li.appendChild(el("div", "stage-label", s.label));
      li.appendChild(el("div", "stage-sub", s.count + " " + subs[s.key]));
      ol.appendChild(li);
    });
  }

  // ---------- team ----------
  function agentCard(a) {
    var b = el("button", "agent " + a.status);
    b.type = "button";
    paint(b, a.area);
    b.setAttribute("aria-label", pretty(a.name) + ", " + a.status + ". Open details");
    b.addEventListener("click", function () { openDrawer(a.name); });
    b.appendChild(avatar(a.name));
    var body = el("div");
    body.style.minWidth = "0";
    body.appendChild(el("div", "name", pretty(a.name)));
    body.appendChild(el("div", "doing", doingText(a)));
    var foot = el("div", "foot");
    foot.appendChild(badge(a.status));
    if (a.model) foot.appendChild(el("span", "badge model", a.model + (a.effort ? " · " + a.effort : "")));
    if (a.actions) foot.appendChild(el("span", "badge", plural(a.actions, "action", "actions")));
    if (a.tasks.length) foot.appendChild(el("span", "badge", plural(a.tasks.length, "task", "tasks")));
    if (a.last && a.status !== "off") foot.appendChild(el("span", "badge", ago(a.last.ts)));
    body.appendChild(foot);
    b.appendChild(body);
    return b;
  }

  function renderTeam(d) {
    var office = d.agents[0];
    var hero = el("div", "hero");
    hero.tabIndex = 0;
    hero.setAttribute("role", "button");
    hero.setAttribute("aria-label", "Office orchestrator details");
    hero.addEventListener("click", function () { openDrawer("office"); });
    hero.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDrawer("office"); } });
    hero.appendChild(avatar("office", "lg" + (office.status === "working" ? " on" : "")));
    var mid = el("div");
    mid.style.minWidth = "0";
    mid.appendChild(el("div", "title", "Office · orchestrator"));
    mid.appendChild(el("div", "now", office.last ? office.last.detail : "Not started. Run /ai-office:office <request> in Claude Code."));
    hero.appendChild(mid);
    hero.appendChild(badge(office.status));
    $("office-hero").replaceChildren(hero);

    var team = $("team");
    team.replaceChildren();
    d.areas.forEach(function (area) {
      var members = d.agents.filter(function (a) {
        return a.area === area.key && (filter === "all" || a.status !== "off");
      });
      if (!members.length) return;
      members.sort(function (x, y) { return (y.status === "working") - (x.status === "working"); });
      var sec = paint(el("div", "area"), area.key);
      sec.appendChild(el("div", "area-head", area.label));
      var grid = el("div", "agents");
      members.forEach(function (a) { grid.appendChild(agentCard(a)); });
      sec.appendChild(grid);
      team.appendChild(sec);
    });
    if (!team.childNodes.length) team.appendChild(el("p", "muted small", "No agent has started yet."));
  }

  // ---------- board ----------
  function renderBoard(d) {
    $("empty").hidden = d.exists;
    $("board-count").textContent = d.tasks.length ? d.tasks.length + " tasks" : "";
    var byCol = {};
    d.columns.forEach(function (c) { byCol[c.key] = []; });
    d.tasks.forEach(function (t) { (byCol[t.column] || byCol.todo).push(t); });
    var board = $("board");
    board.replaceChildren();
    d.columns.forEach(function (c) {
      var col = el("div", "col");
      var h = el("h3", null, c.label);
      h.appendChild(el("span", null, String(byCol[c.key].length)));
      col.appendChild(h);
      if (!byCol[c.key].length) col.appendChild(el("p", "col-empty", "Nothing here"));
      byCol[c.key].forEach(function (t) {
        var card = paint(el("article", "card"), t.owner ? areaOf(t.owner) : "docs");
        card.appendChild(el("div", "id", t.id));
        card.appendChild(el("div", "title", t.title || "(untitled)"));
        var meta = el("div", "meta");
        meta.appendChild(el("span", "st " + t.status, (t.status || "no status").replace(/_/g, " ")));
        if (t.owner) meta.appendChild(document.createTextNode(pretty(t.owner)));
        card.appendChild(meta);
        if (t.depends && !/^[-—]$/.test(t.depends)) card.appendChild(el("div", "meta", "Depends on " + t.depends));
        if (t.evidence) card.appendChild(el("div", "meta", "✓ " + t.evidence));
        col.appendChild(card);
      });
      board.appendChild(col);
    });
  }

  // ---------- side ----------
  function renderSide(d) {
    var needs = d.needs_ceo.slice();
    d.tasks.forEach(function (t) {
      if (t.status === "blocked" || t.status === "failed") needs.push(t.id + " is " + t.status + ": " + (t.title || ""));
    });
    $("needs").hidden = !needs.length;
    var nl = $("needs-list");
    nl.replaceChildren();
    needs.forEach(function (n) { nl.appendChild(el("li", null, n)); });

    var ml = $("messages");
    ml.replaceChildren();
    d.messages.slice().reverse().forEach(function (m) {
      var li = el("li", "msg");
      var to = el("div", "msg-to");
      to.appendChild(el("span", null, "To " + pretty(m.to)));
      to.appendChild(el("span", null, ago(m.ts)));
      li.appendChild(to);
      li.appendChild(el("div", "body", m.text));
      var st = m.status === "delivered"
        ? "✓ Delivered to " + pretty(m.delivered_to) + " " + ago(m.delivered_ts)
        : m.status === "queued" ? "● Queued: arrives at the next step of the " + (m.to === "office" ? "office" : "agent or the office")
        : "✕ Not signed by this computer. Not delivered.";
      li.appendChild(el("div", "state " + m.status, st));
      ml.appendChild(li);
    });
    $("messages-empty").hidden = d.messages.length > 0;

    var feed = $("feed");
    feed.replaceChildren();
    d.feed.slice(0, 80).forEach(function (e) {
      var li = el("li");
      li.appendChild(avatar(e.agent));
      var body = el("div");
      body.style.minWidth = "0";
      var who = el("div", "who", pretty(e.agent));
      who.appendChild(el("span", "when", ago(e.ts)));
      body.appendChild(who);
      body.appendChild(el("div", "what", e.detail));
      if (e.report) body.appendChild(el("div", "report", e.report));
      li.appendChild(body);
      feed.appendChild(li);
    });
    $("feed-empty").hidden = d.feed.length > 0;
  }

  // ---------- drawer ----------
  function openDrawer(name) {
    openAgent = name;
    $("drawer").hidden = false;
    $("scrim").hidden = false;
    renderDrawer();
    $("drawer-close").focus();
  }
  function closeDrawer() {
    openAgent = null;
    $("drawer").hidden = true;
    $("scrim").hidden = true;
  }
  function section(title, child) {
    var s = el("div", "d-sec");
    s.appendChild(el("h4", null, title));
    s.appendChild(child);
    return s;
  }
  function renderDrawer() {
    if (!openAgent || !state) return;
    var a = state.agents.find(function (x) { return x.name === openAgent; });
    if (!a) return closeDrawer();
    var body = $("drawer-body");
    body.replaceChildren();
    var head = el("div", "d-head");
    head.appendChild(avatar(a.name, "lg" + (a.status === "working" ? " on" : "")));
    var t = el("div");
    t.appendChild(el("h3", null, pretty(a.name)));
    var area = state.areas.find(function (x) { return x.key === a.area; });
    var line = el("div");
    line.appendChild(badge(a.status));
    line.appendChild(document.createTextNode(" "));
    line.appendChild(el("span", "muted small", (area ? area.label : "Orchestrator") + (a.model ? " · " + a.model + (a.effort ? " / " + a.effort + " effort" : "") : "")));
    t.appendChild(line);
    head.appendChild(t);
    body.appendChild(head);
    body.appendChild(el("p", "d-desc", a.description));

    if (a.assignment) body.appendChild(section("Assignment", el("div", "d-box", a.assignment.detail)));
    if (a.last) body.appendChild(section(a.status === "working" ? "Doing now" : "Last action", el("div", "d-box", a.last.detail + " · " + ago(a.last.ts))));
    if (a.report) body.appendChild(section("Last report", el("div", "d-box", a.report.text)));
    if (a.tasks.length) {
      var tl = el("ul", "d-list");
      a.tasks.forEach(function (x) {
        var li = el("li");
        li.appendChild(el("span", null, x.id + " · " + x.title));
        li.appendChild(el("span", "st " + x.status, x.status.replace(/_/g, " ")));
        tl.appendChild(li);
      });
      body.appendChild(section("Tasks on the board", tl));
    }
    var mine = state.feed.filter(function (e) { return e.agent === a.name; }).slice(0, 30);
    var al = el("ul", "d-list");
    mine.forEach(function (e) {
      var li = el("li");
      li.appendChild(el("span", null, e.detail));
      li.appendChild(el("span", "when", ago(e.ts)));
      al.appendChild(li);
    });
    if (!mine.length) al.appendChild(el("li", "muted", "No activity yet."));
    body.appendChild(section("Recent activity", al));

    var btn = el("button", "d-btn", "Message " + pretty(a.name));
    btn.type = "button";
    btn.addEventListener("click", function () { $("to").value = a.name; closeDrawer(); $("text").focus(); });
    body.appendChild(btn);
  }

  // ---------- composer ----------
  function buildRecipients(d) {
    var key = d.agents.map(function (a) { return a.name; }).join(",");
    if (key === rosterKey) return;
    rosterKey = key;
    var sel = $("to"), keep = sel.value || "office";
    sel.replaceChildren();
    var o = el("option", null, "Office (main)");
    o.value = "office";
    sel.appendChild(o);
    d.areas.forEach(function (area) {
      var g = document.createElement("optgroup");
      g.label = area.label;
      d.agents.filter(function (a) { return a.area === area.key; }).forEach(function (a) {
        var op = el("option", null, pretty(a.name));
        op.value = a.name;
        g.appendChild(op);
      });
      sel.appendChild(g);
    });
    sel.value = keep;
  }
  function note(text, err) {
    var n = $("composer-note");
    n.textContent = text;
    n.className = "composer-note small " + (err ? "err" : "muted");
  }
  function send(e) {
    e.preventDefault();
    var text = $("text").value.trim(), to = $("to").value;
    if (!text || !state) return;
    $("send").disabled = true;
    fetch("/api/message", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Office-Token": state.token },
      body: JSON.stringify({ to: to, text: text }),
    }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || r.status); return j; });
    }).then(function () {
      $("text").value = "";
      autosize();
      note("Sent to " + pretty(to) + ". It reaches them at their next step" + (to === "office" ? "." : ", or goes to the office if they aren't running."));
      tick();
    }).catch(function (err) {
      note("Not sent: " + err.message, true);
    }).then(function () { $("send").disabled = false; });
  }
  function autosize() {
    var t = $("text");
    t.style.height = "auto";
    t.style.height = Math.min(140, t.scrollHeight) + "px";
  }

  // ---------- loop ----------
  function render(d) {
    renderHeader(d);
    renderStages(d);
    renderTeam(d);
    renderBoard(d);
    renderSide(d);
    buildRecipients(d);
    renderDrawer();
  }
  function setLive(ok) {
    $("offline").hidden = ok;
    if (!ok) { $("office-pill").className = "pill down"; $("office-state").textContent = "Disconnected"; }
  }
  function tick() {
    if (document.hidden) return;
    fetch("/api/state", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { skew = d.now - Date.now() / 1000; state = d; render(d); setLive(true); })
      .catch(function () { setLive(false); });
  }

  document.querySelectorAll(".seg button").forEach(function (b) {
    b.addEventListener("click", function () {
      filter = b.getAttribute("data-filter");
      document.querySelectorAll(".seg button").forEach(function (x) { x.classList.toggle("on", x === b); });
      if (state) renderTeam(state);
    });
  });
  $("composer").addEventListener("submit", send);
  $("text").addEventListener("input", autosize);
  $("text").addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); }
  });
  $("drawer-close").addEventListener("click", closeDrawer);
  $("scrim").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && openAgent) closeDrawer(); });

  var THEMES = ["auto", "dark", "light"], theme = "auto";
  try { theme = localStorage.getItem("ai-office-theme") || "auto"; } catch (e) { /* storage blocked */ }
  function applyTheme() {
    if (theme === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", theme);
    $("theme").textContent = "Theme: " + theme;
  }
  $("theme").addEventListener("click", function () {
    theme = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
    try { localStorage.setItem("ai-office-theme", theme); } catch (e) { /* storage blocked */ }
    applyTheme();
  });
  applyTheme();

  tick();
  setInterval(tick, REFRESH_MS);
  document.addEventListener("visibilitychange", tick);
})();
