const $ = (id) => document.getElementById(id);
let current,
  page = 0;
function add(box, tag, value) {
  let el = document.createElement(tag);
  el.textContent = value;
  box.append(el);
  return el;
}
function time(t) {
  return t.slice(0, 16).replace("T", " ") + " UTC";
}
const money = (x) => x.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
async function api(path = "", data) {
  const res = await fetch(
    "/api/runs" + path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : {},
  );
  const result = await res.json();
  if (!res.ok)
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : "Check the request and note length.",
    );
  return result;
}
async function busy(task, message = "") {
  document.querySelectorAll("main,nav").forEach((el) => (el.inert = true));
  $("status").textContent = message;
  try {
    await task();
    $("status").textContent = "";
  } catch (e) {
    $("status").textContent = e.message;
    window.scrollTo(0, 0);
  } finally {
    document.querySelectorAll("main,nav").forEach((el) => (el.inert = false));
  }
}
async function load(id) {
  const data = await api();
  const r = await api("/" + (id || data.runs[0].id));
  current = r;
  $("runs").replaceChildren();
  for (const x of data.runs)
    $("runs").add(
      new Option(
        time(x.created) + " · " + x.id.slice(0, 7) + " · " + x.state,
        x.id,
      ),
    );
  $("runs").value = r.id;
  $("cloud").disabled = !data.ai;
  $("config").textContent = data.ai
    ? "AI is optional. Verify the draft before approval."
    : "Local mode. AI requires OPENAI_API_KEY and OPENAI_MODEL.";
  $("state").textContent =
    data.database +
    "  /  " +
    r.maker +
    "  /  v" +
    r.version +
    "  ·  " +
    r.state;
  const count = r.report.cases.length,
    n = Object.values(r.risks).reduce((a, b) => a + b, 0);
  $("metrics").replaceChildren();
  for (const [title, value, caption, key] of [
    ["Matched", count - n, "of " + count + " case keys", "Clear"],
    ["Exceptions", n, "Need investigation", "Exceptions"],
    ["P1 · Urgent", r.risks.P1 || 0, "Review first", "P1"],
    [
      "P2 / P3",
      (r.risks.P2 || 0) + " / " + (r.risks.P3 || 0),
      "Standard / timing",
      "Other",
    ],
  ]) {
    let card = add($("metrics"), "article", title);
    add(card, "b", value).className = key;
    add(card, "span", caption);
  }
  $("totals").replaceChildren();
  for (const x of r.report.controls) {
    const line = add($("totals"), "div", "");
    line.className = "control";
    add(line, "b", x.currency + "  " + money(x.delta));
    add(
      line,
      "span",
      "Bank " + money(x.bank) + "  /  Ledger " + money(x.ledger),
    );
  }
  $("summary").textContent = r.summary;
  $("draft").textContent = r.draft ? "AI draft · verify — " + r.draft : "";
  $("history").replaceChildren();
  add($("history"), "h3", "Decision history");
  for (const e of r.history) {
    let line = add($("history"), "article", "");
    add(line, "b", e.action + " · " + e.actor);
    add(line, "span", time(e.time));
    add(line, "p", e.note);
  }
  $("agents").replaceChildren();
  $("trace").replaceChildren();
  for (const event of r.trace)
    add($("trace"), "li", event.name + " · " + event.detail);
  for (const name of [
    "Supervisor",
    "Reconciliation",
    "Risk",
    "Investigation",
    "Reporting",
  ]) {
    const a = add($("agents"), "article", "");
    add(a, "b", name);
    const ev = r.trace.findLast((x) => x.name === name);
    add(
      a,
      "span",
      name === "Supervisor"
        ? "Dispatched " +
            r.trace.filter(
              (x) => x.name === "Supervisor" && x.detail.includes("Dispatch"),
            ).length +
            " specialists"
        : ev?.detail || "Skipped · all matched",
    );
  }
  $("filter").value = "Exceptions";
  page = 0;
  draw();
  review();
  $("desk").hidden = false;
}
function draw() {
  const f = $("filter").value;
  const list = current.report.cases.filter(
    (c) =>
      f === "All" ||
      (f === "Exceptions" ? c.priority !== "Clear" : c.priority === f),
  );
  $("cases").replaceChildren();
  for (const c of list.slice(page * 12, page * 12 + 12)) {
    const row = $("cases").insertRow();
    row.onclick = () => inspect(c);
    add(row.insertCell(), "b", c.priority).className = "pill " + c.priority;
    const ref = row.insertCell();
    add(ref, "button", c.reference).className = "link";
    add(ref, "span", c.account);
    row.insertCell().textContent = c.reason;
    row.insertCell().textContent = c.currency + " " + money(c.delta);
  }
  $("range").textContent = list.length
    ? 1 +
      page * 12 +
      "–" +
      Math.min(page * 12 + 12, list.length) +
      " of " +
      list.length +
      " · Select a reference for evidence"
    : "No cases in this view";
  $("back").disabled = page === 0;
  $("next").disabled = (page + 1) * 12 >= list.length;
}
function inspect(c) {
  $("ref").textContent = c.account + " / " + c.reference;
  const box = $("evidence");
  box.replaceChildren();
  add(box, "h2", c.priority + " · " + c.reason);
  add(box, "p", c.rationale);
  for (const side of ["bank", "ledger"]) {
    add(box, "h3", side === "bank" ? "Bank statement" : "Cash ledger");
    if (!c[side].length) add(box, "p", "No entry");
    for (const row of c[side])
      add(
        box,
        "p",
        "Line " +
          row.line +
          " · " +
          row.date +
          " · " +
          c.currency +
          " " +
          money(row.amount),
      );
  }
  if (c.check) {
    add(box, "h3", "Suggested first check");
    add(box, "p", c.check);
    add(box, "h3", "Alternative");
    add(box, "p", c.alternative);
  }
  $("detail").showModal();
}
function review() {
  const author = $("actor").value === current.maker,
    returned = current.state === "Returned",
    done = current.state === "Approved";
  $("title").textContent = done
    ? "Report approved"
    : returned
      ? "Revision requested"
      : "Awaiting decision";
  $("hint").textContent = done
    ? "Final version. Review history below."
    : returned
      ? author
        ? "Add a correction note. The original findings remain attached."
        : "Switch to " + current.maker + " to resubmit."
      : author
        ? "Switch to another reviewer under Acting as."
        : "Check the evidence and decision history before signing off.";
  $("decision").hidden = done || returned !== author;
  $("return").hidden = returned;
  $("approve").textContent = returned ? "Resubmit" : "Approve report";
  $("note").value = "";
}
function decide(action) {
  const note = $("note").value.trim();
  if (note.length < 5) {
    $("note").setCustomValidity("Enter at least 5 characters.");
    $("note").reportValidity();
    return;
  }
  busy(async () => {
    await api("/" + current.id + "/review", {
      actor: $("actor").value,
      version: current.version,
      action,
      note,
    });
    await load(current.id);
  });
}
$("note").oninput = () => $("note").setCustomValidity("");
$("actor").onchange = () => {
  if (current) review();
};
$("approve").onclick = () =>
  decide(current.state === "Returned" ? "Resubmit" : "Approve");
