const byId = (id) => document.getElementById(id);
let activeSession = null;
let activeTab = "rounds";
let activeRoundTab = null;
let selectedWaitlist = "";
let showActiveWaitlistOnly = true;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function showNotice(message, isError = false) {
  const notice = byId("notice");
  notice.textContent = message;
  notice.classList.toggle("error", isError);
  notice.hidden = !message;
}

async function requestJson(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function readSelectedFile(inputId) {
  const file = byId(inputId).files[0];
  if (!file) return Promise.resolve(null);
  return file.text();
}

byId("setup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  showNotice("");
  try {
    const [schoolsCsv, applicantsCsv, reportingCsv] = await Promise.all([
      readSelectedFile("schools-file"),
      readSelectedFile("applicants-file"),
      readSelectedFile("reporting-file"),
    ]);
    const data = {
      seed: byId("seed").value.trim(),
      academic_year: Number(byId("academic-year").value),
      use_sample_reporting: byId("use-sample-reporting").checked,
    };
    if (schoolsCsv !== null) data.schools_csv = schoolsCsv;
    if (applicantsCsv !== null) data.applicants_csv = applicantsCsv;
    if (reportingCsv !== null) data.reporting_csv = reportingCsv;

    activeSession = await requestJson("/api/sessions", {
      method: "POST",
      body: JSON.stringify(data),
    });
    byId("use-sample-events").checked =
      activeSession.use_sample_reporting && activeSession.has_reporting_data;
    activeTab = "rounds";
    activeRoundTab = activeSession.current_round;
    selectedWaitlist = activeSession.waitlists[0]?.school_id || "";
    byId("dashboard").hidden = false;
    renderSimulation();
    showNotice("Round 1 is ready. Choose report outcomes below or use the sample reporting file.");
    byId("dashboard").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    showNotice(error.message, true);
  } finally {
    button.disabled = false;
  }
});

byId("new-run").addEventListener("click", async () => {
  if (activeSession?.session_id) {
    try {
      await fetch(`/api/sessions/${activeSession.session_id}`, { method: "DELETE" });
    } catch (_) {
      // The next run creates a fresh session even if cleanup cannot reach the server.
    }
  }
  activeSession = null;
  byId("dashboard").hidden = true;
  byId("setup-form").scrollIntoView({ behavior: "smooth", block: "center" });
  showNotice("Start a new run with another seed or different CSV files.");
});

