"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const rules = require("../../static/rules.js");

const cloudMs = { managementMode: "managed", productType: "switch", firmwareProduct: "switch", catalystMode: "", compliance: "compliant", releaseType: "stable", targetVersion: "MS 18.1.8", tags: ["core"], severity: "ok", firmwareField: "switch-18-1-8", firmwareFieldState: "compliant", eoxStatus: "" };
const deviceCatalyst = { managementMode: "monitored", productType: "switch", firmwareProduct: "", catalystMode: "monitored", compliance: "device-managed", releaseType: "", targetVersion: "", tags: [], severity: "not-assessed", firmwareField: "ios-xe", firmwareFieldState: "compliant", eoxStatus: "endOfSale" };
const cloudCatalyst = { ...cloudMs, firmwareProduct: "switchCatalyst", catalystMode: "cloud-managed", targetVersion: "IOS XE 17.15.5" };
const lagging = { ...cloudMs, compliance: "not-configured", firmwareField: "Not running configured version", firmwareFieldState: "not-configured", severity: "warning" };

test("device-managed switches are never counted as a configured-version mismatch", () => {
  assert.equal(rules.isMismatch(deviceCatalyst), false);
  assert.equal(rules.isMismatch(cloudMs), false);
  assert.equal(rules.isMismatch(lagging), true);
  assert.equal(rules.isMismatch({ ...cloudMs, compliance: "locked" }), true);
});

test("release type is not applicable for Device and unknown when Dashboard gives none", () => {
  assert.equal(rules.releaseKey(deviceCatalyst), rules.NOT_APPLICABLE);
  assert.equal(rules.releaseKey({ ...cloudMs, releaseType: "" }), "unknown");
  assert.equal(rules.releaseKey(cloudMs), "stable");
});

test("switch platform comes from exact device mode and firmware product", () => {
  assert.equal(rules.switchPlatform(deviceCatalyst), "monitored");
  assert.equal(rules.switchPlatform(cloudCatalyst), "cloud-managed");
  assert.equal(rules.switchPlatform({ ...cloudCatalyst, catalystMode: "" }), "unknown-catalyst");
  assert.equal(rules.switchPlatform(cloudMs), "ms");
  assert.equal(rules.switchPlatform({ ...cloudMs, firmwareProduct: "" }), "unknown");
  assert.equal(rules.switchPlatform({ productType: "wireless", firmwareProduct: "wireless" }), "");
});

test("configured rings count each device once and skip devices with no firmware product", () => {
  const counts = rules.configuredCounts([cloudMs, cloudMs, lagging, cloudCatalyst, deviceCatalyst, { ...cloudMs, targetVersion: "" }]);
  assert.deepEqual([...counts.keys()].sort(), ["switch", "switchCatalyst"]);
  assert.deepEqual(Object.fromEntries(counts.get("switch")), { "MS 18.1.8": 3, [rules.NOT_REPORTED]: 1 });
  assert.deepEqual(Object.fromEntries(counts.get("switchCatalyst")), { "IOS XE 17.15.5": 1 });
});

test("network data states flag failed reads and default to complete", () => {
  assert.deepEqual(rules.netDataStates({ firmwareStatus: "loaded", stagedStatus: "loaded" }), ["complete"]);
  assert.deepEqual(rules.netDataStates({ firmwareStatus: "failed", stagedStatus: "failed" }), ["firmware-failed", "staged-failed"]);
  assert.deepEqual(rules.netDataStates({ firmwareStatus: "skipped-empty", stagedStatus: "" }), ["skipped-empty"]);
});

test("device filters match exact values, grouped options and skip one key", () => {
  const match = (device, filters, skip) => rules.deviceFieldsMatch(device, filters, skip);
  assert.equal(match(cloudMs, {}), true);
  assert.equal(match(cloudMs, { devTag: ["core"] }), true);
  assert.equal(match(cloudMs, { devTag: ["cor"] }), false);
  assert.equal(match(deviceCatalyst, { rawFirmware: ["ios-xe"] }), true);
  assert.equal(match(deviceCatalyst, { rawFirmware: ["ios-xe-26-01-2"] }), false);
  assert.equal(match(cloudMs, { releaseType: ["beta", "candidate"] }), false);
  assert.equal(match(deviceCatalyst, { releaseType: [rules.NOT_APPLICABLE] }), true);
  assert.equal(match(lagging, { compliance: ["noncompliant"] }), true);
  assert.equal(match(deviceCatalyst, { compliance: ["noncompliant"] }), false);
  assert.equal(match(deviceCatalyst, { catalyst: ["catalyst"] }), true);
  assert.equal(match(cloudMs, { catalyst: ["catalyst"] }), false);
  assert.equal(match(cloudMs, { eox: ["none"] }), true);
  assert.equal(match(deviceCatalyst, { eox: ["any"] }), true);
  assert.equal(match(deviceCatalyst, { eox: ["endOfSale"] }), true);
  assert.equal(match(cloudMs, { severity: ["warning"] }, "severity"), true);
  assert.equal(match(cloudMs, { model: "MS130" }), false);
});