$("return").onclick = () => decide("Return");
$("filter").onchange = () => {
  page = 0;
  draw();
};
$("back").onclick = () => {
  page--;
  draw();
};
$("next").onclick = () => {
  page++;
  draw();
};
$("close").onclick = () => $("detail").close();
$("refresh").onclick = () => busy(() => load(current?.id));
$("runs").onchange = () => busy(() => load($("runs").value));
$("new").onclick = () => {
  $("setup").hidden = false;
};
$("cancel").onclick = () => {
  $("setup").hidden = true;
  $("cloud").checked = false;
};
$("run").onclick = () =>
  busy(async () => {
    const data = { actor: $("actor").value, cloud: $("cloud").checked };
    $("cloud").checked = false;
    for (const name of ["bank", "ledger"]) {
      const file = $(name).files[0];
      if (file) {
        if (file.size > 1000000) throw Error("Files must be 1 MB or smaller.");
        data[name] = new TextDecoder("utf-8", { fatal: true }).decode(
          await file.arrayBuffer(),
        );
      }
    }
    const report = await api("", data);
    await load(report.id);
    $("bank").value = $("ledger").value = "";
    $("setup").hidden = true;
  }, "Running the agents…");
$("download").onclick = () => {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(current, null, 2)], { type: "application/json" }),
  );
  link.download = "meridian-" + current.id + "-v" + current.version + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
busy(() => load(), "Loading…");