byId("advance-round").addEventListener("click", async (event) => {
  if (!activeSession) return;
  const button = event.currentTarget;
  button.disabled = true;
  showNotice("");
  try {
    let payload;
    if (byId("use-sample-events").checked) {
      payload = { use_sample_events: true };
    } else {
      payload = { events: collectCustomEvents() };
    }
    activeSession = await requestJson(`/api/sessions/${activeSession.session_id}`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    activeRoundTab = activeSession.current_round;
    renderSimulation();
    showNotice(
      activeSession.closed
        ? "Admissions are closed. Unfilled seats are marked LAPSED."
        : `Round ${activeSession.current_round} is ready for reporting.`,
    );
  } catch (error) {
    showNotice(error.message, true);
  } finally {
    button.disabled = false;
  }
});

byId("use-sample-events").addEventListener("change", () => renderReportingEditor());

function collectCustomEvents() {
  return [...document.querySelectorAll(".report-row")].map((row) => ({
    applicant_id: row.dataset.applicantId,
    school_id: row.dataset.schoolId,
    outcome: row.querySelector("select").value,
    day_reported: Number(row.querySelector("input").value),
  }));
}

function renderSimulation() {
  if (!activeSession) return;
  const data = activeSession;
  byId("simulation-title").textContent = data.closed
    ? "Admissions closed"
    : `Round ${data.current_round}`;
  byId("simulation-subtitle").textContent =
    `${data.schools_count} schools · ${data.applicants_count} applications · ` +
    `${data.eligible_count} eligible · Seed ${data.seed}`;
  byId("seed-display").textContent = data.seed;
  byId("round-badge").textContent = data.closed ? "Closed" : `Round ${data.current_round}`;
  byId("metrics").replaceChildren(
    metric("Schools", data.schools_count, "participating"),
    metric("Eligible", data.eligible_count, `of ${data.applicants_count} applicants`),
    metric("Reserved seats", data.reserved_seats, "across all schools"),
    metric("Current holders", data.allotted_count, "one seat per applicant"),
  );
  renderReportingEditor();
  renderResults();
}

function metric(label, value, hint) {
  const card = element("div", undefined, "metric");
  card.append(element("span", label, "metric-label"));
  card.append(element("strong", value, "metric-value"));
  card.append(element("span", hint, "metric-hint"));
  return card;
}

function renderReportingEditor() {
  if (!activeSession) return;
  const editor = byId("reporting-editor");
  const useSamples = byId("use-sample-events").checked;
  const closed = activeSession.closed;
  byId("sample-events-toggle").hidden = closed;
  byId("use-sample-events").disabled = !activeSession.has_reporting_data;
  if (!activeSession.has_reporting_data) byId("use-sample-events").checked = false;
  byId("sample-event-note").hidden = closed || !useSamples;
  byId("pending-count").textContent = closed
    ? "No further rounds"
    : `${activeSession.pending.length} offers awaiting a report`;
  byId("report-title").textContent = closed ? "Simulation complete" : "Record reporting outcomes";
  byId("advance-round").hidden = closed;
  byId("advance-round").textContent =
    activeSession.current_round === 3
      ? "Process Round 3 & close admissions"
      : `Process reports & advance to Round ${activeSession.current_round + 1} →`;
  if (closed) {
    editor.replaceChildren(
      element("div", "Round 3 reporting is complete. Any seats still open are now lapsed.", "closed-banner"),
    );
    return;
  }
  if (useSamples) {
    editor.replaceChildren();
    return;
  }
  if (activeSession.pending.length === 0) {
    editor.replaceChildren(element("div", "No new offers this round. Advancing will still close the reporting window.", "empty-state"));
    return;
  }

  const wrapper = element("div", undefined, "report-table-wrap");
  const table = element("table", undefined, "report-table");
  const head = element("thead");
  const heading = element("tr");
  ["Applicant", "School", "Preference", "Outcome", "Reported day"].forEach((label) => {
    heading.append(element("th", label));
  });
  head.append(heading);
  const body = element("tbody");
  for (const offer of activeSession.pending) {
    const row = element("tr", undefined, "report-row");
    row.dataset.applicantId = offer.applicant_id;
    row.dataset.schoolId = offer.school_id;
    row.append(element("td", `${offer.name} (${offer.applicant_id})`));
    row.append(element("td", offer.school_id));
    row.append(element("td", `#${offer.preference_rank}`));
    const outcomeCell = element("td");
    const select = element("select");
    ["CONFIRM", "DECLINE", "NO_SHOW", "DOC_FAIL"].forEach((outcome) => {
      const option = element("option", outcome);
      option.value = outcome;
      select.append(option);
    });
    select.addEventListener("change", () => {
      if (select.value === "NO_SHOW") dayInput.value = "8";
    });
    outcomeCell.append(select);
    row.append(outcomeCell);
    const dayCell = element("td");
    const dayInput = document.createElement("input");
    dayInput.type = "number";
    dayInput.min = "1";
    dayInput.max = "30";
    dayInput.value = "2";
    dayInput.setAttribute("aria-label", `Reported day for ${offer.applicant_id}`);
    dayCell.append(dayInput);
    row.append(dayCell);
    body.append(row);
  }
  table.append(head, body);
  wrapper.append(table);
  editor.replaceChildren(wrapper);
}

document.querySelectorAll(".tab").forEach((button) => {
  button.addEventListener("click", () => {
    activeTab = button.dataset.tab;
    document.querySelectorAll(".tab").forEach((tab) => tab.classList.toggle("active", tab === button));
    renderResults();
  });
});

function renderResults() {
  if (!activeSession) return;
  const content = byId("results-content");
  if (activeTab === "rounds") content.replaceChildren(renderRoundResults());
  if (activeTab === "waitlists") content.replaceChildren(renderWaitlists());
  if (activeTab === "matrix") content.replaceChildren(renderSeatMatrix());
  if (activeTab === "applicants") content.replaceChildren(renderApplicants());
}

function renderRoundResults() {
  const wrapper = element("div");
  const roundNumbers = Object.keys(activeSession.rounds).map(Number).sort((a, b) => a - b);
  const controls = element("div", undefined, "results-controls");
  const roundSelectLabel = element("label", undefined, "filter-control");
  roundSelectLabel.append(element("span", "Show round"));
  const select = element("select");
  roundNumbers.forEach((round) => {
    const option = element("option", `Round ${round}`);
    option.value = String(round);
    option.selected = activeRoundTab === round;
    select.append(option);
  });
  select.addEventListener("change", () => {
    activeRoundTab = Number(select.value);
    renderResults();
  });
  roundSelectLabel.append(select);
  controls.append(roundSelectLabel);
  wrapper.append(controls);

  const records = activeSession.rounds[String(activeRoundTab)] || [];
  if (records.length === 0) {
    wrapper.append(element("div", `No allotment movements were made in Round ${activeRoundTab}.`, "empty-state"));
    return wrapper;
  }
  const summary = element("div", undefined, "summary-strip");
  const allotted = records.filter((record) => record.action === "ALLOTTED").length;
  const upgraded = records.filter((record) => record.action === "UPGRADED").length;
  summary.append(chip(`${records.length} movements`), chip(`${allotted} new allotments`), chip(`${upgraded} upgrades`));
  wrapper.append(summary);
  wrapper.append(makeTable(
    ["School", "Lottery rank", "Applicant", "Name", "Preference", "Seat bucket", "Action"],
    records.map((record) => [
      record.school_id,
      record.lottery_rank,
      record.applicant_id,
      record.name,
      `#${record.preference_rank}`,
      record.bucket,
      record.action,
    ]),
    (row, values) => {
      row.lastChild.className = `pill ${values[6] === "UPGRADED" ? "upgraded" : "active"}`;
    },
  ));
  return wrapper;
}

function renderWaitlists() {
  const wrapper = element("div");
  const controls = element("div", undefined, "results-controls");
  const schoolLabel = element("label", undefined, "filter-control");
  schoolLabel.append(element("span", "School"));
  const select = element("select");
  activeSession.waitlists.forEach((school) => {
    const option = element("option", `${school.school_id} · ${school.name}`);
    option.value = school.school_id;
    option.selected = selectedWaitlist === school.school_id;
    select.append(option);
  });
  select.addEventListener("change", () => {
    selectedWaitlist = select.value;
    renderResults();
  });
  schoolLabel.append(select);
  const activeLabel = element("label", undefined, "toggle-control");
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.checked = showActiveWaitlistOnly;
  checkbox.addEventListener("change", () => {
    showActiveWaitlistOnly = checkbox.checked;
    renderResults();
  });
  activeLabel.append(checkbox, element("span", "Active entries only"));
  controls.append(schoolLabel, activeLabel);
  wrapper.append(controls);

  const school = activeSession.waitlists.find((item) => item.school_id === selectedWaitlist);
  const entries = (school?.entries || []).filter((entry) => !showActiveWaitlistOnly || entry.active);
  if (!entries.length) {
    wrapper.append(element("div", "No entries match this waitlist filter.", "empty-state"));
    return wrapper;
  }
  wrapper.append(makeTable(
    ["Rank", "Applicant", "Name", "Preference", "Distance", "Band", "Priority", "Status"],
    entries.map((entry) => [
      entry.rank,
      entry.applicant_id,
      entry.name,
      `#${entry.preference_rank}`,
      `${Number(entry.distance_km).toFixed(3)} km`,
      entry.distance_band,
      entry.priority,
      entry.status,
    ]),
    (row, values) => {
      row.lastChild.className = `pill ${values[7] === "CONFIRMED" ? "active" : ""}`;
    },
  ));
  return wrapper;
}

function renderSeatMatrix() {
  const rows = activeSession.seat_matrices.map((matrix) => {
    const scConverted = matrix.converted.SC || 0;
    const stConverted = matrix.converted.ST || 0;
    const generalQuota = matrix.initial.GENERAL_RTE + scConverted + stConverted;
    return [
      matrix.school_id,
      matrix.entry_class,
      matrix.intake,
      matrix.reserved,
      `${matrix.initial.SC} / ${matrix.filled.SC} / ${scConverted}`,
      `${matrix.initial.ST} / ${matrix.filled.ST} / ${stConverted}`,
      `${generalQuota} / ${matrix.filled.GENERAL_RTE} / ${matrix.available.GENERAL_RTE}`,
      matrix.lapsed,
    ];
  });
  const wrapper = element("div");
  wrapper.append(element("p", "Quota and filled counts are shown as seats; SC/ST columns also show converted seats.", "muted table-caption"));
  wrapper.append(makeTable(
    ["School", "Entry class", "Intake", "Reserved", "SC quota / filled / converted", "ST quota / filled / converted", "General RTE quota / filled / open", "Lapsed"],
    rows,
  ));
  return wrapper;
}

function renderApplicants() {
  const rows = activeSession.applicants.map((applicant) => [
    applicant.applicant_id,
    applicant.name,
    applicant.category,
    applicant.eligible ? "Eligible" : "Ineligible",
    applicant.status,
    applicant.preferences.join(" → "),
    applicant.reason || "—",
  ]);
  return makeTable(
    ["Applicant", "Name", "Category", "Eligibility", "Status", "Preferences", "Reason"],
    rows,
  );
}

function chip(text) {
  return element("span", text, "summary-chip");
}

function makeTable(headers, rows, customizeRow) {
  const wrapper = element("div", undefined, "table-wrap");
  const table = element("table");
  const head = element("thead");
  const heading = element("tr");
  headers.forEach((label) => heading.append(element("th", label)));
  head.append(heading);
  const body = element("tbody");
  rows.forEach((values) => {
    const row = element("tr");
    values.forEach((value) => row.append(element("td", value)));
    if (customizeRow) customizeRow(row, values);
    body.append(row);
  });
  table.append(head, body);
  wrapper.append(table);
  return wrapper;
}
