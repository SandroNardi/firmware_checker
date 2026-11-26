"use strict";

(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const COLORS = {
    accent: "#4f8cff", accent2: "#7c5cff", ok: "#34d399", warn: "#fbbf24", bad: "#f87171",
    info: "#38bdf8", muted: "#8b97ad", line: "#243049",
  };
  const PALETTE = ["#4f8cff", "#7c5cff", "#34d399", "#38bdf8", "#fbbf24", "#f472b6", "#a3e635", "#fb923c", "#f87171", "#8b97ad", "#22d3ee", "#c084fc"];
  const SEVERITY_COLOR = { ok: COLORS.ok, warning: COLORS.warn, critical: COLORS.bad, "not-assessed": COLORS.muted };
  const SEVERITY_LABEL = { ok: "OK", warning: "Warning", critical: "Critical", "not-assessed": "Not assessed" };
  const SEVERITY_ORDER = ["critical", "warning", "ok", "not-assessed"];
  const severityLabel = (value) => SEVERITY_LABEL[value] || value;
  const {
    NOT_REPORTED, NOT_APPLICABLE, DEVICE_VALUE,
    isDeviceManaged, isMismatch, releaseKey, switchPlatform, netDataStates, configuredCounts, deviceFieldsMatch,
  } = globalThis.FwccRules;
  // Exact reading of the raw `firmware` field. The two messages are the whole strings Dashboard returns.
  const FIELD_STATE_LABEL = {
    compliant: "Version identifier (no message)",
    "not-configured": "Not running configured version",
    locked: "Firmware locked. Please contact support.",
    unknown: NOT_REPORTED,
  };
  const FIELD_STATE_COLOR = { compliant: COLORS.ok, "not-configured": COLORS.warn, locked: COLORS.bad, unknown: COLORS.muted };
  const STATUS_COLOR = { online: COLORS.ok, alerting: COLORS.warn, offline: COLORS.bad, dormant: COLORS.muted, unknown: COLORS.line };
  const RELEASE_COLOR = { stable: COLORS.ok, candidate: COLORS.info, beta: COLORS.warn, legacy: COLORS.muted, unknown: COLORS.line };
  const EOX_LABEL = { endOfSupport: "End of support", endOfSale: "End of sale", nearEndOfSupport: "Near end of support", "": "No EoX notice" };
  const EOX_COLOR = { endOfSupport: COLORS.bad, endOfSale: COLORS.warn, nearEndOfSupport: COLORS.info, "": COLORS.ok };
  const CAUSE_LABEL = {
    failed: "Failed upgrade", restricted: "Firmware restriction",
    pending: "Upgrade pending", offline: "Offline or dormant", skipped: "Upgrade skipped", canceled: "Upgrade canceled", unknown: "Unknown",
  };
  const CAUSE_COLOR = {
    failed: COLORS.bad, restricted: COLORS.accent2, pending: COLORS.info,
    offline: COLORS.muted, skipped: COLORS.warn, canceled: "#fb923c", unknown: COLORS.line,
  };
  const PRODUCT_LABEL = {
    appliance: "Security appliance", switch: "Switch", wireless: "Wireless", camera: "Camera",
    cellularGateway: "Cellular gateway", sensor: "Sensor", wirelessController: "Wireless controller",
    switchCatalyst: "Catalyst switch", secureConnect: "Secure Connect", campusGateway: "Campus gateway", systemsManager: "Systems Manager",
  };
  const CATALYST_LABEL = {
    "cloud-managed": "Catalyst cloud-managed", monitored: "Catalyst · Device",
    ms: "Meraki MS switch", "unknown-catalyst": "Catalyst (mode not reported)", unknown: "Switch (catalog not unique)",
  };
  const MODE_LABEL = {
    managed: "Cloud", monitored: "Device", "not-reported": "Not reported",
  };
  const COMPLIANCE_LABEL = {
    compliant: "Running configured version", "not-configured": "Not running configured version", locked: "Firmware locked",
    unknown: "Firmware field unknown", "device-managed": "Not applicable (Device)",
  };
  const OPTION_LABEL = {
    productType: (value) => productName(value),
    releaseType: (value) => (value === NOT_APPLICABLE ? "Not applicable (Device)" : value),
    severity: severityLabel,
    fieldState: (value) => FIELD_STATE_LABEL[value] || value,
    mgmt: (value) => MODE_LABEL[value] || value,
    eox: (value) => EOX_LABEL[value === "none" ? "" : value] || value,
  };
  const NET_DATA_LABEL = {
    complete: "Firmware data read",
    "firmware-failed": "Firmware catalog could not be read",
    "staged-failed": "Staged upgrades could not be read",
    "skipped-empty": "Skipped (no devices)",
    "no-firmware-products": "No firmware products",
  };
  const ROW_LIMIT = 1500;

  const state = {
    status: null,
    orgs: [],
    cachedAt: {},
    selected: new Set(),
    snapshots: new Map(),
    uptime: new Map(),
    filters: {},
    excludeEmptyNetworks: false,
    admin: "",
    tab: "overview",
    expandedOrgs: new Set(),
    expandedNets: new Set(),
    flat: false,
    sorts: {},
    polling: null,
    openFilter: "",
  };

  const FILTERS = [
    { key: "org", label: "Organization" },
    { key: "network", label: "Network" },
    { key: "netTag", label: "Network tag" },
    { key: "netData", label: "Network firmware data" },
    { key: "devTag", label: "Device tag" },
    { key: "productType", label: "Device type" },
    { key: "model", label: "Model" },
    { key: "version", label: "Running version" },
    { key: "configuredVersion", label: "Configured version" },
    { key: "releaseType", label: "Release type" },
    { key: "severity", label: "Severity" },
    { key: "status", label: "Device status" },
    { key: "compliance", label: "Configured version state" },
    { key: "catalyst", label: "Switch platform" },
    { key: "mgmt", label: "Configuration source" },
    { key: "rawFirmware", label: "Firmware field (raw)" },
    { key: "fieldState", label: "Firmware field message" },
    { key: "eox", label: "Lifecycle" },
    { key: "search", label: "Search", text: true },
  ];

  // ---------- small DOM helpers (textContent only) ----------
  const $ = (id) => document.getElementById(id);

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [name, value] of Object.entries(attrs)) {
        if (value === undefined || value === null || value === false) continue;
        if (name === "class") node.className = value;
        else if (name === "text") node.textContent = value;
        else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
        else node.setAttribute(name, value === true ? "" : String(value));
      }
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function svg(tag, attrs, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [name, value] of Object.entries(attrs || {})) {
      if (name === "text") node.textContent = value;
      else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
      else node.setAttribute(name, String(value));
    }
    for (const child of children.flat()) if (child) node.append(child);
    return node;
  }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }

  function badge(text, tone) { return el("span", { class: `badge ${tone || ""}`, text }); }

  const toneSeverity = (value) => ({ ok: "ok", warning: "warn", critical: "bad", "not-assessed": "info" }[value] || "");
  // Whole upgrade or device status values as Dashboard returns them, compared without case.
  const toneUpgradeStatus = (value) => ({ completed: "ok", canceled: "warn", cancelled: "warn", skipped: "warn", failed: "bad" }[String(value || "").toLowerCase()] || "");
  const severityBadge = (value) => badge(severityLabel(value), toneSeverity(value));
  const toneStatus = (value) => ({ online: "ok", alerting: "warn", offline: "bad", dormant: "" }[value] || "");
  const toneRelease = (value) => ({ stable: "ok", candidate: "info", beta: "warn", legacy: "" }[value] || "");
  const toneEox = (value) => ({ endOfSupport: "bad", endOfSale: "warn", nearEndOfSupport: "info" }[value] || "ok");
  const toneCause = (value) => ({ failed: "bad", restricted: "accent", pending: "info", skipped: "warn", canceled: "warn", unknown: "" }[value] || "");

  function fmtTime(iso) {
    if (!iso) return "";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso);
    return date.toLocaleString(undefined, { year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function fmtDate(iso) {
    if (!iso) return "";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso);
    return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "2-digit" });
  }

  // Upgrade times are the network's local wall-clock time as Dashboard lists them. The "Z" or offset is not
  // applied, and no time zone is shown: 2026-11-30T02:00:00Z reads as 02:00 on 30 Nov 2026 everywhere.
  const WALL_CLOCK = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/;
  function fmtNetworkTime(value) {
    if (!value) return "";
    const match = WALL_CLOCK.exec(String(value));
    if (!match) return fmtTime(value);
    const [, year, month, day, hour, minute] = match;
    return new Date(Date.UTC(+year, +month - 1, +day, +hour, +minute)).toLocaleString(undefined, {
      year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: "UTC",
    });
  }
  function relative(iso) {
    if (!iso) return "";
    const ms = new Date(iso).getTime() - Date.now();
    if (Number.isNaN(ms)) return "";
    const days = Math.round(Math.abs(ms) / 86400000);
    const hours = Math.round(Math.abs(ms) / 3600000);
    const span = days >= 1 ? `${days}d` : `${hours}h`;
    return ms >= 0 ? `in ${span}` : `${span} ago`;
  }

  function duration(seconds) {
    if (seconds === null || seconds === undefined) return "";
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    if (days) return `${days}d ${hours}h`;
    if (hours) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
  }

  const productName = (value) => PRODUCT_LABEL[value] || value || "Unknown";

  // ---------- API ----------
  async function api(path, options = {}) {
    const init = { method: options.method || "GET", headers: {} };
    if (options.body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    const response = await fetch(path, init);
    let payload = {};
    try { payload = await response.json(); } catch (_) { payload = {}; }
    if (!response.ok && !(options.allow || []).includes(response.status)) {
      const error = new Error(payload.error || `Request failed (${response.status}).`);
      error.status = response.status;
      throw error;
    }
    return { status: response.status, data: payload };
  }

  // ---------- CSV ----------
  function csvCell(value) {
    let text = value === null || value === undefined ? "" : Array.isArray(value) ? value.join("; ") : String(value);
    if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
    return /[",\n\r;]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  }

  function downloadCsv(name, columns, rows) {
    const lines = [columns.map((column) => csvCell(column.label)).join(",")];
    for (const row of rows) {
      lines.push(columns.map((column) => csvCell(column.csv ? column.csv(row) : row[column.key])).join(","));
    }
    const blob = new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const link = el("a", { href: URL.createObjectURL(blob), download: `${name}-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "")}.csv` });
    document.body.append(link);
    link.click();
    setTimeout(() => { URL.revokeObjectURL(link.href); link.remove(); }, 500);
  }

  // ---------- data access ----------
  function allDevices() { return [...state.snapshots.values()].flatMap((snap) => snap.devices); }
  function allNetworks() { return [...state.snapshots.values()].flatMap((snap) => snap.networks); }
  function allFirmware() { return [...state.snapshots.values()].flatMap((snap) => snap.firmware); }
  function allUpgrades(kind) { return [...state.snapshots.values()].flatMap((snap) => snap.upgrades[kind] || []); }
  const netKey = (orgId, networkId) => `${orgId}|${networkId}`;

  let networkIndex = new Map();
  let occupiedNets = new Set();
  function rebuildIndex() {
    networkIndex = new Map(allNetworks().map((net) => [netKey(net.orgId, net.id), net]));
    occupiedNets = new Set(allDevices().map((device) => netKey(device.orgId, device.networkId)));
  }

  function adminScope() {
    if (!state.admin) return null;
    const scope = new Map();
    for (const snap of state.snapshots.values()) {
      const admin = (snap.admins || []).find((item) => item.email.toLowerCase() === state.admin);
      if (!admin) { scope.set(snap.org.id, new Set()); continue; }
      scope.set(snap.org.id, admin.networkIds === null ? "all" : new Set(admin.networkIds));
    }
    return scope;
  }

  function selected(key) {
    const value = state.filters[key];
    if (value == null || value === "") return [];
    return Array.isArray(value) ? value : [value];
  }

  function hasFilter(key) {
    return key === "search" ? Boolean(state.filters.search) : selected(key).length > 0;
  }

  function inSelected(key, value) {
    const items = selected(key);
    return !items.length || items.includes(value);
  }

  function networkVisible(orgId, networkId, scope, options = {}, ignoreKey) {
    if (scope) {
      const allowed = scope.get(orgId);
      if (!allowed) return false;
      if (allowed !== "all" && !allowed.has(networkId)) return false;
    }
    const net = networkIndex.get(netKey(orgId, networkId));
    if (state.excludeEmptyNetworks && !occupiedNets.has(netKey(orgId, networkId))) return false;
    if (ignoreKey !== "org" && selected("org").length && !selected("org").includes(orgId)) return false;
    if (ignoreKey !== "network" && selected("network").length && !selected("network").includes(netKey(orgId, networkId))) return false;
    if (ignoreKey !== "netTag" && selected("netTag").length && !(net && selected("netTag").some((tag) => net.tags.includes(tag)))) return false;
    if (ignoreKey !== "netData" && selected("netData").length && !(net && netDataStates(net).some((value) => selected("netData").includes(value)))) return false;
    if (options.product && ignoreKey !== "productType" && selected("productType").length && !selected("productType").some((type) => productMatches(options.product, type))) return false;
    if (options.currentVersion && ignoreKey !== "configuredVersion" && selected("configuredVersion").length && !selected("configuredVersion").includes(options.currentVersion)) return false;
    return true;
  }

  function productMatches(firmwareProduct, productType) {
    if (productType === firmwareProduct) return true;
    return productType === "switch" && firmwareProduct === "switchCatalyst";
  }

  function deviceMatches(device, scope, ignoreKey) {
    if (!networkVisible(device.orgId, device.networkId, scope, {}, ignoreKey)) return false;
    if (!deviceFieldsMatch(device, state.filters, ignoreKey)) return false;
    if (ignoreKey !== "search" && hasFilter("search")) {
      const needle = state.filters.search.toLowerCase();
      const hay = `${device.name} ${device.serial} ${device.model} ${device.mac} ${device.lanIp} ${device.networkName} ${device.runningVersion} ${device.firmwareField} ${device.tags.join(" ")}`.toLowerCase();
      if (!hay.includes(needle)) return false;
    }
    return true;
  }

  function filteredDevices() {
    const scope = adminScope();
    return allDevices().filter((device) => deviceMatches(device, scope));
  }

  function filteredFirmware() {
    const scope = adminScope();
    return allFirmware().filter((row) => networkVisible(row.orgId, row.networkId, scope, { product: row.product, currentVersion: row.currentVersion }));
  }

  function filteredUpgrades(kind) {
    const scope = adminScope();
    return allUpgrades(kind).filter((row) => networkVisible(row.orgId, row.networkId, scope, { product: row.product, currentVersion: row.fromVersion }));
  }

  function countBy(rows, keyFn) {
    const counts = new Map();
    for (const row of rows) {
      const keys = [].concat(keyFn(row));
      for (const key of keys) counts.set(key, (counts.get(key) || 0) + 1);
    }
    return counts;
  }

  // ---------- generic table ----------
  function renderTable(container, { id, columns, rows, onRow, empty, tall }) {
    clear(container);
    if (!rows.length) {
      container.append(el("div", { class: "empty", text: empty || "Nothing matches the current filters." }));
      return;
    }
    const sort = state.sorts[id];
    let sorted = rows;
    if (sort) {
      const column = columns.find((item) => item.key === sort.key);
      const value = column && (column.sortValue || column.csv || ((row) => row[column.key]));
      sorted = [...rows].sort((a, b) => {
        const left = value(a); const right = value(b);
        if (typeof left === "number" && typeof right === "number") return (left - right) * sort.dir;
        return String(left ?? "").localeCompare(String(right ?? ""), undefined, { numeric: true }) * sort.dir;
      });
    }
    const head = el("tr", null, columns.map((column) => {
      const active = sort && sort.key === column.key;
      return el("th", {
        class: `${column.num ? "num" : ""} ${active ? "sorted" : ""}`,
        onclick: () => {
          const current = state.sorts[id];
          state.sorts[id] = { key: column.key, dir: current && current.key === column.key ? -current.dir : 1 };
          renderTable(container, { id, columns, rows, onRow, empty, tall });
        },
      }, column.label, active ? el("span", { class: "arrow", text: sort.dir > 0 ? "▲" : "▼" }) : null);
    }));
    const body = el("tbody");
    for (const row of sorted.slice(0, ROW_LIMIT)) {
      const tr = el("tr", onRow ? { onclick: () => onRow(row) } : null);
      for (const column of columns) {
        const content = column.render ? column.render(row) : row[column.key];
        tr.append(el("td", { class: `${column.num ? "num" : ""} ${column.wrap ? "wrap" : ""} ${column.mono ? "mono" : ""}` }, content ?? ""));
      }
      body.append(tr);
    }
    container.append(el("div", { class: `table-wrap ${tall ? "tall" : ""}` }, el("table", null, el("thead", null, head), body)));
    container.append(el("div", {
      class: "table-note",
      text: sorted.length > ROW_LIMIT ? `Showing the first ${ROW_LIMIT} of ${sorted.length} rows. Export CSV includes every row.` : `${sorted.length} rows`,
    }));
  }

  // ---------- charts (hand-drawn SVG) ----------
  function chartCard(title, caption, csv) {
    const tools = el("div", { class: "tools" });
    if (csv) tools.append(el("button", { class: "small", type: "button", text: "Export CSV", onclick: csv }));
    const body = el("div");
    const card = el("div", { class: "card chart-card" },
      el("div", { class: "card-head" }, el("h3", { text: title }), tools),
      el("p", { class: "caption", text: caption }),
      body);
    return { card, body };
  }

  function barChart(body, items, onClick) {
    if (!items.length) { body.append(el("div", { class: "empty", text: "No data for the current filters." })); return; }
    const max = Math.max(...items.map((item) => item.value), 1);
    const rowH = 24; const labelW = 170; const width = 560; const barW = width - labelW - 60;
    const root = svg("svg", { viewBox: `0 0 ${width} ${items.length * rowH + 6}`, role: "img" });
    items.forEach((item, index) => {
      const y = index * rowH + 3;
      const w = Math.max(2, (item.value / max) * barW);
      const label = item.label.length > 26 ? `${item.label.slice(0, 25)}…` : item.label;
      const group = svg("g", { class: "bar-row", onclick: () => onClick && onClick(item) },
        svg("title", { text: `${item.label}: ${item.value}` }),
        svg("text", { x: labelW - 8, y: y + 15, "text-anchor": "end", text: label }),
        svg("rect", { x: labelW, y: y + 3, width: barW, height: rowH - 8, rx: 4, fill: COLORS.line, opacity: 0.35 }),
        svg("rect", { class: "value", x: labelW, y: y + 3, width: w, height: rowH - 8, rx: 4, fill: item.color || COLORS.accent }),
        svg("text", { x: labelW + w + 6, y: y + 15, class: "muted", text: String(item.value) }));
      root.append(group);
    });
    body.append(root);
  }

  function donutChart(body, items, onClick, center) {
    const total = items.reduce((sum, item) => sum + item.value, 0);
    if (!total) { body.append(el("div", { class: "empty", text: "No data for the current filters." })); return; }
    const size = 170; const r = 62; const stroke = 26; const c = 2 * Math.PI * r;
    const root = svg("svg", { viewBox: `0 0 ${size} ${size}`, role: "img" });
    let offset = 0;
    for (const item of items) {
      if (!item.value) continue;
      const length = (item.value / total) * c;
      root.append(svg("circle", {
        cx: size / 2, cy: size / 2, r, fill: "none", stroke: item.color, "stroke-width": stroke,
        "stroke-dasharray": `${length} ${c - length}`, "stroke-dashoffset": -offset,
        transform: `rotate(-90 ${size / 2} ${size / 2})`, class: "bar-row", onclick: () => onClick && onClick(item),
      }, svg("title", { text: `${item.label}: ${item.value}` })));
      offset += length;
    }
    root.append(svg("text", { x: size / 2, y: size / 2 + 2, "text-anchor": "middle", "font-size": 22, "font-weight": 600, text: String(total) }));
    root.append(svg("text", { x: size / 2, y: size / 2 + 20, "text-anchor": "middle", class: "muted", text: center || "devices" }));
    const legend = el("div", { class: "legend" }, items.filter((item) => item.value).map((item) => {
      const swatch = el("i"); swatch.style.background = item.color;
      return el("span", { onclick: () => onClick && onClick(item) }, swatch, `${item.label} · ${item.value} (${Math.round((item.value / total) * 100)}%)`);
    }));
    body.append(el("div", { class: "donut-wrap" }, root, legend));
  }

  function stackedChart(body, groups, onClick) {
    // groups: [{label, segments:[{label,value,color}]}]
    if (!groups.length) { body.append(el("div", { class: "empty", text: "No data for the current filters." })); return; }
    const rowH = 28; const labelW = 150; const width = 560; const barW = width - labelW - 50;
    const root = svg("svg", { viewBox: `0 0 ${width} ${groups.length * rowH + 6}`, role: "img" });
    groups.forEach((group, index) => {
      const total = group.segments.reduce((sum, seg) => sum + seg.value, 0) || 1;
      const y = index * rowH + 3;
      root.append(svg("text", { x: labelW - 8, y: y + 17, "text-anchor": "end", text: group.label.length > 22 ? `${group.label.slice(0, 21)}…` : group.label }));
      let x = labelW;
      for (const seg of group.segments) {
        const w = (seg.value / total) * barW;
        root.append(svg("rect", {
          x, y: y + 4, width: Math.max(w - 1, 1), height: rowH - 10, fill: seg.color, rx: 3, class: "bar-row",
          onclick: () => onClick && onClick(group, seg),
        }, svg("title", { text: `${group.label} · ${seg.label}: ${seg.value} (${Math.round((seg.value / total) * 100)}%)` })));
        x += w;
      }
      root.append(svg("text", { x: labelW + barW + 6, y: y + 17, class: "muted", text: String(total) }));
    });
    body.append(root);
  }

  function miniBar(segments) {
    const total = segments.reduce((sum, seg) => sum + seg.value, 0);
    const bar = el("div", { class: "mini", title: segments.filter((s) => s.value).map((s) => `${s.label}: ${s.value}`).join(" · ") });
    if (!total) return bar;
    for (const seg of segments) {
      if (!seg.value) continue;
      const part = el("i"); part.style.width = `${(seg.value / total) * 100}%`; part.style.background = seg.color;
      bar.append(part);
    }
    return bar;
  }

  function toggleFilter(key, value) {
    const items = new Set(selected(key));
    if (items.has(value)) items.delete(value);
    else items.add(value);
    if (items.size) state.filters[key] = [...items];
    else delete state.filters[key];
    pruneFilters();
    buildFilterControls();
    renderAll();
  }

  // For KPI tiles, some of which count several filter values together (offline + dormant, beta + candidate).
  // "Any of them selected" means on: a value with no device in view is pruned, so "all selected" may never hold.
  function toggleFilterValues(key, values) {
    const current = selected(key);
    const next = values.some((value) => current.includes(value))
      ? current.filter((value) => !values.includes(value))
      : [...new Set([...current, ...values])];
    if (next.length) state.filters[key] = next;
    else delete state.filters[key];
    pruneFilters();
    buildFilterControls();
  }

  function setFilter(key, value) {
    if (value == null || value === "") delete state.filters[key];
    else state.filters[key] = value;
    pruneFilters();
    buildFilterControls();
    renderAll();
  }

  function pruneFilters() {
    for (const filter of FILTERS) {
      if (filter.text || !hasFilter(filter.key)) continue;
      const allowed = new Set(optionList(filter.key).map(([value]) => value));
      const keep = selected(filter.key).filter((value) => allowed.has(value));
      if (keep.length) state.filters[filter.key] = keep;
      else delete state.filters[filter.key];
    }
  }

  // ---------- header and connection ----------
  function renderStatus() {
    const s = state.status;
    const keyPill = $("pillKey");
    keyPill.className = `pill ${s.hasKey ? "ok" : "warn"}`;
    keyPill.textContent = s.hasKey ? (s.keySource === "env" ? `Key from ${s.envName}` : "Pasted key (memory only)") : "No API key";
    const modePill = $("pillMode");
    modePill.className = `pill ${s.allowWrites ? "bad" : "ok"}`;
    modePill.textContent = s.allowWrites ? "Writes enabled" : "Read only";
    $("pillCache").textContent = `Cache ${Math.round(s.cacheTtl / 60)} min`;
    $("keyCard").classList.toggle("hidden", s.hasKey);
    $("keyHint").textContent = `${s.envName} is not set. Paste a key to use it for this session. It stays in server memory only and is dropped when the server stops.`;
    $("orgCard").classList.toggle("hidden", !s.hasKey);
    $("forgetKey").classList.toggle("hidden", s.keySource !== "paste");
    $("writeHint").textContent = s.allowWrites ? "Cancel is enabled. Each cancel asks you to type the network name." : "Read only. Start the server with --allow-writes to cancel upgrades.";
  }

  async function refreshStatus() {
    state.status = (await api("/api/status")).data;
    renderStatus();
  }

  async function loadOrganizations() {
    const { data } = await api("/api/orgs");
    state.orgs = data.organizations || [];
    state.cachedAt = data.cachedAt || {};
    if (state.orgs.length === 1) state.selected.add(state.orgs[0].id);
    renderOrgList();
  }

  function renderOrgList() {
    const list = clear($("orgList"));
    const needle = $("orgSearch").value.trim().toLowerCase();
    const shown = state.orgs.filter((org) => !needle || org.name.toLowerCase().includes(needle) || org.id.includes(needle));
    for (const org of shown) {
      const box = el("input", { type: "checkbox" });
      box.checked = state.selected.has(org.id);
      box.addEventListener("change", () => {
        if (box.checked) state.selected.add(org.id); else state.selected.delete(org.id);
        $("orgCount").textContent = `${state.selected.size} of ${state.orgs.length} selected`;
      });
      const meta = [];
      if (state.snapshots.has(org.id)) meta.push("loaded");
      if (state.cachedAt[org.id]) meta.push(`cached ${relative(new Date(state.cachedAt[org.id] * 1000).toISOString())}`);
      if (!org.apiEnabled) meta.push("API disabled");
      list.append(el("label", { class: "org-item", title: org.id }, box, el("span", { text: org.name }), el("span", { class: "meta", text: meta.join(" · ") })));
    }
    if (!shown.length) list.append(el("div", { class: "empty", text: "No organization matches." }));
    $("orgCount").textContent = `${state.selected.size} of ${state.orgs.length} selected`;
  }

  // ---------- loading ----------
  function showProgress(line, done, total, error) {
    $("progressCard").classList.remove("hidden");
    const bar = $("progressBar");
    const fill = $("progressFill");
    const lineNode = $("progressLine");
    lineNode.textContent = line;
    lineNode.classList.toggle("progress-error", Boolean(error));
    const finished = !error && done === 1 && total === 1;
    if (error) {
      bar.classList.remove("indeterminate");
      fill.style.width = "0%";
      return;
    }
    if (finished) {
      bar.classList.remove("indeterminate");
      fill.style.width = "100%";
      return;
    }
    bar.classList.add("indeterminate");
    fill.style.width = "";
  }

  function setBusy(busy) {
    for (const id of ["loadBtn", "reloadBtn", "clearCacheBtn", "loadEmptyBtn"]) {
      if ($(id)) $(id).disabled = busy;
    }
  }

  // One ring per firmware product, counting real devices only: every device contributes once,
  // under the version its network is configured to. Networks with no device add nothing.
  function appendConfiguredRings(devices) {
    const byProduct = configuredCounts(devices);
    const cards = [];
    for (const [product, versions] of [...byProduct.entries()].sort((a, b) => productName(a[0]).localeCompare(productName(b[0])))) {
      const items = [...versions.entries()].sort((a, b) => b[1] - a[1]).map(([label, value], index) => ({
        label, key: label, value, color: PALETTE[index % PALETTE.length],
      }));
      const card = countCard(
        `${productName(product)} · configured firmware`,
        "Each device in view counted once under the version its network is configured to for this product. This is the configured target, not the version the device is running. Click a slice to filter.",
        `configured-${product}`, "Configured version", items,
      );
      donutChart(card.body, items, (item) => (item.key === NOT_REPORTED ? null : toggleFilter("configuredVersion", item.key)), "devices");
      cards.push(card.card);
    }
    return cards;
  }

  async function startLoadEmpty() {
    const orgIds = [...state.snapshots.keys()].filter((orgId) => state.snapshots.get(orgId).firmwareDeferredForEmpty);
    if (!orgIds.length) { showProgress("No empty networks were skipped.", 1, 1); return; }
    setBusy(true);
    showProgress("Loading firmware for empty networks", 0, 0);
    try {
      const { data } = await api("/api/load-empty", { method: "POST", body: { orgIds }, allow: [409] });
      if (!data.started) showProgress("A load is already running. Following it.", 0, 0);
      await pollProgress(data.taskId);
    } catch (error) {
      showProgress(error.message, 0, 0, true);
      setBusy(false);
    }
  }

  async function startLoad(orgIds, force) {
    if (!orgIds.length) { showProgress("Select at least one organization.", 0, 0, true); return; }
    setBusy(true);
    showProgress(force ? "Clearing cache and starting" : "Starting", 0, 0);
    try {
      const { data } = await api("/api/load", { method: "POST", body: { orgIds, force, skipEmptyNetworks: $("skipEmptyOnLoad").checked }, allow: [409] });
      if (!data.started) showProgress("A load is already running. Following it.", 0, 0);
      await pollProgress(data.taskId);
    } catch (error) {
      showProgress(error.message, 0, 0, true);
      setBusy(false);
    }
  }

  function pollProgress(taskId) {
    return new Promise((resolve) => {
      const tick = async () => {
        try {
          const { data } = await api("/api/progress");
          if (data.taskId && taskId && data.taskId !== taskId && data.state !== "running") { resolve(); return; }
          if (data.state === "running") {
            showProgress(data.line || "Loading", 0, 0);
            state.polling = setTimeout(tick, 500);
            return;
          }
          if (data.state === "error") { showProgress(data.error, 0, 0, true); setBusy(false); resolve(); return; }
          showProgress(data.summary || "Done", 1, 1);
          await fetchBundles(data.orgIds || []);
          setBusy(false);
          resolve();
        } catch (error) {
          showProgress(error.message, 0, 0, true);
          setBusy(false);
          resolve();
        }
      };
      tick();
    });
  }

  async function fetchBundles(orgIds) {
    for (const orgId of orgIds) {
      try {
        const { data } = await api(`/api/bundle?org=${encodeURIComponent(orgId)}`);
        state.snapshots.set(orgId, data);
        state.uptime.delete(orgId);
      } catch (error) {
        showProgress(error.message, 0, 0, true);
      }
    }
    for (const orgId of [...state.snapshots.keys()]) {
      if (!state.selected.has(orgId) && !orgIds.includes(orgId)) state.snapshots.delete(orgId);
    }
    try {
      const { data } = await api("/api/orgs");
      state.cachedAt = data.cachedAt || {};
    } catch (_) { /* the org list stays as it was */ }
    rebuildIndex();
    renderOrgList();
    $("dashboard").classList.toggle("hidden", state.snapshots.size === 0);
    buildFilterControls();
    buildAdminOptions();
    renderAll();
  }

  // ---------- filters ----------
  function optionList(key) {
    const scope = adminScope();
    const devices = allDevices().filter((device) => deviceMatches(device, scope, key));
    const networks = allNetworks().filter((net) => networkVisible(net.orgId, net.id, scope, {}, key));
    const firmware = allFirmware().filter((row) => networkVisible(row.orgId, row.networkId, scope, { product: row.product, currentVersion: row.currentVersion }, key));
    const values = new Map();
    const add = (value, label) => { if (value !== "" && value !== undefined && value !== null && !values.has(value)) values.set(value, label ?? value); };
    if (key === "org") for (const net of networks) add(net.orgId, net.orgName);
    if (key === "network") {
      for (const net of networks) add(netKey(net.orgId, net.id), state.snapshots.size > 1 || selected("org").length !== 1 ? `${net.name} (${net.orgName})` : net.name);
    }
    if (key === "netTag") for (const net of networks) for (const tag of net.tags) add(tag);
    if (key === "netData") for (const net of networks) for (const value of netDataStates(net)) add(value, NET_DATA_LABEL[value]);
    if (key === "configuredVersion") {
      // Matched against devices, but the options come from the network catalog rows.
      for (const row of firmware) add(row.currentVersion);
    } else if (DEVICE_VALUE[key]) {
      const labelOf = OPTION_LABEL[key];
      for (const device of devices) for (const value of [].concat(DEVICE_VALUE[key](device))) add(value, labelOf && labelOf(value));
    }
    if (key === "eox" && [...values.keys()].some((value) => value !== "none")) add("any", "End of sale or support (any)");
    if (key === "compliance") {
      for (const device of devices) add(device.compliance, COMPLIANCE_LABEL[device.compliance] || device.compliance);
      if ([...values.keys()].some((value) => value !== "compliant" && value !== "device-managed")) add("noncompliant", "Not on configured version (any)");
    }
    if (key === "catalyst") {
      for (const device of devices) {
        const platform = switchPlatform(device);
        if (platform) add(platform, CATALYST_LABEL[platform] || platform);
      }
      if ([...values.keys()].some((item) => item !== "ms" && item !== "unknown")) add("catalyst", "Any Catalyst switch");
    }
    return [...values.entries()].sort((a, b) => String(a[1]).localeCompare(String(b[1]), undefined, { numeric: true }));
  }

  function dropSummary(picked, options) {
    if (!picked.size) return "All";
    const labels = options.filter(([value]) => picked.has(value)).map(([, label]) => label);
    if (labels.length === 1) return labels[0];
    if (labels.length === 2) return labels.join(", ");
    return `${labels.length} selected`;
  }

  function closeFilterMenus(except) {
    for (const panel of document.querySelectorAll(".drop-panel")) {
      const field = panel.closest(".drop-field");
      if (except && field && field.contains(except)) continue;
      panel.classList.add("hidden");
      const toggle = field && field.querySelector(".drop-toggle");
      if (toggle) toggle.classList.remove("open");
    }
    if (!except) state.openFilter = "";
  }

  function buildFilterControls() {
    const container = clear($("filters"));
    for (const filter of FILTERS) {
      if (filter.text) {
        const control = el("input", { type: "search", placeholder: "Name, serial, MAC, IP, tag" });
        control.value = state.filters.search || "";
        let timer = null;
        control.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => setFilter("search", control.value.trim()), 200); });
        container.append(el("label", { class: "field" }, el("span", { text: filter.label }), control));
        continue;
      }
      const options = optionList(filter.key);
      const picked = new Set(selected(filter.key));
      const seen = new Set(options.map(([value]) => value));
      for (const value of picked) {
        if (!seen.has(value)) options.push([value, value]);
      }
      const open = state.openFilter === filter.key;
      const toggle = el("button", { type: "button", class: `drop-toggle ${open ? "open" : ""}` },
        el("span", { class: "value", text: dropSummary(picked, options) }),
        el("span", { class: "caret", text: open ? "▴" : "▾" }));
      const panel = el("div", { class: `drop-panel ${open ? "" : "hidden"}`, role: "listbox", "aria-multiselectable": "true" });
      for (const [value, label] of options) {
        const box = el("input", { type: "checkbox" });
        box.checked = picked.has(value);
        box.addEventListener("change", (event) => {
          event.stopPropagation();
          state.openFilter = filter.key;
          toggleFilter(filter.key, value);
        });
        panel.append(el("label", null, box, el("span", { text: label })));
      }
      if (!options.length) panel.append(el("div", { class: "drop-empty", text: "No matching values" }));
      toggle.addEventListener("click", (event) => {
        event.stopPropagation();
        const willOpen = panel.classList.contains("hidden");
        closeFilterMenus();
        if (willOpen) {
          state.openFilter = filter.key;
          panel.classList.remove("hidden");
          toggle.classList.add("open");
          toggle.querySelector(".caret").textContent = "▴";
        }
      });
      panel.addEventListener("click", (event) => event.stopPropagation());
      container.append(el("div", { class: "field drop-field" }, el("span", { text: filter.label }), toggle, panel));
    }
  }

  function buildAdminOptions() {
    const select = $("adminView");
    const current = state.admin;
    const admins = new Map();
    for (const snap of state.snapshots.values()) {
      for (const admin of snap.admins || []) {
        if (!admin.email) continue;
        const key = admin.email.toLowerCase();
        const entry = admins.get(key) || { email: admin.email, name: admin.name, access: [] };
        entry.access.push(`${snap.org.name}: ${admin.orgAccess === "none" ? `${(admin.networkIds || []).length} networks` : admin.orgAccess}`);
        admins.set(key, entry);
      }
    }
    clear(select);
    select.append(el("option", { value: "", text: "Everyone (full view)" }));
    for (const [key, admin] of [...admins.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
      select.append(el("option", { value: key, text: `${admin.email}${admin.name ? ` (${admin.name})` : ""}`, title: admin.access.join(" · ") }));
    }
    select.value = admins.has(current) ? current : "";
    state.admin = select.value;
  }

  function renderChips() {
    const chips = clear($("chips"));
    const addChip = (label, onRemove) => chips.append(el("span", { class: "chip" }, label, el("button", { type: "button", title: "Remove filter", text: "×", onclick: onRemove })));
    for (const filter of FILTERS) {
      if (filter.text) {
        if (state.filters.search) addChip(`${filter.label}: ${state.filters.search}`, () => setFilter("search", ""));
        continue;
      }
      const labels = new Map(optionList(filter.key));
      for (const value of selected(filter.key)) {
        addChip(`${filter.label}: ${labels.get(value) || value}`, () => toggleFilter(filter.key, value));
      }
    }
    for (const value of selected("cause")) {
      addChip(`Cause: ${CAUSE_LABEL[value] || value}`, () => toggleFilter("cause", value));
    }
    const banner = $("adminBanner");
    if (state.admin) {
      const scope = adminScope();
      const parts = [...scope.entries()].map(([orgId, allowed]) => {
        const name = state.snapshots.get(orgId).org.name;
        return allowed === "all" ? `${name}: all networks` : `${name}: ${allowed.size} network(s)`;
      });
      banner.textContent = `Viewing as ${state.admin}. ${parts.join(" · ")}. This filters the page only. It is not access control.`;
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  function renderPartialBanner() {
    const banner = $("partialBanner");
    const parts = [];
    for (const snap of state.snapshots.values()) {
      const items = snap.partial || [];
      const firmware = items.filter((item) => item.dataset === "firmware").map((item) => item.networkName);
      const staged = items.filter((item) => item.dataset === "staged").map((item) => item.networkName);
      const pieces = [];
      if (firmware.length) pieces.push(`firmware catalog for ${firmware.length} network(s) (${firmware.join(", ")})`);
      if (staged.length) pieces.push(`staged upgrades for ${staged.length} network(s) (${staged.join(", ")})`);
      if (pieces.length) parts.push(`${snap.org.name}: ${pieces.join("; ")}`);
    }
    banner.textContent = parts.length
      ? `Some Dashboard data could not be read. ${parts.join(" · ")}. Devices in those networks have no configured version, and missing staged data is not the same as nothing staged. Filter on "Network firmware data" to see them, or use "Clear cache and reload" to try again.`
      : "";
    banner.classList.toggle("hidden", !parts.length);
  }

  // ---------- KPIs ----------
  function renderKpis(devices) {
    const container = clear($("kpis"));
    const scheduled = filteredUpgrades("scheduled").length + filteredUpgrades("staged").filter((row) => row.pendingStages).length;
    const groups = [
      {
        topic: "Health & Scope",
        tiles: [
          { num: devices.length, cap: "Devices in view", tone: "", apply: () => resetFilters() },
          { num: devices.filter((d) => d.severity === "ok").length, cap: "OK", tone: "ok", key: "severity", value: "ok" },
          { num: devices.filter((d) => d.severity === "warning").length, cap: "Warning", tone: "warn", key: "severity", value: "warning" },
          { num: devices.filter((d) => d.severity === "critical").length, cap: "Critical", tone: "bad", key: "severity", value: "critical" },
          { num: devices.filter((d) => d.severity === "not-assessed").length, cap: severityLabel("not-assessed"), tone: "info", key: "severity", value: "not-assessed" },
        ],
      },
      {
        topic: "Compliance & Upgrades",
        tiles: [
          { num: devices.filter(isMismatch).length, cap: "Not on configured version", tone: "warn", key: "compliance", value: "noncompliant", tab: "compliance" },
          { num: scheduled, cap: "Scheduled upgrades", tone: "info", tab: "upgrades" },
        ],
      },
      {
        topic: "Status & Posture",
        tiles: [
          { num: devices.filter((d) => d.releaseType === "beta" || d.releaseType === "candidate").length, cap: "On beta or candidate", tone: "info", key: "releaseType", values: ["beta", "candidate"] },
          { num: devices.filter((d) => d.eoxStatus).length, cap: "End of sale or support", tone: "bad", key: "eox", value: "any", tab: "eox" },
          { num: devices.filter((d) => d.status === "dormant" || d.status === "offline").length, cap: "Offline or dormant", tone: "", key: "status", values: ["offline", "dormant"] },
          { num: devices.filter(isDeviceManaged).length, cap: "Configuration source: Device", tone: "info", key: "mgmt", value: "monitored" },
        ],
      },
    ];
    for (const group of groups) {
      container.append(el("div", { class: "kpi-group" },
        el("div", { class: "kpi-group-tag", text: group.topic }),
        el("div", { class: "kpi-group-items" },
          group.tiles.map((tile) => {
            const values = tile.values || [tile.value];
            const active = tile.key && values.some((value) => selected(tile.key).includes(value));
            return el("button", {
              type: "button", class: `kpi ${tile.tone} ${active ? "active" : ""}`,
              onclick: () => {
                if (tile.apply) tile.apply();
                else if (tile.key) toggleFilterValues(tile.key, values);
                if (tile.tab) switchTab(tile.tab);
                renderAll();
              },
            }, el("span", { class: "num", text: String(tile.num) }), el("span", { class: "cap", text: tile.cap }));
          }),
        ),
      ));
    }
  }

  function appendTopicGroup(container, title, caption, cards) {
    const valid = cards.filter(Boolean);
    if (!valid.length) return;
    container.append(el("section", { class: "topic-group" },
      el("div", { class: "topic-head" },
        el("h3", { text: title }),
        caption ? el("span", { class: "caption flush", text: caption }) : null,
      ),
      el("div", { class: "charts" }, ...valid),
    ));
  }

  // ---------- overview ----------
  // Fixed buckets counted from `rows`; `fieldOf` returns the bucket key of one row.
  function bucketItems(rows, keys, fieldOf, labelOf, colorOf) {
    return keys.map((key) => ({ label: labelOf(key), key, value: rows.filter((row) => fieldOf(row) === key).length, color: colorOf(key) }));
  }

  // Chart card whose CSV export is the label and count of each item.
  function countCard(title, caption, csvName, csvLabel, items, countLabel = "Devices") {
    return chartCard(title, caption, () => downloadCsv(csvName, [{ key: "label", label: csvLabel }, { key: "value", label: countLabel }], items));
  }

  function overviewHealth(container, devices, cloudSourced) {
    const severity = bucketItems(devices, SEVERITY_ORDER, (d) => d.severity, severityLabel, (value) => SEVERITY_COLOR[value])
      .filter((item) => item.value || item.key !== "not-assessed");
    const healthCard = countCard("Firmware health", "Firmware status only. Critical: last upgrade failed. Warning: firmware locked, not running the configured version, or running beta or candidate firmware. Not assessed: nothing to compare, either because the Configuration source is Device (Dashboard sets no firmware target) or because Dashboard returned an empty firmware field. End of sale and end of support are shown under Lifecycle, not here.",
      "severity", "Severity", severity);
    donutChart(healthCard.body, severity, (item) => toggleFilter("severity", item.key));

    const releases = bucketItems(cloudSourced, ["stable", "candidate", "beta", "legacy", "unknown"], releaseKey, (value) => value, (value) => RELEASE_COLOR[value]);
    const releaseCard = countCard("Release type of running firmware", "Release type of the version each device runs, as Dashboard labels it for that network. Devices with Configuration source Device are not included: they have no catalog release type.",
      "release-types", "Release type", releases);
    donutChart(releaseCard.body, releases, (item) => toggleFilter("releaseType", item.key));

    // Raw `firmware` field read by exact string, for every device regardless of configuration source.
    const messages = bucketItems(devices, ["not-configured", "locked", "compliant", "unknown"], (d) => d.firmwareFieldState, (value) => FIELD_STATE_LABEL[value], (value) => FIELD_STATE_COLOR[value])
      .filter((item) => item.value);
    const messageCard = countCard("Firmware field messages",
      "The raw firmware field of every device in view, matched as whole strings. 'Not running configured version' and 'Firmware locked. Please contact support.' are messages Dashboard returns instead of a version identifier. Click a slice to filter.",
      "firmware-field-messages", "Firmware field", messages);
    donutChart(messageCard.body, messages, (item) => toggleFilter("fieldState", item.key), "devices");

    appendTopicGroup(container, "Firmware health & release posture", "Compliance severity, release train distribution and the firmware field messages Dashboard returns", [healthCard.card, releaseCard.card, messageCard.card]);
  }

  function overviewInventory(container, devices) {
    const byProduct = [...countBy(devices, (d) => d.productType)].sort((a, b) => b[1] - a[1]).map(([key, value], index) => ({ label: productName(key), key, value, color: PALETTE[index % PALETTE.length] }));
    const inventoryCard = countCard("Inventory by device type", "Devices in view by product type. Click a bar to filter.", "inventory-by-type", "Device type", byProduct);
    barChart(inventoryCard.body, byProduct, (item) => toggleFilter("productType", item.key));

    const statuses = bucketItems(devices, ["online", "alerting", "offline", "dormant", "unknown"], (d) => d.status, (value) => value, (value) => STATUS_COLOR[value]).filter((item) => item.value);
    const statusCard = countCard("Device status", "Availability as Dashboard reports it now. Dormant devices have not checked in for a long time.", "device-status", "Status", statuses);
    barChart(statusCard.body, statuses, (item) => toggleFilter("status", item.key));

    const modeColor = { monitored: COLORS.info, managed: COLORS.accent, "not-reported": COLORS.muted };
    const modes = bucketItems(devices, ["monitored", "managed", "not-reported"], DEVICE_VALUE.mgmt, (value) => MODE_LABEL[value], (value) => modeColor[value]);
    const modeCard = countCard("Configuration source", "Dashboard device mode: Device is monitored, Cloud is managed. Click a bar to filter.", "configuration-source", "Configuration source", modes);
    barChart(modeCard.body, modes.filter((item) => item.value), (item) => toggleFilter("mgmt", item.key));

    appendTopicGroup(container, "Inventory & device status", "Product family counts, real-time availability, and cloud vs device configuration management", [inventoryCard.card, statusCard.card, modeCard.card]);
  }

  // Configuration source Cloud: running version and configured target come from the network catalog.
  // Device-source switches never enter these charts; they have their own pie.
  function overviewProducts(container, cloudSourced) {
    const productKeys = [...countBy(cloudSourced, (d) => d.firmwareProduct).keys()];
    const versionRows = [];
    const groups = productKeys.map((product) => {
      const rows = cloudSourced.filter((d) => d.firmwareProduct === product);
      const versions = [...countBy(rows, (d) => d.runningVersion || "Unknown")].sort((a, b) => b[1] - a[1]);
      const top = versions.slice(0, 6);
      const rest = versions.slice(6).reduce((sum, item) => sum + item[1], 0);
      const segments = top.map(([label, value], index) => ({ label, value, color: PALETTE[index % PALETTE.length] }));
      if (rest) segments.push({ label: "Other versions", value: rest, color: COLORS.muted });
      const label = product ? productName(product) : "Switch (product not determined)";
      for (const [version, count] of versions) versionRows.push({ product: label, version, count });
      return { label, segments, product };
    }).sort((a, b) => a.label.localeCompare(b.label));
    const versionSpreadCard = chartCard("Version spread by product", "Each bar splits a product's Configuration source Cloud devices by running version. Hover for the version, click to filter. Device-source switches are in their own chart.",
      () => downloadCsv("version-spread", [{ key: "product", label: "Product" }, { key: "version", label: "Running version" }, { key: "count", label: "Devices" }], versionRows));
    stackedChart(versionSpreadCard.body, groups, (group, seg) => { if (seg.label !== "Other versions" && seg.label !== "Unknown") toggleFilter("version", seg.label); });

    const productTiles = appendConfiguredRings(cloudSourced);
    appendTopicGroup(container, "Product firmware & configured targets", "Configuration source Cloud: running versions and the configured network target of the devices in view", [versionSpreadCard.card, ...productTiles]);
  }

  function overviewDeviceSource(container, deviceSourced) {
    if (!deviceSourced.length) return;
    const reported = [...countBy(deviceSourced, DEVICE_VALUE.rawFirmware)].sort((a, b) => b[1] - a[1])
      .map(([label, value], index) => ({ label, key: label, value, color: label === NOT_REPORTED ? COLORS.muted : PALETTE[index % PALETTE.length] }));
    const deviceCard = countCard("Configuration source Device · firmware field (raw)",
      "Devices Dashboard only monitors. Each slice is the firmware field exactly as the device record returns it. Nothing is matched to a catalog version or reformatted, so a value such as ios-xe is a value with no version number in it.",
      "device-source-firmware", "Firmware field (raw)", reported);
    donutChart(deviceCard.body, reported, (item) => toggleFilter("rawFirmware", item.key), "devices");
    appendTopicGroup(container, "Configuration source Device", "Switches whose firmware Dashboard does not manage. No configured target, release type or compliance verdict applies", [deviceCard.card]);
  }

  function overviewPlatforms(container, devices) {
    const platformColor = { ms: COLORS.accent, "cloud-managed": COLORS.accent2, monitored: COLORS.info, "unknown-catalyst": COLORS.muted, unknown: COLORS.line };
    const platforms = bucketItems(devices, ["ms", "cloud-managed", "monitored", "unknown-catalyst", "unknown"], switchPlatform, (value) => CATALYST_LABEL[value], (value) => platformColor[value]);
    const platformCard = countCard("Switch platforms", "Taken from the network firmware catalog (switch vs switchCatalyst) and the exact device-mode detail. Model names are not used.",
      "switch-platforms", "Platform", platforms, "Switches");
    barChart(platformCard.body, platforms.filter((item) => item.value), (item) => toggleFilter("catalyst", item.key));
    appendTopicGroup(container, "Switch platforms", "Meraki MS vs Catalyst switch classification from the network firmware catalog and device mode detail", [platformCard.card]);
  }

  function overviewOrgs(container, devices) {
    if (state.snapshots.size < 2) return;
    const orgs = [...state.snapshots.values()].map((snap, index) => ({
      label: snap.org.name, orgId: snap.org.id, index,
      segments: bucketItems(devices.filter((d) => d.orgId === snap.org.id), SEVERITY_ORDER, (d) => d.severity, severityLabel, (value) => SEVERITY_COLOR[value]),
    }));
    const orgColumns = [{ key: "label", label: "Organization" }, ...SEVERITY_ORDER.map((value, at) => ({ key: value, label: severityLabel(value), csv: (row) => row.segments[at].value }))];
    const orgCard = chartCard("Organizations compared", "Firmware health per organization. Click a segment to filter.",
      () => downloadCsv("organizations", orgColumns, orgs));
    stackedChart(orgCard.body, orgs, (group, seg) => { state.filters.org = [group.orgId]; state.filters.severity = [seg.key]; pruneFilters(); buildFilterControls(); renderAll(); });
    appendTopicGroup(container, "Organizations compared", "Firmware health comparison across selected organizations", [orgCard.card]);
  }

  function overviewAvailability(container) {
    const unavailable = [...state.snapshots.values()].filter((snap) => snap.unavailable && snap.unavailable.length);
    if (!unavailable.length) return;
    const info = chartCard("Data not available", "These datasets could not be read with this key or license. Related columns show n/a.");
    for (const snap of unavailable) info.body.append(el("div", { text: `${snap.org.name}: ${snap.unavailable.join(", ")}` }));
    appendTopicGroup(container, "Data availability", "Datasets not accessible with this API key or license", [info.card]);
  }

  function renderOverview(devices) {
    const container = clear($("charts"));
    const cloudSourced = devices.filter((d) => !isDeviceManaged(d));
    overviewHealth(container, devices, cloudSourced);
    overviewInventory(container, devices);
    overviewProducts(container, cloudSourced);
    overviewDeviceSource(container, devices.filter(isDeviceManaged));
    overviewPlatforms(container, devices);
    overviewOrgs(container, devices);
    overviewAvailability(container);
  }

  // ---------- inventory ----------
  const DEVICE_COLUMNS = [
    { key: "name", label: "Device", render: (d) => d.name },
    { key: "model", label: "Model" },
    { key: "productType", label: "Type", render: (d) => productName(d.productType), csv: (d) => d.productType },
    { key: "platform", label: "Platform", render: (d) => (d.catalystMode ? badge(CATALYST_LABEL[d.catalystMode], d.catalystMode === "monitored" ? "info" : "accent") : ""), csv: (d) => d.catalystMode },
    { key: "deviceMode", label: "Configuration source", render: (d) => badge(MODE_LABEL[d.managementMode] || MODE_LABEL["not-reported"], isDeviceManaged(d) ? "info" : ""), csv: (d) => d.managementMode },
    { key: "runningVersion", label: "Running", mono: true },
    { key: "firmwareField", label: "Firmware field (raw)", mono: true, render: (d) => d.firmwareField || NOT_REPORTED, csv: (d) => d.firmwareField },
    { key: "targetVersion", label: "Configured", mono: true },
    { key: "releaseType", label: "Release", render: (d) => (isDeviceManaged(d) ? "" : badge(d.releaseType, toneRelease(d.releaseType))), csv: (d) => (isDeviceManaged(d) ? "" : d.releaseType) },
    { key: "versionsBehind", label: "Behind", num: true },
    { key: "status", label: "Status", render: (d) => badge(d.status, toneStatus(d.status)) },
    { key: "severity", label: "Severity", render: (d) => severityBadge(d.severity), csv: (d) => severityLabel(d.severity) },
    { key: "cause", label: "Mismatch cause", render: (d) => (d.cause ? badge(CAUSE_LABEL[d.cause] || d.cause, toneCause(d.cause)) : ""), csv: (d) => CAUSE_LABEL[d.cause] || "" },
    { key: "eoxStatus", label: "Lifecycle", render: (d) => (d.eoxStatus ? badge(EOX_LABEL[d.eoxStatus], toneEox(d.eoxStatus)) : ""), csv: (d) => EOX_LABEL[d.eoxStatus] },
  ];

  const DEVICE_CSV = [
    { key: "orgName", label: "Organization" }, { key: "networkName", label: "Network" }, { key: "name", label: "Device" },
    { key: "serial", label: "Serial" }, { key: "mac", label: "MAC" }, { key: "lanIp", label: "IP" }, { key: "model", label: "Model" },
    { key: "productType", label: "Device type" }, { key: "firmwareProduct", label: "Firmware product" },
    { key: "managementMode", label: "Configuration source" }, { key: "catalystMode", label: "Catalyst mode" },
    { key: "tags", label: "Tags" }, { key: "status", label: "Status" }, { key: "runningVersion", label: "Running version" },
    { key: "firmwareField", label: "Firmware field (raw)" },
    { key: "firmwareFieldState", label: "Firmware field message", csv: (d) => FIELD_STATE_LABEL[d.firmwareFieldState] || d.firmwareFieldState },
    { key: "targetVersion", label: "Configured version" }, { key: "releaseType", label: "Release type" },
    { key: "latestStable", label: "Newest stable" }, { key: "versionsBehind", label: "Stable versions behind" },
    { key: "compliance", label: "Configured version state" }, { key: "cause", label: "Mismatch cause", csv: (d) => CAUSE_LABEL[d.cause] || "" },
    { key: "causeDetail", label: "Cause detail" }, { key: "severity", label: "Severity" }, { key: "reasons", label: "Severity reasons" },
    { key: "pendingUpgrade", label: "Pending upgrade", csv: (d) => (d.pendingUpgrade ? `${d.pendingUpgrade.toVersion} at ${d.pendingUpgrade.time}` : "") },
    { key: "lastUpgradeStatus", label: "Last upgrade status" }, { key: "lastUpgradeTime", label: "Last upgrade time" }, { key: "lastUpgradeTo", label: "Last upgrade to" },
    { key: "eoxStatus", label: "EoX status" }, { key: "endOfSaleAt", label: "End of sale" }, { key: "endOfSupportAt", label: "End of support" },
    { key: "uptime", label: "Online since", csv: (d) => uptimeFor(d).onlineSince || "" },
    { key: "availability", label: "Availability % (31 days)", csv: (d) => uptimeFor(d).availabilityPct ?? "" },
  ];

  function uptimeFor(device) {
    const data = state.uptime.get(device.orgId);
    return (data && data.devices[device.serial]) || {};
  }

  function renderInventory(devices) {
    const container = clear($("inventory"));
    if (state.flat) {
      const table = el("div");
      container.append(table);
      renderTable(table, {
        id: "inventory-flat",
        columns: [{ key: "orgName", label: "Organization" }, { key: "networkName", label: "Network" }, ...DEVICE_COLUMNS],
        rows: devices, onRow: openDevice, tall: true,
      });
      return;
    }
    const byOrg = new Map();
    for (const device of devices) {
      if (!byOrg.has(device.orgId)) byOrg.set(device.orgId, new Map());
      const nets = byOrg.get(device.orgId);
      if (!nets.has(device.networkId)) nets.set(device.networkId, []);
      nets.get(device.networkId).push(device);
    }
    if (!byOrg.size) { container.append(el("div", { class: "empty", text: "No device matches the current filters." })); return; }
    const tree = el("div", { class: "tree" });
    const multiOrg = state.snapshots.size > 1;
    for (const [orgId, nets] of byOrg) {
      const snap = state.snapshots.get(orgId);
      const orgDevices = [...nets.values()].flat();
      const orgOpen = !multiOrg || state.expandedOrgs.has(orgId);
      const body = el("div", { class: "org-body" });
      if (multiOrg) {
        const head = el("div", {
          class: "org-head", onclick: () => { toggle(state.expandedOrgs, orgId); renderInventory(filteredDevices()); },
        }, el("span", { class: "caret", text: orgOpen ? "▾" : "▸" }), snap.org.name,
        el("span", { class: "muted", text: `${nets.size} networks · ${orgDevices.length} devices` }),
        el("span", { class: "grow" }), severityBar(orgDevices));
        tree.append(el("div", { class: "org-group" }, head, orgOpen ? body : null));
      } else {
        tree.append(body);
      }
      if (!orgOpen) continue;
      const sortedNets = [...nets.entries()].sort((a, b) => (a[1][0].networkName || "").localeCompare(b[1][0].networkName || ""));
      for (const [networkId, netDevices] of sortedNets.slice(0, 600)) {
        const key = netKey(orgId, networkId);
        const net = networkIndex.get(key);
        const open = state.expandedNets.has(key);
        const critical = netDevices.filter((d) => d.severity === "critical").length;
        const warning = netDevices.filter((d) => d.severity === "warning").length;
        const mismatch = netDevices.filter(isMismatch).length;
        const scheduled = netDevices.filter((d) => d.pendingUpgrade).length;
        const row = el("div", { class: "net-row", onclick: () => { toggle(state.expandedNets, key); renderInventory(filteredDevices()); } },
          el("span", { class: "caret", text: open ? "▾" : "▸" }),
          el("span", { class: "name", title: netDevices[0].networkName, text: netDevices[0].networkName }),
          el("span", { class: "tags hide-narrow", title: net ? net.tags.join(", ") : "", text: net && net.tags.length ? net.tags.join(", ") : "no tags" }),
          el("span", { class: "muted", text: `${netDevices.length} dev` }),
          el("span", { class: "hide-narrow" },
            critical ? badge(`${critical} critical`, "bad") : null,
            warning ? badge(`${warning} warning`, "warn") : null,
            mismatch ? badge(`${mismatch} mismatch`, "accent") : null,
            scheduled ? badge(`${scheduled} scheduled`, "info") : null,
            net && net.hasMonitored ? badge("Configuration source Device", "info") : null,
            net && net.firmwareStatus === "failed" ? badge("firmware data missing", "warn") : null,
            net && net.stagedStatus === "failed" ? badge("staged data missing", "warn") : null,
            !critical && !warning && !(net && net.firmwareStatus === "failed")
              ? (netDevices.every((d) => d.severity === "not-assessed") ? badge("not assessed", "info") : badge("up to date", "ok")) : null),
          severityBar(netDevices));
        body.append(row);
        if (open) {
          const table = el("div", { class: "net-body" });
          body.append(table);
          renderTable(table, { id: `net-${key}`, columns: DEVICE_COLUMNS, rows: netDevices, onRow: openDevice });
        }
      }
      if (nets.size > 600) body.append(el("div", { class: "table-note", text: `Showing 600 of ${nets.size} networks. Narrow the filters or use the flat table.` }));
    }
    container.append(tree);
  }

  function severityBar(devices) {
    return miniBar(["ok", "warning", "critical", "not-assessed"].map((value) => ({ label: value, value: devices.filter((d) => d.severity === value).length, color: SEVERITY_COLOR[value] })));
  }

  function toggle(set, key) { if (set.has(key)) set.delete(key); else set.add(key); }

  // ---------- firmware by network ----------
  const FIRMWARE_PRODUCT_COLUMNS = [
    { key: "productName", label: "Product" },
    { key: "deviceCount", label: "Devices", num: true },
    { key: "currentVersion", label: "Configured version", mono: true },
    { key: "currentReleaseType", label: "Release", render: (r) => badge(r.currentReleaseType || "unknown", toneRelease(r.currentReleaseType)) },
    { key: "latestStable", label: "Newest stable", mono: true },
    { key: "versionsBehind", label: "Behind", num: true, render: (r) => (r.versionsBehind == null ? badge("unknown", "") : badge(String(r.versionsBehind), "")), csv: (r) => r.versionsBehind },
    { key: "nextUpgradeTime", label: "Next upgrade", render: (r) => (r.nextUpgradeTime ? `${fmtNetworkTime(r.nextUpgradeTime)} → ${r.nextUpgradeTo}` : ""), csv: (r) => (r.nextUpgradeTime ? `${r.nextUpgradeTime} to ${r.nextUpgradeTo}` : "") },
    { key: "lastUpgradeTime", label: "Last upgrade", render: (r) => (r.lastUpgradeTime ? `${fmtDate(r.lastUpgradeTime)} ${r.lastUpgradeFrom} → ${r.lastUpgradeTo}` : ""), csv: (r) => (r.lastUpgradeTime ? `${r.lastUpgradeTime} ${r.lastUpgradeFrom} to ${r.lastUpgradeTo}` : "") },
    { key: "available", label: "Available", render: (r) => `${r.available.length} versions`, csv: (r) => r.available.map((v) => `${v.shortName} (${v.releaseType})`) },
  ];
  const FIRMWARE_COLUMNS = [{ key: "orgName", label: "Organization" }, { key: "networkName", label: "Network" }, ...FIRMWARE_PRODUCT_COLUMNS];
  const FIRMWARE_CSV = [{ key: "orgName", label: "Organization" }, { key: "networkName", label: "Network" }, { key: "networkTags", label: "Network tags" }, ...FIRMWARE_PRODUCT_COLUMNS];

  function renderFirmware() {
    const rows = filteredFirmware();
    renderTable($("firmwareTable"), { id: "firmware", columns: FIRMWARE_COLUMNS, rows, onRow: openFirmware, tall: true });
    return rows;
  }

  // ---------- upgrades ----------
  const adminText = (who) => (who ? `${who.name} <${who.email}>` : "");
  const scheduledByCsv = (r) => (r.scheduledBy ? `${r.scheduledBy.email}${r.scheduledBy.match === "api-call" ? " (API call, product not recorded)" : ""}` : "");
  const rescheduledByCsv = (r) => (r.rescheduledBy ? r.rescheduledBy.email : "");
  const editText = (edit) => `${fmtTime(edit.ts)} ${edit.email}: ${edit.from} → ${edit.to}`;

  function byText(row) {
    const who = row.scheduledBy;
    if (!who) return el("span", { class: "muted", text: "not in change log" });
    if (who.match === "api-call") {
      return el("span", { title: `API call on this network, ${fmtTime(who.ts)}. The change log does not record the product or version.` }, `${who.email || who.name} `, badge("API call", ""));
    }
    return el("span", { title: `Scheduled ${fmtTime(who.ts)} for ${who.scheduledFor}` }, who.email || who.name);
  }

  function rescheduledText(row) {
    const who = row.rescheduledBy;
    if (!who) return "";
    const count = who.edits.length;
    return el("span", { title: who.edits.map(editText).join("\n") }, `${who.email || who.name} `, badge(`${count} edit${count === 1 ? "" : "s"}`, "info"));
  }

  function cancelButton(row) {
    if (!row.cancelable) return "";
    const enabled = state.status && state.status.allowWrites;
    return el("button", {
      type: "button", class: "small danger", disabled: !enabled,
      title: enabled ? "Cancel this upgrade" : "Start the server with --allow-writes to enable",
      text: row.kind === "staged" ? "Cancel pending" : "Cancel",
      onclick: (event) => { event.stopPropagation(); openCancel(row); },
    });
  }

  function renderUpgrades() {
    const scheduled = filteredUpgrades("scheduled");
    renderTable($("scheduledTable"), {
      id: "scheduled", rows: scheduled, onRow: openUpgrade, empty: "No scheduled upgrades in view.",
      columns: [
        { key: "time", label: "When", render: (r) => `${fmtNetworkTime(r.time)} (${relative(r.time)})` },
        { key: "orgName", label: "Organization" },
        { key: "networkName", label: "Network" },
        { key: "productName", label: "Product" },
        { key: "fromVersion", label: "From", mono: true },
        { key: "toVersion", label: "To", mono: true },
        { key: "toReleaseType", label: "Release", render: (r) => badge(r.toReleaseType || "unknown", toneRelease(r.toReleaseType)) },
        { key: "targetCount", label: "Targets", num: true },
        { key: "by", label: "Scheduled by", render: byText, csv: scheduledByCsv },
        { key: "reby", label: "Rescheduled by", render: rescheduledText, csv: rescheduledByCsv },
        { key: "action", label: "", render: cancelButton, csv: () => "" },
      ],
    });
    const staged = filteredUpgrades("staged");
    renderTable($("stagedTable"), {
      id: "staged", rows: staged, onRow: openUpgrade, empty: "No staged upgrades in view.",
      columns: [
        { key: "time", label: "First stage", render: (r) => (r.time ? `${fmtNetworkTime(r.time)} (${relative(r.time)})` : "") },
        { key: "orgName", label: "Organization" },
        { key: "networkName", label: "Network" },
        { key: "productName", label: "Product" },
        { key: "toVersion", label: "To", mono: true },
        { key: "stages", label: "Stages", render: (r) => r.stages.map((s) => badge(`${s.groupName || "group"}: ${s.status}`, s.status === "completed" ? "ok" : s.status === "pending" ? "info" : "")), csv: (r) => r.stages.map((s) => `${s.groupName}: ${s.status} ${s.scheduledFor}`) },
        { key: "pendingStages", label: "Pending", num: true },
        { key: "by", label: "Scheduled by", render: byText, csv: scheduledByCsv },
        { key: "reby", label: "Rescheduled by", render: rescheduledText, csv: rescheduledByCsv },
        { key: "action", label: "", render: cancelButton, csv: () => "" },
      ],
    });
    const recent = filteredUpgrades("recent");
    renderTable($("recentTable"), {
      id: "recent", rows: recent, onRow: openUpgrade, empty: "No upgrades in the last 90 days in view.",
      columns: [
        { key: "time", label: "Started", render: (r) => fmtNetworkTime(r.time) },
        { key: "completedAt", label: "Completed", render: (r) => fmtNetworkTime(r.completedAt) },
        { key: "orgName", label: "Organization" },
        { key: "networkName", label: "Network" },
        { key: "productName", label: "Product" },
        { key: "fromVersion", label: "From", mono: true },
        { key: "toVersion", label: "To", mono: true },
        { key: "status", label: "Status", render: (r) => badge(r.status, toneUpgradeStatus(r.status) || "info") },
        { key: "deviceOutcomes", label: "Device outcomes", render: (r) => Object.entries(r.deviceOutcomes).map(([k, v]) => badge(`${v} ${k}`, toneUpgradeStatus(k))), csv: (r) => Object.entries(r.deviceOutcomes).map(([k, v]) => `${k}: ${v}`) },
        { key: "by", label: "Scheduled by", render: byText, csv: scheduledByCsv },
        { key: "reby", label: "Rescheduled by", render: rescheduledText, csv: rescheduledByCsv },
      ],
    });
    return { scheduled, staged, recent };
  }

  // ---------- compliance ----------
  function renderCompliance(devices) {
    // `devices` is already filtered, including the cause filter.
    const rows = devices.filter(isMismatch);
    const charts = clear($("complianceCharts"));
    const causes = [...countBy(rows, (d) => d.cause || "unknown")]
      .sort((a, b) => b[1] - a[1]).map(([key, value]) => ({ label: CAUSE_LABEL[key] || key, key, value, color: CAUSE_COLOR[key] || COLORS.muted }));
    let card = countCard("Why devices are not on the configured version", "Failed or skipped upgrades come from the device's upgrade history. Restriction is the exact firmware-locked field from Dashboard.",
      "mismatch-causes", "Cause", causes);
    barChart(card.body, causes, (item) => toggleFilter("cause", item.key));
    charts.append(card.card);
    const models = [...countBy(rows, (d) => d.model)].sort((a, b) => b[1] - a[1]).slice(0, 12).map(([key, value], index) => ({ label: key, key, value, color: PALETTE[index % PALETTE.length] }));
    card = countCard("Mismatched devices by model", "Models with the most devices off their configured version.", "mismatch-models", "Model", models);
    barChart(card.body, models, (item) => toggleFilter("model", item.key));
    charts.append(card.card);

    renderTable($("complianceTable"), {
      id: "compliance", rows, onRow: openDevice, tall: true, empty: "Every device in view runs its configured version.",
      columns: [
        { key: "name", label: "Device" },
        { key: "orgName", label: "Organization" },
        { key: "networkName", label: "Network" },
        { key: "model", label: "Model" },
        { key: "runningVersion", label: "Running", mono: true },
        { key: "targetVersion", label: "Configured", mono: true },
        { key: "firmwareField", label: "Firmware field (raw)", mono: true, render: (d) => d.firmwareField || NOT_REPORTED, csv: (d) => d.firmwareField },
        { key: "cause", label: "Cause", render: (d) => badge(CAUSE_LABEL[d.cause] || d.cause, toneCause(d.cause)), csv: (d) => CAUSE_LABEL[d.cause] || d.cause },
        { key: "causeDetail", label: "Detail", wrap: true },
        { key: "lastUpgradeStatus", label: "Last attempt", render: (d) => (d.lastUpgradeStatus ? `${d.lastUpgradeStatus} ${fmtDate(d.lastUpgradeTime)}` : "") },
        { key: "status", label: "Status", render: (d) => badge(d.status, toneStatus(d.status)) },
      ],
    });
    return rows;
  }

  // ---------- EoX ----------
  function eoxModels(devices) {
    const models = new Map();
    for (const d of devices) {
      const entry = models.get(d.model) || { model: d.model, productType: d.productType, count: 0, eoxStatus: d.eoxStatus, endOfSaleAt: d.endOfSaleAt, endOfSupportAt: d.endOfSupportAt, networks: new Set() };
      entry.count += 1;
      entry.networks.add(d.networkId);
      if (!entry.endOfSupportAt && d.endOfSupportAt) Object.assign(entry, { eoxStatus: d.eoxStatus, endOfSaleAt: d.endOfSaleAt, endOfSupportAt: d.endOfSupportAt });
      models.set(d.model, entry);
    }
    return [...models.values()].map((entry) => ({
      ...entry, networkCount: entry.networks.size,
      daysToSupport: entry.endOfSupportAt ? Math.round((new Date(entry.endOfSupportAt).getTime() - Date.now()) / 86400000) : null,
    }));
  }

  function renderEox(devices) {
    const models = eoxModels(devices);
    const charts = clear($("eoxCharts"));
    const statuses = bucketItems(devices, ["endOfSupport", "endOfSale", "nearEndOfSupport", "none"], DEVICE_VALUE.eox, OPTION_LABEL.eox,
      (key) => EOX_COLOR[key === "none" ? "" : key]);
    let card = countCard("Lifecycle status", "Devices in view by end-of-sale and end-of-support notice.", "eox-status", "Lifecycle", statuses);
    donutChart(card.body, statuses, (item) => toggleFilter("eox", item.key));
    charts.append(card.card);

    const years = new Map();
    for (const d of devices) if (d.endOfSupportAt) { const y = d.endOfSupportAt.slice(0, 4); years.set(y, (years.get(y) || 0) + 1); }
    const thisYear = new Date().getFullYear();
    const timeline = [...years.entries()].sort().map(([year, value]) => ({ label: `End of support ${year}`, value, color: Number(year) <= thisYear ? COLORS.bad : Number(year) <= thisYear + 2 ? COLORS.warn : COLORS.info }));
    card = countCard("End-of-support timeline", "Devices reaching end of support by year. Red is this year or earlier, amber within two years.", "eox-timeline", "Year", timeline);
    barChart(card.body, timeline);
    charts.append(card.card);

    renderTable($("eoxTable"), {
      id: "eox", rows: models, tall: true,
      onRow: (m) => { state.filters.model = m.model; buildFilterControls(); switchTab("inventory"); renderAll(); },
      columns: [
        { key: "model", label: "Model" },
        { key: "productType", label: "Type", render: (m) => productName(m.productType) },
        { key: "count", label: "Devices", num: true },
        { key: "networkCount", label: "Networks", num: true },
        { key: "eoxStatus", label: "Lifecycle", render: (m) => badge(EOX_LABEL[m.eoxStatus || ""], toneEox(m.eoxStatus)), csv: (m) => EOX_LABEL[m.eoxStatus || ""] },
        { key: "endOfSaleAt", label: "End of sale", render: (m) => fmtDate(m.endOfSaleAt) },
        { key: "endOfSupportAt", label: "End of support", render: (m) => fmtDate(m.endOfSupportAt) },
        { key: "daysToSupport", label: "Days to end of support", num: true, sortValue: (m) => (m.daysToSupport === null ? 1e9 : m.daysToSupport),
          render: (m) => (m.daysToSupport === null ? "" : badge(m.daysToSupport < 0 ? `${-m.daysToSupport} days ago` : `${m.daysToSupport} days`, m.daysToSupport < 0 ? "bad" : m.daysToSupport < 730 ? "warn" : "info")) },
      ],
    });
  }

  // ---------- drawer ----------
  function openDrawer(title, nodes) {
    $("drawerTitle").textContent = title;
    clear($("drawerBody")).append(...nodes);
    $("drawer").classList.remove("hidden");
  }

  function kv(pairs) {
    return el("dl", { class: "kv" }, pairs.filter(([, value]) => value !== "" && value !== null && value !== undefined)
      .flatMap(([key, value]) => [el("dt", { text: key }), el("dd", null, value)]));
  }

  function deviceUptimeBlock(d) {
    if (!state.uptime.has(d.orgId)) {
      return el("div", null, el("button", { type: "button", class: "small", text: "Load uptime for this organization", onclick: () => loadUptime(d.orgId, () => openDevice(d)) }));
    }
    const up = uptimeFor(d);
    return el("div", null, kv([
      ["Online since", up.onlineSince ? `${fmtTime(up.onlineSince)} (${duration((Date.now() - new Date(up.onlineSince).getTime()) / 1000)})` : up.onlineAllWindow ? "Online for the whole 31-day window" : "n/a"],
      ["Availability (31 days)", up.availabilityPct === null || up.availabilityPct === undefined ? "n/a" : `${up.availabilityPct}%`],
      ["Status changes (31 days)", String(up.changes ?? 0)],
    ]));
  }

  function deviceFirmwareRows(d) {
    const managed = isDeviceManaged(d);
    const net = networkIndex.get(netKey(d.orgId, d.networkId));
    return kv([
      ["Running version", el("span", { class: "mono", text: managed ? "Not tracked by Dashboard" : d.runningVersion || "n/a" })],
      ["Configured version", el("span", { class: "mono", text: managed ? "None (Configuration source Device)" : d.targetVersion || "n/a" })],
      ["Network firmware data", net && net.firmwareStatus === "failed" ? badge(NET_DATA_LABEL["firmware-failed"], "warn") : ""],
      ["Release type", managed ? "" : badge(d.releaseType, toneRelease(d.releaseType))],
      ["Newest stable", el("span", { class: "mono", text: d.latestStable })],
      ["Stable versions behind", d.versionsBehind == null ? "unknown" : String(d.versionsBehind)],
      ["Firmware field (raw)", el("span", { class: "mono", text: d.firmwareField || NOT_REPORTED })],
      ["Firmware field message", FIELD_STATE_LABEL[d.firmwareFieldState] || d.firmwareFieldState],
      ["Mismatch cause", d.cause ? badge(CAUSE_LABEL[d.cause] || d.cause, toneCause(d.cause)) : ""],
      ["Cause detail", d.causeDetail],
      ["Pending upgrade", d.pendingUpgrade ? `${d.pendingUpgrade.toVersion} at ${fmtNetworkTime(d.pendingUpgrade.time)}` : ""],
      ["Config updated", fmtTime(d.configurationUpdatedAt)],
    ]);
  }

  function deviceHistoryBlock(d) {
    if (!d.history.length) return el("div", { class: "muted", text: "Dashboard reports no per-device upgrade history for this device." });
    const tone = (status) => ({ failed: "bad", completed: "ok", scheduled: "info" }[status] || "warn");
    return el("div", { class: "table-wrap" }, el("table", null,
      el("thead", null, el("tr", null, ["When", "From", "To", "Outcome"].map((h) => el("th", { text: h })))),
      el("tbody", null, d.history.map((h) => el("tr", null,
        el("td", { text: fmtNetworkTime(h.time) }), el("td", { class: "mono", text: h.from }), el("td", { class: "mono", text: h.to }),
        el("td", null, badge(h.status || h.detail || "n/a", tone(h.status))))))));
  }

  function openDevice(d) {
    const link = /^https:\/\//.test(d.url) ? el("a", { href: d.url, target: "_blank", rel: "noopener noreferrer", text: "Open in Dashboard" }) : null;
    openDrawer(d.name, [
      el("div", { class: "row" }, severityBadge(d.severity), badge(d.status, toneStatus(d.status)), d.eoxStatus ? badge(EOX_LABEL[d.eoxStatus], toneEox(d.eoxStatus)) : null, link),
      d.reasons.length ? el("ul", { class: "reasons" }, d.reasons.map((reason) => el("li", { text: reason }))) : null,
      kv([
        ["Organization", d.orgName], ["Network", d.networkName], ["Serial", el("span", { class: "mono", text: d.serial })],
        ["MAC", el("span", { class: "mono", text: d.mac })], ["IP", el("span", { class: "mono", text: d.lanIp })],
        ["Model", `${d.model}${d.sku ? ` (${d.sku})` : ""}`], ["Type", productName(d.productType)],
        ["Configuration source", MODE_LABEL[d.managementMode] || MODE_LABEL["not-reported"]],
        ["Switch platform", d.catalystMode ? CATALYST_LABEL[d.catalystMode] : ""],
        ["Tags", d.tags.join(", ")],
      ]),
      el("div", { class: "section-title", text: "Firmware" }), deviceFirmwareRows(d),
      el("div", { class: "section-title", text: "Uptime" }), deviceUptimeBlock(d),
      el("div", { class: "section-title", text: "Lifecycle" }),
      kv([["End of sale", fmtDate(d.endOfSaleAt) || "No notice"], ["End of support", fmtDate(d.endOfSupportAt) || "No notice"], ["Claimed", fmtDate(d.claimedAt)]]),
      el("div", { class: "section-title", text: "Upgrade history (latest 5)" }), deviceHistoryBlock(d),
    ]);
  }

  function openFirmware(r) {
    openDrawer(`${r.networkName} · ${r.productName}`, [
      kv([["Organization", r.orgName], ["Network tags", r.networkTags.join(", ")], ["Devices", String(r.deviceCount)],
        ["Configured version", `${r.currentVersion} (${r.currentReleaseType || "unknown"}, released ${fmtDate(r.currentReleaseDate)})`],
        ["Newest stable", r.latestStable], ["Next upgrade", r.nextUpgradeTime ? `${fmtNetworkTime(r.nextUpgradeTime)} to ${r.nextUpgradeTo}` : "Not scheduled"],
        ["Last upgrade", r.lastUpgradeTime ? `${fmtNetworkTime(r.lastUpgradeTime)} from ${r.lastUpgradeFrom} to ${r.lastUpgradeTo}` : ""],
        ["Beta program", r.participateInNextBetaRelease ? "Joins the next beta" : "No"]]),
      el("div", { class: "section-title", text: "Available versions" }),
      el("div", { class: "table-wrap" }, el("table", null,
        el("thead", null, el("tr", null, ["Version", "Release type", "Released", ""].map((h) => el("th", { text: h })))),
        el("tbody", null, r.available.map((v) => el("tr", null,
          el("td", { class: "mono", text: v.shortName }), el("td", null, badge(v.releaseType, toneRelease(v.releaseType))),
          el("td", { text: fmtDate(v.releaseDate) }),
          el("td", null, v.shortName === r.currentVersion ? badge("configured", "accent") : null, v.shortName === r.latestStable ? badge("newest stable", "ok") : null)))))),
    ]);
  }

  function openUpgrade(r) {
    const nodes = [kv([
      ["Organization", r.orgName], ["Network", r.networkName], ["Product", r.productName],
      ["When", r.time ? `${fmtNetworkTime(r.time)} (${relative(r.time)})` : ""], ["Completed", fmtNetworkTime(r.completedAt)],
      ["From", r.fromVersion], ["To", `${r.toVersion}${r.toReleaseType ? ` (${r.toReleaseType})` : ""}`], ["Status", r.status],
      ["Scheduled by", !r.scheduledBy ? "Not in the change log"
        : r.scheduledBy.match === "api-call" ? `${adminText(r.scheduledBy)}, API call on this network, ${fmtTime(r.scheduledBy.ts)} (the change log does not record the product or version)`
        : `${adminText(r.scheduledBy)}, ${fmtTime(r.scheduledBy.ts)}, for ${r.scheduledBy.scheduledFor}`],
      ["Rescheduled by", r.rescheduledBy ? adminText(r.rescheduledBy) : "No date or time edits in the change log"],
    ])];
    if (r.rescheduledBy) {
      nodes.push(el("div", { class: "section-title", text: "Date and time edits" }));
      nodes.push(el("div", { class: "table-wrap" }, el("table", null,
        el("thead", null, el("tr", null, ["When", "Admin", "From", "To"].map((h) => el("th", { text: h })))),
        el("tbody", null, r.rescheduledBy.edits.map((e) => el("tr", null, el("td", { text: fmtTime(e.ts) }), el("td", { text: e.email || e.name }), el("td", { class: "mono", text: e.from }), el("td", { class: "mono", text: e.to })))))));
    }
    if (r.cancelable) nodes.push(el("div", { class: "row" }, cancelButton(r)));
    if (r.stages) {
      nodes.push(el("div", { class: "section-title", text: "Stages" }));
      nodes.push(el("div", { class: "table-wrap" }, el("table", null,
        el("thead", null, el("tr", null, ["Group", "Scheduled", "Started", "Completed", "Status"].map((h) => el("th", { text: h })))),
        el("tbody", null, r.stages.map((s) => el("tr", null, el("td", { text: s.groupName || s.groupId }), el("td", { text: fmtNetworkTime(s.scheduledFor) }), el("td", { text: fmtNetworkTime(s.startedAt) }), el("td", { text: fmtNetworkTime(s.completedAt) }), el("td", null, badge(s.status, s.status === "completed" ? "ok" : "info"))))))));
    }
    if (r.targets) {
      nodes.push(el("div", { class: "section-title", text: `Target devices (${r.targets.length})` }));
      nodes.push(el("div", { class: "table-wrap" }, el("table", null,
        el("thead", null, el("tr", null, ["Device", "Serial", "Model", "Status"].map((h) => el("th", { text: h })))),
        el("tbody", null, r.targets.map((t) => el("tr", null, el("td", { text: t.name }), el("td", { class: "mono", text: t.serial }), el("td", { text: t.model }), el("td", null, badge(t.status, toneStatus(t.status)))))))));
      nodes.push(el("button", { type: "button", class: "small", text: "Export targets CSV", onclick: () => downloadCsv("upgrade-targets", [{ key: "name", label: "Device" }, { key: "serial", label: "Serial" }, { key: "model", label: "Model" }, { key: "status", label: "Status" }], r.targets) }));
    }
    if (r.deviceOutcomes && Object.keys(r.deviceOutcomes).length) {
      nodes.push(el("div", { class: "section-title", text: "Device outcomes" }));
      nodes.push(el("div", null, Object.entries(r.deviceOutcomes).map(([k, v]) => badge(`${v} ${k}`, ""))));
    }
    openDrawer(`${r.kind === "recent" ? "Upgrade" : r.kind === "staged" ? "Staged upgrade" : "Scheduled upgrade"} · ${r.networkName}`, nodes);
  }

  async function loadUptime(orgId, then) {
    showProgress("Reading 31 days of availability history", 0, 0);
    try {
      const { data } = await api(`/api/uptime?org=${encodeURIComponent(orgId)}`);
      state.uptime.set(orgId, data);
      showProgress(`Uptime loaded for ${Object.keys(data.devices).length} devices`, 1, 1);
      if (then) then();
    } catch (error) {
      showProgress(error.message, 0, 0, true);
    }
  }

  // ---------- cancel ----------
  let cancelToken = "";
  let cancelOrg = "";

  async function openCancel(row) {
    const dialog = $("cancelDialog");
    cancelToken = ""; cancelOrg = row.orgId;
    $("cancelSummary").textContent = "Checking the current state of this upgrade.";
    $("cancelName").textContent = "";
    $("cancelConfirm").value = "";
    $("cancelResult").textContent = "";
    $("cancelResult").className = "result";
    $("cancelGo").disabled = true;
    dialog.showModal();
    try {
      const { data } = await api("/api/writes/token", { method: "POST", body: { kind: row.kind, orgId: row.orgId, networkId: row.networkId, product: row.product } });
      cancelToken = data.token;
      $("cancelSummary").textContent = data.summary;
      $("cancelName").textContent = data.networkName;
      $("cancelConfirm").focus();
    } catch (error) {
      $("cancelSummary").textContent = error.message;
    }
  }

  async function confirmCancel() {
    $("cancelGo").disabled = true;
    try {
      const { data } = await api("/api/writes/cancel", { method: "POST", body: { token: cancelToken, confirm: $("cancelConfirm").value } });
      cancelToken = "";
      $("cancelResult").textContent = data.message;
      $("cancelResult").className = `result ${data.verified ? "" : "progress-error"}`;
      await startLoad([cancelOrg], false);
    } catch (error) {
      cancelToken = "";
      $("cancelResult").textContent = error.message;
      $("cancelResult").className = "result progress-error";
    }
  }

  // ---------- render everything ----------
  function switchTab(tab) {
    state.tab = tab;
    for (const button of $("tabs").querySelectorAll("button")) button.classList.toggle("active", button.dataset.tab === tab);
    for (const section of document.querySelectorAll(".tab")) section.classList.toggle("hidden", section.id !== `tab-${tab}`);
  }

  function renderAll() {
    if (!state.snapshots.size) return;
    const deferred = [...state.snapshots.values()].some((snap) => snap.firmwareDeferredForEmpty);
    $("loadEmptyBtn").classList.toggle("hidden", !deferred);
    const devices = filteredDevices();
    renderChips();
    renderPartialBanner();
    renderKpis(devices);
    const total = allDevices().length;
    $("filterSummary").textContent = `${devices.length} of ${total} devices · ${state.snapshots.size} organization(s)`;
    $("countInventory").textContent = String(devices.length);
    renderOverview(devices);
    renderInventory(devices);
    const firmware = renderFirmware();
    $("countFirmware").textContent = String(firmware.length);
    const ups = renderUpgrades();
    $("countUpgrades").textContent = String(ups.scheduled.length + ups.staged.length);
    const mismatched = renderCompliance(devices);
    $("countCompliance").textContent = String(mismatched.length);
    renderEox(devices);
    $("countEox").textContent = String(devices.filter((d) => d.eoxStatus).length);
  }

  function resetFilters() {
    state.openFilter = "";
    state.filters = {};
    state.excludeEmptyNetworks = false; state.admin = "";
    $("excludeEmptyNetworks").checked = false; $("adminView").value = "";
    buildFilterControls();
  }

  // ---------- wiring ----------
  function wire() {
    document.addEventListener("click", () => closeFilterMenus());
    $("keyForm").addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = $("apiKey");
      const value = input.value;
      input.value = "";
      $("keyError").textContent = "";
      try {
        await api("/api/key", { method: "POST", body: { apiKey: value } });
        await refreshStatus();
        await loadOrganizations();
      } catch (error) {
        $("keyError").textContent = error.message;
      }
    });
    $("forgetKey").addEventListener("click", async () => {
      await api("/api/key", { method: "DELETE" });
      state.snapshots.clear(); state.uptime.clear(); state.orgs = [];
      $("dashboard").classList.add("hidden");
      await refreshStatus();
      if (state.status.hasKey) await loadOrganizations();
    });
    $("orgSearch").addEventListener("input", renderOrgList);
    $("selectAll").addEventListener("click", () => {
      const needle = $("orgSearch").value.trim().toLowerCase();
      for (const org of state.orgs) if (!needle || org.name.toLowerCase().includes(needle)) state.selected.add(org.id);
      renderOrgList();
    });
    $("selectNone").addEventListener("click", () => { state.selected.clear(); renderOrgList(); });
    $("loadBtn").addEventListener("click", () => startLoad([...state.selected], false));
    $("reloadBtn").addEventListener("click", () => startLoad([...state.selected], true));
    $("loadEmptyBtn").addEventListener("click", () => startLoadEmpty());
    $("clearCacheBtn").addEventListener("click", async () => {
      try {
        const { data } = await api("/api/cache/clear", { method: "POST", body: {} });
        state.uptime.clear();
        state.cachedAt = {};
        showProgress(`Cache cleared (${data.removed} entries). Load again to fetch fresh data.`, 1, 1);
        renderOrgList();
      } catch (error) { showProgress(error.message, 0, 0, true); }
    });
    $("resetFilters").addEventListener("click", () => { resetFilters(); renderAll(); });
    $("excludeEmptyNetworks").addEventListener("change", (event) => { state.excludeEmptyNetworks = event.target.checked; buildFilterControls(); renderAll(); });
    $("adminView").addEventListener("change", (event) => { state.admin = event.target.value; renderAll(); });
    for (const button of $("tabs").querySelectorAll("button")) button.addEventListener("click", () => switchTab(button.dataset.tab));
    $("flatView").addEventListener("change", (event) => { state.flat = event.target.checked; renderInventory(filteredDevices()); });
    $("expandAll").addEventListener("click", () => {
      for (const d of filteredDevices()) { state.expandedOrgs.add(d.orgId); state.expandedNets.add(netKey(d.orgId, d.networkId)); }
      renderInventory(filteredDevices());
    });
    $("collapseAll").addEventListener("click", () => { state.expandedNets.clear(); state.expandedOrgs.clear(); renderInventory(filteredDevices()); });
    $("exportInventory").addEventListener("click", () => downloadCsv("inventory", DEVICE_CSV, filteredDevices()));
    $("exportFirmware").addEventListener("click", () => downloadCsv("firmware-by-network", FIRMWARE_CSV, filteredFirmware()));
    const upgradeCsv = [
      { key: "orgName", label: "Organization" }, { key: "networkName", label: "Network" }, { key: "productName", label: "Product" },
      { key: "time", label: "Time" }, { key: "completedAt", label: "Completed" }, { key: "status", label: "Status" },
      { key: "fromVersion", label: "From" }, { key: "toVersion", label: "To" }, { key: "toReleaseType", label: "Release type" },
      { key: "targetCount", label: "Targets" }, { key: "pendingStages", label: "Pending stages" },
      { key: "stages", label: "Stages", csv: (r) => (r.stages || []).map((s) => `${s.groupName}: ${s.status} ${s.scheduledFor}`) },
      { key: "deviceOutcomes", label: "Device outcomes", csv: (r) => Object.entries(r.deviceOutcomes || {}).map(([k, v]) => `${k}: ${v}`) },
      { key: "by", label: "Scheduled by", csv: (r) => (r.scheduledBy ? `${adminText(r.scheduledBy)}${r.scheduledBy.match === "api-call" ? " (API call, product not recorded)" : ""}` : "") },
      { key: "byWhen", label: "Scheduled at (change log)", csv: (r) => (r.scheduledBy ? r.scheduledBy.ts : "") },
      { key: "byFor", label: "Scheduled for (change log)", csv: (r) => (r.scheduledBy ? r.scheduledBy.scheduledFor : "") },
      { key: "reby", label: "Rescheduled by", csv: (r) => adminText(r.rescheduledBy) },
      { key: "rebyEdits", label: "Date and time edits", csv: (r) => (r.rescheduledBy ? r.rescheduledBy.edits.map(editText) : []) },
    ];
    $("exportScheduled").addEventListener("click", () => downloadCsv("scheduled-upgrades", upgradeCsv, filteredUpgrades("scheduled")));
    $("exportStaged").addEventListener("click", () => downloadCsv("staged-upgrades", upgradeCsv, filteredUpgrades("staged")));
    $("exportRecent").addEventListener("click", () => downloadCsv("recent-upgrades", upgradeCsv, filteredUpgrades("recent")));
    $("exportCompliance").addEventListener("click", () => downloadCsv("not-on-configured-version", DEVICE_CSV, filteredDevices().filter(isMismatch)));
    $("exportEox").addEventListener("click", () => downloadCsv("lifecycle-by-model", [
      { key: "model", label: "Model" }, { key: "productType", label: "Type" }, { key: "count", label: "Devices" }, { key: "networkCount", label: "Networks" },
      { key: "eoxStatus", label: "EoX status" }, { key: "endOfSaleAt", label: "End of sale" }, { key: "endOfSupportAt", label: "End of support" }, { key: "daysToSupport", label: "Days to end of support" },
    ], eoxModels(filteredDevices())));
    $("drawerClose").addEventListener("click", () => $("drawer").classList.add("hidden"));
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") $("drawer").classList.add("hidden"); });
    $("cancelConfirm").addEventListener("input", () => { $("cancelGo").disabled = !cancelToken || $("cancelConfirm").value.trim() !== $("cancelName").textContent; });
    $("cancelGo").addEventListener("click", confirmCancel);
    $("cancelClose").addEventListener("click", () => { cancelToken = ""; $("cancelDialog").close(); });
  }

  async function init() {
    wire();
    try {
      await refreshStatus();
      if (state.status.hasKey) await loadOrganizations();
      const progress = (await api("/api/progress")).data;
      if (progress.state === "running") { setBusy(true); pollProgress(progress.taskId); }
      else if (progress.state === "done" && state.status.hasKey && (progress.orgIds || []).length) {
        for (const orgId of progress.orgIds) state.selected.add(orgId);
        showProgress(`${progress.summary} · restored from cache`, 1, 1);
        await fetchBundles(progress.orgIds);
      }
    } catch (error) {
      showProgress(error.message, 0, 0, true);
    }
  }

  init();
})();
