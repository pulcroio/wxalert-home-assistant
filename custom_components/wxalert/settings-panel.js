const groups = {
  warnings: "Warnings",
  watches: "Watches",
  advisories: "Advisories",
  other: "Other",
};
const feedLabels = {
  connecting: "Connecting to WxAlert",
  current: "Live feed connected",
  incomplete: "Feed update is incomplete. Showing alerts known so far.",
  reconnecting: "Reconnecting. Showing last known alerts.",
  stopped: "Alert delivery has stopped. Showing last known alerts.",
  not_loaded: "The WxAlert installation is unavailable.",
};
const alertStatuses = {
  active: "Active", scheduled: "Scheduled", started: "Started", cancelled: "Cancelled", expired: "Expired",
  fallback: "Started as fallback",
};
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const modeNames = { individual: "Individual alerts", highest: "Highest active alert" };

function workflowHelp(id, label, text) {
  return `
    <div class="tooltip-anchor">
      <button class="tooltip-button" type="button" aria-label="${label}" aria-describedby="${id}">
        <ha-icon icon="mdi:information-outline"></ha-icon>
      </button>
      <div id="${id}" class="tooltip" role="tooltip" hidden>
        <span class="tooltip-arrow" aria-hidden="true"></span>
        <div class="tooltip-inner">${text}</div>
      </div>
    </div>`;
}

