const status = document.querySelector("#status");
let timeOffset = "+05:30";

function showError(error) {
  status.textContent = error instanceof Error ? error.message : String(error);
}

function clearStatus() {
  status.textContent = "";
}

function offsetOf(iso) {
  const match = /([+-]\d{2}:\d{2}|Z)$/.exec(iso);
  return match ? match[1] : "+05:30";
}

function plantStamp(localValue) {
  if (!localValue) {
    throw new Error("time is required");
  }
  const withSeconds = localValue.length === 16 ? `${localValue}:00` : localValue;
  return `${withSeconds}${timeOffset}`;
}

async function send(method, url, payload) {
  const options = { method };
  if (payload !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(url, options);
  const text = await response.text();
  const body = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const detail = body && body.detail !== undefined ? body.detail : response.status;
    const message = typeof detail === "string" ? detail : JSON.stringify(detail);
    throw new Error(message);
  }
  return body;
}

function showTime(body) {
  timeOffset = offsetOf(body.now);
  document.querySelector("#now").textContent = body.now;
  document.querySelector("#speed").textContent = String(body.speed);
  document.querySelector("#paused").textContent = body.paused ? "yes" : "no";
  document.querySelector("#replay-start").textContent = body.replay_start;
  document.querySelector("#replay-end").textContent = body.replay_end ?? "—";
  for (const button of document.querySelectorAll("#speeds button")) {
    button.setAttribute(
      "aria-pressed",
      Number(button.dataset.speed) === body.speed ? "true" : "false",
    );
  }
}

async function refreshTime() {
  showTime(await send("GET", "/api/v1/time"));
}

function emptyItem(text) {
  const item = document.createElement("li");
  item.textContent = text;
  return item;
}

function renderFaults(body) {
  const faults = document.querySelector("#fault-list");
  const clouds = document.querySelector("#cloud-list");
  faults.replaceChildren();
  clouds.replaceChildren();
  if (body.faults.length === 0) {
    faults.append(emptyItem("No active faults"));
  }
  for (const fault of body.faults) {
    const item = document.createElement("li");
    item.textContent = `${fault.kind} ${fault.string_id} ×${fault.factor} ${fault.from} → ${fault.until}`;
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Remove";
    button.addEventListener("click", () => removeFault(fault.id));
    item.append(button);
    faults.append(item);
  }
  if (body.clouds.length === 0) {
    clouds.append(emptyItem("No cloud events"));
  }
  for (const event of body.clouds) {
    const item = document.createElement("li");
    item.textContent = `${event.string_ids.join(", ")} ×${event.factor} ${event.from} → ${event.until}`;
    clouds.append(item);
  }
}

async function refreshFaults() {
  renderFaults(await send("GET", "/api/v1/control/faults"));
}

async function removeFault(id) {
  clearStatus();
  try {
    await send("DELETE", `/api/v1/control/faults/${id}`);
    await refreshFaults();
  } catch (error) {
    showError(error);
  }
}

document.querySelector("#speeds").addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) {
    return;
  }
  clearStatus();
  try {
    showTime(await send("POST", "/api/v1/control/clock", { speed: Number(button.dataset.speed) }));
  } catch (error) {
    showError(error);
  }
});

document.querySelector("#jump-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearStatus();
  try {
    const jumpTo = plantStamp(document.querySelector("#jump-to").value);
    showTime(await send("POST", "/api/v1/control/clock", { jump_to: jumpTo }));
  } catch (error) {
    showError(error);
  }
});

document.querySelector("#reload").addEventListener("click", async () => {
  clearStatus();
  try {
    const body = await send("POST", "/api/v1/control/reload");
    const coverage = body.date_coverage.length ? body.date_coverage.join(", ") : "none";
    document.querySelector("#reload-status").textContent =
      `Loaded ${body.loaded_files} file(s): ${coverage}`;
    await refreshTime();
    await refreshFaults();
  } catch (error) {
    showError(error);
  }
});

document.querySelector("#fault-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearStatus();
  try {
    await send("POST", "/api/v1/control/faults", {
      string_id: document.querySelector("#fault-string").value.trim(),
      kind: document.querySelector("#fault-kind").value,
      factor: Number(document.querySelector("#fault-factor").value),
      from: plantStamp(document.querySelector("#fault-from").value),
      until: plantStamp(document.querySelector("#fault-until").value),
    });
    event.target.reset();
    document.querySelector("#fault-factor").value = "0.5";
    await refreshFaults();
  } catch (error) {
    showError(error);
  }
});

document.querySelector("#cloud-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearStatus();
  try {
    const stringIds = document
      .querySelector("#cloud-strings")
      .value.split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    await send("POST", "/api/v1/control/cloud", {
      string_ids: stringIds,
      factor: Number(document.querySelector("#cloud-factor").value),
      from: plantStamp(document.querySelector("#cloud-from").value),
      until: plantStamp(document.querySelector("#cloud-until").value),
    });
    event.target.reset();
    document.querySelector("#cloud-factor").value = "0.5";
    await refreshFaults();
  } catch (error) {
    showError(error);
  }
});

async function tick() {
  try {
    await refreshTime();
  } catch (error) {
    showError(error);
  }
}

tick();
refreshFaults().catch(showError);
setInterval(tick, 1000);
