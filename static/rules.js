"use strict";

// Firmware classification and filter rules with no DOM or page state, so they can be tested with node --test.
// Every rule compares exact Dashboard field values; nothing is normalised or partially matched.
(function (root) {
  const NOT_REPORTED = "Not reported";
  const NOT_APPLICABLE = "not-applicable";

  // Configuration source Device: Dashboard sets no firmware target, so the firmware field is
  // shown as received and is never matched against a catalog.
  const isDeviceManaged = (d) => d.managementMode === "monitored";
  // Not on the configured version. Device-managed devices have no configured version to miss.
  const isMismatch = (d) => d.compliance !== "compliant" && d.compliance !== "device-managed";
  // Device-managed switches have no catalog release type; an empty one on a Cloud device is "unknown".
  const releaseKey = (d) => (isDeviceManaged(d) ? NOT_APPLICABLE : d.releaseType || "unknown");

  function switchPlatform(device) {
    if (device.catalystMode === "monitored") return "monitored";
    if (device.firmwareProduct === "switchCatalyst") return device.catalystMode || "unknown-catalyst";
    if (device.firmwareProduct === "switch") return "ms";
    if (device.productType === "switch") return "unknown";
    return "";
  }

  // "complete" means the firmware catalog was loaded and no staged read failed.
  function netDataStates(net) {
    const states = [];
    if (net.firmwareStatus === "failed") states.push("firmware-failed");
    if (net.stagedStatus === "failed") states.push("staged-failed");
    if (net.firmwareStatus === "skipped-empty" || net.firmwareStatus === "no-firmware-products") states.push(net.firmwareStatus);
    if (!states.length) states.push("complete");
    return states;
  }

  // Each device counted once, under its product and the version its network is configured to.
  function configuredCounts(devices) {
    const byProduct = new Map();
    for (const device of devices) {
      if (!device.firmwareProduct) continue;
      const label = device.targetVersion || NOT_REPORTED;
      const bucket = byProduct.get(device.firmwareProduct) || new Map();
      bucket.set(label, (bucket.get(label) || 0) + 1);
      byProduct.set(device.firmwareProduct, bucket);
    }
    return byProduct;
  }

  // Per filter key: the device value(s) compared with the selected values, and the source of the
  // option list. Matching uses this table unless the key is also in DEVICE_PREDICATE.
  const DEVICE_VALUE = {
    devTag: (d) => d.tags,
    productType: (d) => d.productType,
    model: (d) => d.model,
    version: (d) => d.runningVersion,
    configuredVersion: (d) => d.targetVersion,
    releaseType: releaseKey,
    severity: (d) => d.severity,
    status: (d) => d.status,
    mgmt: (d) => d.managementMode || "not-reported",
    rawFirmware: (d) => d.firmwareField || NOT_REPORTED,
    fieldState: (d) => d.firmwareFieldState,
    eox: (d) => d.eoxStatus || "none",
    cause: (d) => d.cause,
  };

  // Matching for filters with a grouped option ("noncompliant", "catalyst", "any"). Wins over DEVICE_VALUE
  // for the same key (eox), where DEVICE_VALUE then only supplies the option list.
  const DEVICE_PREDICATE = {
    compliance: (d, value) => (value === "noncompliant" ? isMismatch(d) : d.compliance === value),
    catalyst: (d, value) => (value === "catalyst" ? d.firmwareProduct === "switchCatalyst" || switchPlatform(d) === "monitored" : switchPlatform(d) === value),
    eox: (d, value) => (value === "any" ? Boolean(d.eoxStatus) : (d.eoxStatus || "none") === value),
  };

  const listOf = (value) => (value == null || value === "" ? [] : Array.isArray(value) ? value : [value]);

  // True when the device passes every device-level filter in `filters`, except the one named `ignoreKey`.
  function deviceFieldsMatch(device, filters, ignoreKey) {
    for (const key of new Set([...Object.keys(DEVICE_VALUE), ...Object.keys(DEVICE_PREDICATE)])) {
      if (key === ignoreKey) continue;
      const wanted = listOf(filters[key]);
      if (!wanted.length) continue;
      const predicate = DEVICE_PREDICATE[key];
      const ok = predicate
        ? wanted.some((value) => predicate(device, value))
        : wanted.some((value) => [].concat(DEVICE_VALUE[key](device)).includes(value));
      if (!ok) return false;
    }
    return true;
  }

  const rules = {
    NOT_REPORTED, NOT_APPLICABLE, DEVICE_VALUE,
    isDeviceManaged, isMismatch, releaseKey, switchPlatform, netDataStates, configuredCounts, deviceFieldsMatch,
  };
  root.FwccRules = rules;
  if (typeof module !== "undefined" && module.exports) module.exports = rules;
})(globalThis);