const layout = `
  <style>
    :host {
      display: block; min-height: 100%; color: var(--primary-text-color, #102c34);
      background: var(--primary-background-color, #edf4f4);
      font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif);
      --muted: var(--secondary-text-color, #496068);
      --border: var(--divider-color, #d4e2e4);
      --card: var(--card-background-color, #fff);
      --accent: var(--primary-color, #007d71);
    }
    * { box-sizing: border-box; }
    [hidden] { display: none !important; }
    .shell { width: min(100% - 2rem, 62rem); margin: auto; padding: 1.35rem 0 3rem; }
    .hero { background: linear-gradient(117deg, #0b2b3a, #105449); color: #f0fffb;
      padding: clamp(1rem, 4vw, 2rem); border-radius: 1.35rem; }
    .hero-head { display: flex; gap: .8rem; align-items: center; }
    .brand-mark { width: clamp(2.5rem, 7vw, 3.25rem); height: auto; flex: none; border-radius: .7rem; }
    .hero .byline { margin-top: .1rem; font-size: .95rem; }
    .byline a { color: #e2fff8; font-weight: 700; text-underline-offset: .18rem; }
    .byline a:focus-visible { outline-color: #e2fff8; }
    .version { margin-inline-start: .6rem; white-space: nowrap; font-size: .85rem; }
    h1, h2, h3, p { margin: 0; }
    h1 { font-size: clamp(1.65rem, 4vw, 2.3rem); letter-spacing: -.04em; }
    h2 { font-size: 1.3rem; }
    h3 { font-size: 1rem; }
    p { line-height: 1.55; }
    .hero p { color: #c9efe7; margin-top: .45rem; }
    .menu { min-width: 2.75rem; }
    nav { display: flex; flex-wrap: wrap; gap: .4rem; margin: 1rem 0; }
    button, input, select { font: inherit; }
    button { min-height: 2.75rem; border: 1px solid var(--border); border-radius: .65rem; padding: .55rem .9rem;
      background: var(--card); color: inherit; cursor: pointer; }
    button[aria-pressed=true] { font-weight: 700; box-shadow: inset 0 -3px var(--accent); }
    button.primary { background: #006e61; color: white; border: 0; font-weight: 650; }
    button.danger { color: #fff; background: #a4362b; border: 0; }
    button:disabled { opacity: .6; cursor: default; }
    a { color: var(--accent); }
    :focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 1rem; padding: clamp(1rem, 3vw, 1.5rem); }
    .toolbar { display: flex; flex-wrap: wrap; gap: .8rem; align-items: end; margin: 1rem 0 .75rem; }
    .toolbar label:first-child { flex: 1 1 20rem; }
    label { display: grid; gap: .35rem; font-weight: 600; }
    input[type=search], select { color: inherit; background: var(--card); border: 1px solid var(--border);
      padding: .65rem .75rem; min-height: 2.75rem; width: 100%; border-radius: .6rem; }
    input[type=checkbox] { accent-color: var(--accent); width: 1.15rem; height: 1.15rem; flex: none; }
    .check { display: flex; align-items: center; min-height: 2.75rem; gap: .5rem; }
    .workflows { border: 1px solid var(--border); border-radius: .65rem; min-inline-size: 0;
      margin: 1rem 0; padding: .65rem .9rem .9rem; }
    .workflows legend { padding-inline: .35rem; font-weight: 700; }
    .workflow-heading, .takeover-setting { display: flex; align-items: center; justify-content: space-between; gap: .35rem; }
    .workflow-heading input[type=radio] { accent-color: var(--accent); flex: none; }
    .workflow + .workflow { margin-top: .5rem; }
    .takeover-setting { margin-top: .35rem; }
    .tooltip-anchor { position: relative; flex: none; }
    .tooltip-button { display: grid; place-items: center; border: 0; padding: 0; width: 2.75rem; }
    .tooltip-button ha-icon { color: var(--muted); --mdc-icon-size: 1.1rem; }
    .tooltip { z-index: 1; position: absolute; inset-block-start: 100%; inset-inline-end: 0;
      width: min(17rem, calc(100vw - 4rem)); padding-block-start: .4rem; }
    .tooltip-inner { padding: .45rem .65rem; border-radius: .375rem; background: #212529;
      color: #fff; font-size: .875rem; line-height: 1.4; text-align: center; }
    .tooltip-arrow { position: absolute; inset-block-start: 0; inset-inline-end: .9rem;
      width: 0; height: 0; border-inline: .48rem solid transparent; border-block-end: .45rem solid #212529; }
    .group { border-top: 1px solid var(--border); margin-top: 1.1rem; padding-top: 1rem; }
    .group-header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: .35rem; }
    .choices { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: .25rem .8rem; margin-top: .35rem; }
    .choice { display: flex; min-height: 2.65rem; gap: .55rem; align-items: flex-start;
      padding-block: .3rem; line-height: 1.25rem; overflow-wrap: anywhere; font-weight: 450; }
    .choice input[type=checkbox] { margin: .05rem 0 0; }
    .choice ha-icon { flex: none; color: var(--accent); --mdc-icon-size: 1.15rem; }
    .choice[data-critical] { font-weight: 700; }
    .recommendation { display: block; font-size: .8rem; font-weight: 500; color: var(--muted); }
    .subtle { font-size: .9rem; color: var(--muted); }
    .status { line-height: 1.45; margin: .7rem 0; }
    .status[data-error] { color: var(--error-color, #a4362b); }
    .action-feedback[data-tone] { margin-top: .8rem; padding: .75rem 1rem; border-radius: .55rem;
      border-inline-start: .3rem solid; font-weight: 650; }
    .action-feedback[data-tone=success] { border-color: #25804c; background: #d9f4e4; color: #145633; }
    .action-feedback[data-tone=pending] { border-color: #286b9b; background: #e2eff9; color: #174b70; }
    .action-feedback[data-tone=error] { border-color: #af3940; background: #fde9ea; color: #842831; }
    .actions { display: flex; flex-wrap: wrap; align-items: center; gap: .65rem; margin-top: 1.25rem; }
    .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: .85rem; margin-top: 1rem; }
    details { border: 1px solid var(--border); border-radius: .65rem; padding: .8rem; margin-top: 1rem; }
    summary { min-height: 2rem; cursor: pointer; font-weight: 650; }
    .detail { margin-top: .55rem; }
    .feed { margin: .65rem 0; }
    .feed strong { display: block; }
    .feed[data-state=current] strong { color: var(--success-color, #25804c); }
    .next-step { border-top: 1px solid var(--border); margin-top: 1.2rem; padding-top: 1.1rem; }
    .next-step p { margin-top: .3rem; }
    .next-step .actions { margin-top: .8rem; }
    .location-banner { background: var(--card); border: 1px solid var(--border);
      border-inline-start: .3rem solid var(--accent); border-radius: .65rem; padding: .8rem 1rem; margin-top: 1rem; }
    .location-banner[data-error] { border-inline-start-color: var(--error-color, #a4362b); }
    .safety-notice { border: 1px solid #c9a555; border-inline-start-width: .3rem;
      background: var(--card); border-radius: .65rem; padding: .8rem 1rem; margin-top: 1rem; }
    .test-label { display: inline-block; margin-inline-start: .5rem; padding: .05rem .4rem;
      border: 1px solid var(--border); border-radius: .3rem; color: var(--muted); font-size: .8rem; }
    .instance-row { display: flex; flex-wrap: wrap; gap: .5rem; }
    .instance-row input { flex: 1 1 18rem; min-width: 0; width: 100%; min-height: 2.75rem;
      color: inherit; background: var(--card); border: 1px solid var(--border); border-radius: .6rem;
      padding: .55rem .7rem; font-family: monospace; }
    .home-location { font-weight: 700; }
    .alert-list { list-style: none; padding: 0; margin: .8rem 0 0; }
    .alert-list li { display: flex; gap: .85rem; align-items: center; border-top: 1px solid var(--border);
      padding: .8rem 0; min-width: 0; }
    .alert-list li > div { min-width: 0; overflow-wrap: anywhere; }
    .hazard-icon { flex: 0 0 2.75rem; height: 2.75rem; display: grid; place-items: center;
      border-radius: .7rem; background: #e7edf4; color: #425268; }
    .hazard-icon[data-category=warnings] { background: #f5dce1; color: #a32f3d; }
    .hazard-icon[data-category=watches] { background: #f5e7b6; color: #775214; }
    .hazard-icon[data-category=advisories] { background: #ddeaf8; color: #234c76; }
    @media (max-width: 36rem) {
      .shell { width: calc(100% - 1.25rem); padding-top: .65rem; }
      nav button { flex: 1 1 auto; }
      .toolbar { gap: .3rem; }
    }
  </style>
  <main class="shell">
    <header class="hero">
      <div class="hero-head">
        <ha-menu-button id="menu" hidden></ha-menu-button>
        <img class="brand-mark" src="/api/wxalert/brand-icon.png" width="52" height="52" alt="">
        <div>
          <h1>WxAlert</h1>
          <p class="byline">by <a href="https://pulcro.io/" target="_blank" rel="noopener noreferrer">Pulcro.io</a><span id="version" class="version" hidden></span></p>
        </div>
      </div>
      <p id="coverage"></p>
    </header>
    <p class="safety-notice"><strong>Keep official weather alerts enabled.</strong>
      Use WxAlert alongside Wireless Emergency Alerts, NOAA Weather Radio, and local emergency alerts.</p>
    <p id="location-banner" class="location-banner" role="status" aria-live="polite" hidden></p>
    <p id="status" class="status" role="status" aria-live="polite">Loading WxAlert settings…</p>
    <button id="reload" hidden>Reload settings</button>
    <div id="empty" class="card" hidden><h2>Connect WxAlert</h2><p>Add WxAlert in Home Assistant to start receiving alerts for your location.</p><a href="/config/integrations">Open Integrations</a></div>
    <nav id="navigation" aria-label="WxAlert settings" hidden>
      <button data-tab="now" aria-pressed="true">Now</button>
      <button data-tab="alerts" aria-pressed="false">Alert types</button>
      <button data-tab="history" aria-pressed="false">History</button>
      <button data-tab="simulate" aria-pressed="false">Test alert</button>
      <button data-tab="advanced" aria-pressed="false">Settings</button>
    </nav>
    <section id="now" class="card" aria-labelledby="now-heading" hidden>
      <h2 id="now-heading">Weather alerts for your site</h2>
      <div id="feed" class="feed">
        <strong id="feed-status">Checking the live feed…</strong>
        <p class="subtle" id="snapshot"></p>
      </div>
      <p class="subtle" id="now-summary"></p>
      <ul class="alert-list" id="now-alerts"></ul>
      <div class="next-step" aria-labelledby="notification-heading">
        <h3 id="notification-heading">Home Assistant notifications</h3>
        <p id="notification-help" class="subtle"></p>
        <div class="actions">
          <button id="notifications" class="primary">Turn on notifications</button>
          <button id="test-alert">Send a test alert</button>
        </div>
        <p id="notification-feedback" class="action-feedback" role="status" aria-atomic="true"></p>
        <details>
          <summary>Set up an automation</summary>
          <p>To send a phone alert or control a device, <a href="/config/automation/edit/new">create an automation</a>.
            Select <strong>Add trigger</strong>, search for <strong>WxAlert weather alert</strong>,
            and choose an alert type and status. Add what should happen under <strong>Then do</strong>.</p>
        </details>
      </div>
    </section>
    <section id="history" class="card" aria-labelledby="history-heading" hidden>
      <h2 id="history-heading">Alert history</h2>
      <p class="subtle" id="history-summary">Loading alert history…</p>
      <ul class="alert-list" id="history-alerts"></ul>
    </section>
    <section id="alerts" class="card" aria-labelledby="alerts-heading" hidden>
      <h2 id="alerts-heading">Alert types</h2>
      <p id="recommendation-area" class="subtle"></p>
      <div class="toolbar">
        <label>Search alert types
          <input id="search" type="search" placeholder="Search names or codes, e.g. tornado, flood or TOA">
        </label>
        <label class="check"><input id="enabled" type="checkbox">Selected only</label>
      </div>
      <p id="count" class="subtle" aria-live="polite"></p>
      <div class="actions"><button class="primary" id="save" disabled>Save settings</button>
        <button id="reset" disabled>Discard changes</button>
        <button id="defaults">Add recommended alerts</button></div>
      <p id="save-feedback" class="action-feedback" role="status" aria-atomic="true"></p>
      <div id="groups"></div>
    </section>
    <section id="simulate" class="card" aria-labelledby="simulate-heading" hidden>
      <h2 id="simulate-heading">Send a test alert</h2>
      <p class="subtle" id="simulation-help"></p>
      <div class="fields">
        <label>Alert type<select id="simulation-type"></select></label>
        <label>Status<select id="simulation-status"></select></label>
      </div>
      <div class="actions"><button class="primary" id="send">Send simulation</button></div>
      <p id="simulation-feedback" class="action-feedback" role="status" aria-atomic="true"></p>
    </section>
    <section id="advanced" class="card" aria-labelledby="advanced-heading" hidden>
      <h2 id="advanced-heading">Installation settings</h2>
      <fieldset class="workflows">
        <legend>Automation mode</legend>
        <p id="saved-mode" class="subtle" aria-live="polite"></p>
        <div class="workflow">
          <div class="workflow-heading">
            <label class="check"><input id="mode-individual" type="radio" name="alert-mode" value="individual">
              Individual alerts</label>
            ${workflowHelp("individual-help", "About individual alerts",
              "Each alert runs independently. A Flood Warning can keep a pump running while a Dust Storm Warning closes the blinds.")}
          </div>
          <p class="subtle">Each alert starts and ends on its own.</p>
        </div>
        <div class="workflow">
          <div class="workflow-heading">
            <label class="check"><input id="mode-highest" type="radio" name="alert-mode" value="highest" checked>
              Highest active alert</label>
            ${workflowHelp("highest-help", "About the highest active alert",
              "When the highest alert ends, the next-highest active alert fires Started and keeps its original expiry.")}
          </div>
          <p class="subtle">Automations follow the alert with the highest priority.</p>
          <div id="takeover-setting" class="takeover-setting" hidden>
            <label class="check">
              <input id="end-highest-on-takeover" type="checkbox" aria-describedby="takeover-help">
              Fire Ended when a higher-priority alert takes over
            </label>
            ${workflowHelp("takeover-help", "About firing Ended on takeover",
              "With this on, a Tornado Warning taking over fires Watch Ended, then Warning Started. The Watch itself stays active until it actually ends.")}
          </div>
        </div>
        <div class="actions">
          <button class="primary" id="save-mode" disabled>Save automation mode</button>
        </div>
        <p id="mode-feedback" class="action-feedback" role="status" aria-atomic="true"></p>
      </fieldset>
      <div id="instance-details" class="detail" hidden>
        <label for="instance-id">Instance ID</label>
        <div class="instance-row">
          <input id="instance-id" type="text" readonly autocomplete="off" spellcheck="false">
          <button id="copy-instance-id">Copy ID</button>
        </div>
        <p class="subtle">Share this ID with WxAlert support.</p>
        <p id="copy-feedback" class="subtle" role="status"></p>
      </div>
      <details id="location-details">
        <summary>Update site location</summary>
        <p class="detail" id="location-preview"></p>
        <p class="detail">Set your Home location in <a href="/config/general">Home Assistant settings</a>, then reload WxAlert.</p>
        <div id="location-controls">
          <p class="detail">WxAlert will check coverage for the new location and reconnect its alert feed.</p>
          <label class="check"><input id="location-confirm" type="checkbox">Use this Home location for WxAlert</label>
          <button class="primary" id="update-location" disabled>Update location</button>
        </div>
      </details>
      <details id="detach-details">
        <summary>Detach this installation</summary>
        <p class="detail" id="detach-info"></p>
        <label class="check"><input id="confirm" type="checkbox">I want to detach this installation</label>
        <button class="danger" id="detach" disabled>Detach WxAlert</button>
      </details>
    </section>
  </main>
`;

class WxAlertSettingsPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = layout;
    this.tab = "now";
    this.saved = new Set();
    this.selected = new Set();
    this.busy = false;
    this.$("search").addEventListener("input", () => this.filter());
    this.$("enabled").addEventListener("change", () => this.filter());
    this.$("groups").addEventListener("change", event => {
      const item = event.target;
      if (!item.dataset.alert) return;
      this.feedback("save-feedback");
      if (item.checked) this.selected.add(item.dataset.alert);
      else this.selected.delete(item.dataset.alert);
      this.filter();
      this.updateActions();
    });
    for (const button of this.shadowRoot.querySelectorAll("[data-tab]")) {
      button.addEventListener("click", () => {
        this.tab = button.dataset.tab;
        this.showTab();
      });
    }
    this.$("save").addEventListener("click", () => this.save());
    this.$("save-mode").addEventListener("click", () => this.saveAutomationMode());
    for (const id of ["mode-individual", "mode-highest", "end-highest-on-takeover"]) {
      this.$(id).addEventListener("change", () => {
        this.feedback("mode-feedback");
        this.updateActions();
      });
    }
    for (const anchor of this.shadowRoot.querySelectorAll(".tooltip-anchor")) {
      const button = anchor.querySelector("button");
      const tooltip = anchor.querySelector('[role="tooltip"]');
      button.addEventListener("focus", () => { tooltip.hidden = false; });
      button.addEventListener("blur", () => { tooltip.hidden = true; });
      button.addEventListener("click", () => { tooltip.hidden = false; });
      button.addEventListener("keydown", event => {
        if (event.key === "Escape") {
          event.stopPropagation();
          tooltip.hidden = true;
        }
      });
      anchor.addEventListener("pointerenter", event => {
        if (event.pointerType === "mouse") tooltip.hidden = false;
      });
      anchor.addEventListener("pointerleave", () => {
        if (this.shadowRoot.activeElement !== button) tooltip.hidden = true;
      });
    }
    this.$("reset").addEventListener("click", () => {
      this.feedback("save-feedback");
      this.selected = new Set(this.saved);
      this.updateSelections();
    });
    this.$("defaults").addEventListener("click", () => {
      this.feedback("save-feedback");
      for (const id of this.installation.recommended) this.selected.add(id);
      this.updateSelections();
    });
    this.$("send").addEventListener("click", () => this.simulate());
    this.$("copy-instance-id").addEventListener("click", () => this.copyInstanceId());
    this.$("notifications").addEventListener("click", () => this.toggleNotifications());
    this.$("test-alert").addEventListener("click", () => {
      this.tab = this.saved.size ? "simulate" : "alerts";
      this.showTab();
      this.$(this.saved.size ? "simulation-type" : "search").focus();
    });
    for (const id of ["simulation-type", "simulation-status"]) {
      this.$(id).addEventListener("change", () => this.feedback("simulation-feedback"));
    }
    this.$("confirm").addEventListener("change", () => this.updateActions());
    this.$("location-confirm").addEventListener("change", () => this.updateActions());
    this.$("update-location").addEventListener("click", () => this.updateLocation());
    this.$("detach").addEventListener("click", () => this.detach());
    this.$("reload").addEventListener("click", () => this.load());
  }

  $(id) {
    return this.shadowRoot.getElementById(id);
  }

  connectedCallback() {
    if (this._hass && !this.loaded && !this.busy) this.load();
    this.refreshOverview();
    this.overviewTimer = setInterval(() => this.refreshOverview(), 10000);
  }

  disconnectedCallback() {
    clearInterval(this.overviewTimer);
  }

  set hass(value) {
    this._hass = value;
    this.$("menu").hass = value;
    if (this.isConnected && value && !this.loaded && !this.busy) this.load();
  }

  set narrow(value) {
    this.$("menu").hidden = !value;
    this.$("menu").narrow = value;
  }

  set panel(value) {
    const version = value?.config?.version;
    const label = this.$("version");
    label.hidden = !version;
    label.textContent = version ? `Version ${version}` : "";
  }

  status(message, error = false) {
    const status = this.$("status");
    status.hidden = !message;
    status.textContent = message;
    status.toggleAttribute("data-error", error);
  }

  feedback(id, message = "", tone) {
    const element = this.$(id);
    element.textContent = message;
    if (message) element.dataset.tone = tone;
    else delete element.dataset.tone;
  }

  showTab() {
    for (const button of this.shadowRoot.querySelectorAll("[data-tab]")) {
      const active = button.dataset.tab === this.tab;
      button.setAttribute("aria-pressed", String(active));
      this.$(button.dataset.tab).hidden = !this.installation || !active;
    }
    this.refreshOverview();
  }

  date(value) {
    const moment = new Date(value);
    return Number.isNaN(moment.getTime()) ? "" : dateFormat.format(moment);
  }

  locationBanner(message, error = false) {
    const banner = this.$("location-banner");
    banner.hidden = !message;
    banner.textContent = message;
    banner.toggleAttribute("data-error", error);
  }

  async copyInstanceId() {
    const field = this.$("instance-id");
    const feedback = this.$("copy-feedback");
    if (!field.value) return;
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(field.value);
        feedback.textContent = "Instance ID copied.";
        return;
      } catch {
        // A browser can deny clipboard access even when it exposes the API.
      }
    }
    field.focus();
    field.select();
    // Home Assistant can be served over local HTTP, where the Clipboard API is unavailable.
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {
      // Leave the ID selected so it can still be copied manually.
    }
    feedback.textContent = copied ? "Instance ID copied."
      : "Instance ID selected. Use your browser’s copy command.";
  }

  updateLocationView() {
    const entry = this.installation;
    if (!entry) {
      this.locationBanner("");
      return;
    }
    this.$("location-controls").hidden = entry.binding !== "installation" || !entry.home_location;
    const preview = this.$("location-preview");
    preview.classList.toggle("home-location", entry.binding === "installation" && Boolean(entry.home_location));
    preview.textContent = entry.binding !== "installation"
      ? "Contact WxAlert support to update coverage for this key."
      : entry.home_location
        ? `Home Assistant Home location · ${entry.home_location.join(", ")}`
        : "Set a valid Home location in Home Assistant to continue.";
    const different = entry.binding === "installation" && entry.location && entry.home_location
      && entry.location.some((value, axis) => value !== entry.home_location[axis]);
    if (different) {
      this.locationBanner("Your Home Assistant Home location has changed. Open Settings → Update site location to switch coverage.");
    } else if (entry.location_changed_at) {
      this.locationBanner(`WxAlert location updated · ${this.date(entry.location_changed_at)}`);
    } else {
      this.locationBanner("");
    }
  }

  renderAlerts(id, alerts, history = false) {
    this.$(id).replaceChildren(...alerts.map(alert => {
      const row = document.createElement("li");
      const badge = document.createElement("span");
      badge.className = "hazard-icon";
      badge.dataset.category = alert.category;
      badge.setAttribute("aria-hidden", "true");
      const icon = document.createElement("ha-icon");
      icon.setAttribute("icon", alert.icon || "mdi:weather-cloudy-alert");
      badge.append(icon);
      const text = document.createElement("div");
      const name = document.createElement("h3");
      name.textContent = alert.name;
      if (history && alert.simulated) {
        const test = document.createElement("span");
        test.className = "test-label";
        test.textContent = "Test";
        name.append(test);
      }
      const detail = document.createElement("p");
      detail.className = "subtle";
      const status = history && (alert.status === "ended" || alert.reason === "fallback")
        ? alert.reason : alert.status;
      const date = history ? alert.observed_at : status === "scheduled" ? alert.starts_at : alert.ends_at;
      const label = history ? (alert.status === "ended" ? "Ended · " : "")
        : status === "scheduled" ? "Starts " : "Until ";
      const formatted = date ? this.date(date) : "";
      detail.textContent = history
        ? `${label}${alertStatuses[status] ?? status}${formatted ? ` · ${formatted}` : ""}`
        : `${alertStatuses[status] ?? status}${formatted ? ` · ${label}${formatted}` : ""}`;
      text.append(name, detail);
      row.append(badge, text);
      return row;
    }));
  }

  async refreshOverview() {
    const entry = this.installation;
    if (!entry || !this.isConnected || this.overviewPending || !["now", "history"].includes(this.tab)) return;
    this.overviewPending = true;
    try {
      const data = await this._hass.callWS({ type: "wxalert/settings/overview", entry_id: entry.id });
      if (this.installation !== entry || !this.isConnected) return;
      const { feed_status: feed, alerts, history, last_complete_snapshot: lastSnapshot } = data;
      this.$("feed").dataset.state = feed;
      this.$("feed-status").textContent = feedLabels[feed] ?? "Feed status unavailable";
      this.$("snapshot").textContent = lastSnapshot ? `Last complete update · ${this.date(lastSnapshot)}` : "";
      this.$("now-summary").textContent = alerts.length
        ? `${data.active_count} active · ${data.scheduled_count} scheduled`
        : !this.saved.size ? "No alert types are enabled. Choose the alerts you want under Alert types."
          : feed === "current" ? "No active or scheduled alerts for your selected types."
          : "There are no confirmed site alerts to display.";
      this.$("history-summary").textContent = history.length
        ? "Up to 100 changes received by this installation."
        : feed === "not_loaded" ? "Alert history is unavailable." : "No alert changes recorded yet.";
      this.renderAlerts("now-alerts", alerts);
      this.renderAlerts("history-alerts", history, true);
    } catch {
      if (this.installation !== entry || !this.isConnected) return;
      this.$("feed-status").textContent = "Home Assistant could not refresh the feed status.";
      delete this.$("feed").dataset.state;
      this.$("now-summary").textContent = "";
      this.$("history-summary").textContent = "Home Assistant could not refresh alert history.";
    } finally {
      this.overviewPending = false;
    }
  }

  async load() {
    if (this.busy) return;
    this.loaded = true;
    await this.perform(async () => {
      const state = await this._hass.callWS({ type: "wxalert/settings/get" });
      this.installation = state.installation;
      this.$("instance-id").value = state.installation?.instance_id ?? "";
      this.$("instance-details").hidden = !this.$("instance-id").value;
      this.$("copy-feedback").textContent = "";
      this.feedback("save-feedback");
      this.feedback("mode-feedback");
      this.feedback("simulation-feedback");
      this.feedback("notification-feedback");
      this.$("reload").hidden = true;
      this.$("empty").hidden = Boolean(state.installation);
      this.$("navigation").hidden = !state.installation;
      this.$("confirm").checked = false;
      this.$("location-confirm").checked = false;
      this.$("mode-highest").checked = state.installation?.alert_mode !== "individual";
      this.$("mode-individual").checked = !this.$("mode-highest").checked;
      this.$("end-highest-on-takeover").checked = Boolean(state.installation?.end_highest_on_takeover);
      this.$("detach-details").open = false;
      if (state.installation) {
        this.saved = new Set(state.installation.selected);
        this.selected = new Set(this.saved);
        const region = state.installation.region;
        this.$("recommendation-area").textContent = region === "National"
          ? "National recommendations appear first in each group."
          : `Recommendations for ${region} appear first in each group.`;
        this.$("detach-info").textContent = state.installation.binding === "session_lease"
          ? "Stops alert delivery and removes WxAlert from Home Assistant."
          : "Releases the installation, revokes its key and removes WxAlert from Home Assistant.";
        this.buildGroups(state.groups);
        this.simulationStatuses = state.statuses;
        this.updateSavedMode();
        this.updateSelections();
      } else {
        this.$("coverage").textContent = "";
      }
      this.updateLocationView();
      this.showTab();
    });
  }

  async perform(action, feedback) {
    if (this.busy) return;
    this.busy = true;
    this.updateActions();
    this.status("");
    if (feedback) this.feedback(feedback.id, feedback.pending, "pending");
    try {
      await action();
    } catch (error) {
      if (feedback) {
        const message = error?.message ? `${feedback.failure} ${error.message}` : feedback.failure;
        this.feedback(feedback.id, message, "error");
        if (error?.code === "conflict") this.$("reload").hidden = false;
      } else {
        this.status(error?.message || "WxAlert could not complete the request.", true);
        this.$("reload").hidden = false;
      }
    } finally {
      this.busy = false;
      this.updateActions();
    }
  }

  buildGroups(catalog) {
    const target = this.$("groups");
    target.replaceChildren();
    for (const [group, alerts] of Object.entries(catalog)) {
      const section = document.createElement("section");
      section.className = "group";
      section.innerHTML = '<div class="group-header"><h3></h3><span class="subtle"></span></div><div class="choices"></div>';
      section.querySelector("h3").textContent = groups[group];
      const choices = section.querySelector(".choices");
      for (const alert of alerts) {
        const label = document.createElement("label");
        label.className = "choice";
        label.dataset.search = [alert.name, alert.code, alert.id.replaceAll("_", " "), groups[group]]
          .filter(Boolean).join(" ").toLowerCase();
        label.toggleAttribute("data-critical", alert.critical);
        const input = document.createElement("input");
        input.type = "checkbox";
        input.dataset.alert = alert.id;
        const text = document.createElement("span");
        text.textContent = alert.name;
        if (alert.critical) {
          const recommended = document.createElement("small");
          recommended.className = "recommendation";
          recommended.textContent = "Recommended";
          text.append(recommended);
        }
        const icon = document.createElement("ha-icon");
        icon.setAttribute("icon", alert.icon || "mdi:weather-cloudy-alert");
        icon.setAttribute("aria-hidden", "true");
        label.append(input, icon, text);
        choices.append(label);
      }
      target.append(section);
    }
    this.catalog = Object.values(catalog).flat();
  }

  setOptions(id, items) {
    const select = this.$(id);
    const old = select.value;
    select.replaceChildren(...items.map(item => new Option(item.name, item.id)));
    if (items.some(item => item.id === old)) select.value = old;
  }

  updateSavedMode() {
    const mode = this.installation.alert_mode ?? "highest";
    const highest = mode === "highest";
    this.$("saved-mode").textContent = `WxAlert automations use ${modeNames[mode]} mode.`;
    this.$("simulation-help").textContent = "A test runs matching WxAlert automations. A Started test also appears in Home Assistant’s notification bell if notifications are on.";
    const status = this.$("simulation-status");
    const selected = status.value;
    this.setOptions("simulation-status", this.simulationStatuses.filter(item => !highest || item.id !== "scheduled"));
    if (!selected || (highest && selected === "scheduled")) status.value = "started";
  }

  updateSelections() {
    const count = this.saved.size;
    this.$("coverage").textContent = count ? `${count} alert ${count === 1 ? "type" : "types"} enabled for your site`
      : "Choose the alerts you want to receive";
    for (const input of this.shadowRoot.querySelectorAll("[data-alert]")) {
      input.checked = this.selected.has(input.dataset.alert);
    }
    const enabled = this.catalog.filter(alert => this.saved.has(alert.id));
    this.setOptions("simulation-type", enabled.length ? enabled : [{id: "", name: "Save an alert type first"}]);
    this.updateActions();
    this.filter();
  }

  filter() {
    const words = this.$("search").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const selectedOnly = this.$("enabled").checked;
    let shown = 0;
    for (const group of this.$("groups").children) {
      let visible = 0;
      let selected = 0;
      for (const label of group.querySelectorAll(".choice")) {
        const checked = label.firstElementChild.checked;
        if (checked) selected++;
        label.hidden = (selectedOnly && !checked) || !words.every(word => label.dataset.search.includes(word));
        if (!label.hidden) visible++;
      }
      group.hidden = !visible;
      group.querySelector(".subtle").textContent = `${selected} selected`;
      shown += visible;
    }
    this.$("count").textContent = shown ? `${shown} shown · ${this.selected.size} selected` : "No matching alert types.";
  }

  updateActions() {
    const takeover = this.$("end-highest-on-takeover");
    const highest = this.$("mode-highest").checked;
    const mode = highest ? "highest" : "individual";
    const modeChanged = mode !== (this.installation?.alert_mode ?? "individual")
      || takeover.checked !== Boolean(this.installation?.end_highest_on_takeover);
    const changed = this.saved.size !== this.selected.size || [...this.selected].some(id => !this.saved.has(id));
    this.$("takeover-setting").hidden = !highest;
    takeover.disabled = this.busy || !this.installation;
    this.$("mode-highest").disabled = this.busy || !this.installation;
    this.$("mode-individual").disabled = this.busy || !this.installation;
    this.$("save-mode").disabled = this.busy || !this.installation || !modeChanged;
    this.$("save").disabled = this.busy || !changed;
    this.$("reset").disabled = this.busy || !changed;
    this.$("defaults").disabled = this.busy || !this.installation
      || this.installation.recommended.every(id => this.selected.has(id));
    this.$("send").disabled = this.busy || !this.installation?.active || !this.saved.size;
    const notifications = Boolean(this.installation?.notifications);
    this.$("notification-help").textContent = notifications
      ? "When an enabled alert starts, look for it in Home Assistant’s notification bell."
      : "Turn on alerts in Home Assistant’s notification bell. No automation setup is needed.";
    const notifyButton = this.$("notifications");
    notifyButton.textContent = notifications ? "Turn off notifications" : "Turn on notifications";
    notifyButton.disabled = this.busy || !this.installation?.active;
    notifyButton.classList.toggle("primary", !notifications);
    this.$("test-alert").textContent = this.saved.size ? "Send a test alert" : "Choose alert types";
    this.$("simulation-type").disabled = this.busy;
    this.$("simulation-status").disabled = this.busy;
    this.$("detach").disabled = this.busy || !this.$("confirm").checked;
    this.$("update-location").disabled = this.busy || !this.$("location-confirm").checked;
    for (const input of this.shadowRoot.querySelectorAll("[data-alert]")) input.disabled = this.busy;
  }

  async save() {
    await this.perform(async () => {
      await this._hass.callWS({
        type: "wxalert/settings/save", entry_id: this.installation.id,
        selected: [...this.selected], previous: [...this.saved],
      });
      this.saved = new Set(this.selected);
      this.updateSelections();
      const count = this.saved.size;
      this.feedback("save-feedback", `Settings saved. ${count} alert ${count === 1 ? "type" : "types"} enabled.`,
        "success");
    }, { id: "save-feedback", pending: "Saving settings…", failure: "Settings could not be saved." });
  }

  async saveAutomationMode() {
    await this.perform(async () => {
      const mode = this.$("mode-highest").checked ? "highest" : "individual";
      const takeover = this.$("end-highest-on-takeover").checked;
      await this._hass.callWS({
        type: "wxalert/settings/save", entry_id: this.installation.id,
        selected: [...this.saved], previous: [...this.saved],
        alert_mode: mode, previous_alert_mode: this.installation.alert_mode ?? "highest",
        end_highest_on_takeover: takeover,
        previous_end_highest_on_takeover: Boolean(this.installation.end_highest_on_takeover),
      });
      this.installation.alert_mode = mode;
      this.installation.end_highest_on_takeover = takeover;
      this.updateSavedMode();
      this.feedback("mode-feedback", `${modeNames[mode]} mode saved.`, "success");
    }, { id: "mode-feedback", pending: "Saving automation mode…", failure: "The automation mode could not be saved." });
  }

  async simulate() {
    const alert = this.$("simulation-type").selectedOptions[0];
    const status = this.$("simulation-status").selectedOptions[0];
    if (!alert?.value || !status?.value) return;
    await this.perform(async () => {
      await this._hass.callWS({
        type: "wxalert/settings/simulate", entry_id: this.installation.id,
        alert_type: alert.value, status: status.value,
      });
      this.feedback("simulation-feedback", `Test alert saved to History. ${alert.text} · ${status.text}.`, "success");
    }, { id: "simulation-feedback", pending: "Sending simulation…", failure: "Simulation could not be sent." });
  }

  async toggleNotifications() {
    const entry = this.installation;
    if (!entry?.active) return;
    const enabled = !entry.notifications;
    await this.perform(async () => {
      await this._hass.callWS({ type: "wxalert/settings/notifications", entry_id: entry.id, enabled });
      entry.notifications = enabled;
      this.feedback("notification-feedback", enabled
        ? "Notifications are on. Send a test alert to see one in Home Assistant’s notification bell."
        : "WxAlert notifications are off.", "success");
    }, { id: "notification-feedback", pending: "Saving notification preference…",
      failure: "The notification preference could not be saved." });
  }

  async updateLocation() {
    const entry = this.installation;
    if (this.busy || !entry?.home_location || !this.$("location-confirm").checked) return;
    this.locationBanner("Checking US coverage with the National Weather Service…");
    let result;
    await this.perform(async () => {
      try {
        const [latitude, longitude] = entry.home_location;
        result = await this._hass.callWS({ type: "wxalert/settings/update_location", entry_id: entry.id,
                                           latitude, longitude });
      } catch (error) {
        this.locationBanner(error.message || "WxAlert could not confirm the location update.", true);
      }
    });
    if (!result) return;
    this.locationBanner(result.restarted ? "Location saved. Reconnecting the live alert feed…" : "Location saved.");
    await this.load();
    this.locationBanner(result.restarted
      ? "WxAlert location updated. Check Now for live feed status."
      : "WxAlert saved your new location. The live feed could not restart. Select Update location again to retry.",
    !result.restarted);
  }

  async detach() {
    let removed = false;
    await this.perform(async () => {
      const result = await this._hass.callWS({
        type: "wxalert/settings/detach", entry_id: this.installation.id, confirm: this.$("confirm").checked,
      });
      removed = true;
      this.$("empty").firstElementChild.textContent = result?.require_restart
        ? "WxAlert was detached. Restart Home Assistant to finish removal."
        : "WxAlert was detached.";
    });
    if (removed) await this.load();
  }
}

const revision = new URL(import.meta.url).searchParams.get("v");
const panelTag = /^[a-f0-9]{16}$/.test(revision) ? `wxalert-settings-panel-${revision}` : "wxalert-settings-panel";
if (!customElements.get(panelTag)) {
  customElements.define(panelTag, WxAlertSettingsPanel);
}
