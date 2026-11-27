# Meraki Firmware Control Center

> **Vibe coded. For testing and demo use only, in a demo environment. Not for production. No liability.** See [Important notice](#important-notice).

A local web dashboard for firmware across one or more Meraki organizations. It loads inventory, firmware, upgrade schedules, compliance and end-of-life data from the Meraki Dashboard API and shows them as filterable charts and drill-down tables, with CSV export for every view.

The app runs on your machine only. The server binds the loopback address `127.0.0.1` and is never reachable from other hosts.

## Important notice

This is a **vibe coded** project. It was written with AI coding assistance, has not had an independent security audit, and is provided **for testing and demonstration purposes only**.

- **Use it only in a demo or test environment.** Do **not** use it in production, and do not point it at production organizations you depend on.
- Provided **"as is"**, without warranty of any kind, as stated in the [MIT License](LICENSE). It is not supported.
- **No liability.** The author and contributors are not liable for any damage, data loss, service disruption, or other consequences of using or misusing this project, whoever wrote the code.
- Use the least privilege the app needs, and only with systems you are authorized to access. For this app that is a **read-only Dashboard API key**. A full-access key is needed only if you start the app with --allow-writes to cancel upgrades.
- Test it in your own environment and check it against your own requirements and security policies before any wider use.
## What it shows

- **Overview:** visual dashboard tiles organized into distinct topic sections:
  - **Health & release posture:** firmware health severity (OK, Warning, Critical, Not assessed) and release train distribution (stable, candidate, beta, legacy).
  - **Inventory & device status:** breakdown by device type, real-time availability (online, alerting, offline, dormant), and Configuration source (Cloud vs Device).
  - **Product firmware & configured targets:** running version spread by product and dedicated network target firmware rings for each product family (Security appliance, Switch, Wireless, Camera, Cellular gateway, Sensor).
  - **Switch platforms:** Meraki MS vs Catalyst platform classification.
  - **Firmware field messages:** the raw `firmware` field of every device, matched as whole strings: a version identifier, the message `Not running configured version`, the message `Firmware locked. Please contact support.`, or not reported. Filter with **Firmware field message**; filter by any exact value with **Firmware field (raw)**.
  - **Configuration source Device:** its own pie of the raw `firmware` field for each monitored switch (for example `ios-xe-26-01-2`, `ios-xe`, or Not reported).
  - **Organizations compared:** multi-organization health comparison when multiple orgs are loaded.

### Configuration source Cloud vs Device

- **Cloud (`device mode: managed`):** running version, configured target, release type and compliance come from the network firmware catalog and are compared as before.
- **Device (`device mode: monitored`):** Dashboard does not manage the firmware. The switch is classified as Catalyst · Device from that exact detail alone, with no catalog lookup. It has no configured version, release type or compliance verdict, so it is excluded from the configured-firmware rings, the version spread, the release-type pie and the "Not on configured version" counts. Its release type filter value is **Not applicable (Device)** and its severity is **Not assessed**.
- The API does not say who reported the `firmware` field, so it is labelled "Firmware field (raw)" for every device and never as device-reported. It is shown in the tables, drawer and CSV for all devices.
- The `firmware` field is displayed verbatim. It is never normalized, split or partially matched to a catalog version, so a value like `ios-xe` is shown as `ios-xe`, not as a release. `Monitoring version` is a monitoring protocol value, not software.
- Configured-firmware rings count each device once under its network's configured version. Networks with no device add nothing.

### Other tabs

- **Inventory:** organization, network and device tree, or a flat device table. Click a device for its detail drawer, including uptime (loaded on demand).
- **Firmware by network:** per network and product, the current version, the configured target, the latest stable available, and the next and last upgrade.
- **Upgrades:** scheduled upgrades with time (shown as the network's local time, as Dashboard lists it, with no time zone label), target version the admin who scheduled them and anyone who later moved the date or time (from the change log); staged upgrades; and recent upgrades (90 days) with per-device outcomes.
- **Not on configured version:** devices not running the configured version, with a cause: restricted (the firmware field is the locked message), failed upgrade, pending, offline or dormant, skipped, canceled, or unknown. Unknown covers a switch that cannot be placed on the switch or Catalyst catalog, an empty firmware field, and a mismatch that none of the other causes explains.
- **End of life:** end-of-sale and end-of-support dates by model.

Severity:

| Severity | Rule |
|----------|------|
| Critical | The last upgrade status is failed |
| Warning | Firmware field is `Firmware locked. Please contact support.`, or `Not running configured version`, or the running release type is beta or candidate |
| Not assessed | Nothing to compare: Configuration source Device (Dashboard sets no firmware target), or Dashboard returned an empty firmware field |
| OK | None of the above. End of sale and end of support do not change severity; they are shown under Lifecycle. How many stable versions sit behind the running one is shown as a count and does not change severity. |

Filters apply to every tab: organization, network, network tag, **network firmware data** (see below), device tag, device type, model, running version, configured version, release type, severity, device status, configured version state, switch platform (Meraki MS vs Catalyst, from the network firmware catalog, not from the model string), **Configuration source** (Device = Dashboard `device mode` monitored, Cloud = managed), firmware field (raw), firmware field message, lifecycle, and free-text search. Dormant devices are a value of the **Device status** filter, like online, alerting and offline. The only toggle left ignores networks with no devices. Models, firmware versions and device modes are matched exactly. If Dashboard does not make a switch vs Catalyst assignment unique, the device is left unclassified instead of guessed.

### Partial data

The firmware catalog and staged upgrades are read per network. When one of those reads fails (for example a 403, a rate limit that outlasts the retries, or a server error), the rest of the organization still loads and the gap is shown instead of hidden:

- A warning banner under the filters names the organization and the networks whose firmware catalog or staged upgrades could not be read.
- The network row in the inventory tree shows **firmware data missing** or **staged data missing**, and the device drawer says when its network's catalog could not be read.
- The **Network firmware data** filter selects networks by read status: firmware data read, firmware catalog could not be read, staged upgrades could not be read, skipped (no devices), or no firmware products.
- Switches in a network whose catalog could not be read are not guessed as MS or Catalyst and have no configured version. A failed staged read is never shown as "nothing staged". Dashboard's 400 or 404 answer for a network with nothing staged is treated as nothing staged, not as a failure.

**Clear cache and reload** tries the failed reads again.

## Requirements

- Python 3.11 or newer.
- Git, or a ZIP download of this folder.
- Outbound HTTPS to `api.meraki.com`.
- A Meraki Dashboard API key with access to the organizations you want to see. Read-only is enough for everything except canceling upgrades.

## Installation

Clone or extract the project, then open a terminal in the project folder.

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS / Linux:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

Activating the virtual environment is optional. Every command in this README calls the `.venv` interpreter directly.

## Configuration

The app reads the API key from the `MERAKI_API` environment variable.

Windows, current session only (the key is not written to history):

```powershell
$env:MERAKI_API = [System.Net.NetworkCredential]::new('', (Read-Host 'Meraki API key' -AsSecureString)).Password
[bool]$env:MERAKI_API
```

Windows, permanent: open **Edit environment variables for your account**, add a user variable named `MERAKI_API`, then restart the terminal or IDE so new programs see it.

macOS / Linux, current session only:

```bash
read -rs MERAKI_API && export MERAKI_API
[ -n "$MERAKI_API" ] && echo set
```

macOS / Linux, permanent: add `export MERAKI_API=...` to your shell profile (for example `~/.zshrc`). This stores the key in plain text in that file.

**No variable set?** The page asks for a key. A pasted key lives only in the server's memory: it is never written to disk, logs or the browser, and it is dropped when you click **Forget pasted key** or stop the server.

## Launch

Windows:

```powershell
.\.venv\Scripts\python.exe server.py
```

macOS / Linux:

```bash
./.venv/bin/python server.py
```

Expected output:

```text
INFO Read-only mode. Start with --allow-writes to enable canceling upgrades.
Press Ctrl+C to stop.
INFO Firmware Control Center at http://127.0.0.1:8765/
```

If a port is busy, the server moves to the next one in the band and says so. The browser opens on the address that actually bound. Press **Ctrl+C** to stop.

## Command-line options

| Option | Meaning |
|--------|---------|
| `--port N` | Port to try first, from 1024 to 65535. The default band is 8765 to 8814. A port inside the band still walks the rest of the band if busy; a port outside the band is tried alone. |
| `--no-browser` | Do not open the browser after the server binds. |
| `--allow-writes` | Enable canceling scheduled and staged upgrades. Needs a full-access key. |
| `--debug` | Log each HTTP request at debug level. |

Exit codes: `0` normal stop, `1` could not bind (all ports busy or another socket error), `2` invalid `--port` value.

## Using the application

1. If no key is set, paste one in the **API key** card.
2. In **Organizations**, tick one or more organizations (up to 50) and click **Load selected**. **Skip empty networks when loading firmware** (on by default) does not call firmware APIs for networks with no devices. Use **Load firmware for empty networks** later if you want those catalogs. The progress line names the current step; the bar is a simple loading animation.
3. Use the filters and toggles. Each filter is a dropdown that lists only values still available under the other selections; you can pick more than one. Click a chart slice to add or remove that value; click a chip to drop it. **Configuration source** is the Dashboard `device mode` detail: pick **Device** for monitored devices or **Cloud** for managed devices. **Ignore networks with no devices** only hides empty networks on the page; it does not change what was loaded.
4. **View as admin**: pick an admin's email to show only the networks that admin can access. This is a display filter only, not access control.
5. Open the tabs, expand tree nodes and click rows for the detail drawer.
6. **Export CSV** on each table and chart exports exactly what the current filters show.
7. Data is cached for up to 10 minutes per organization. **Clear cache and reload** fetches the selected organizations again; **Clear all cache** drops everything.

### Future work: Cloud Monitoring switch targets (beta)

Not implemented yet. The Dashboard beta endpoint `GET /organizations/{organizationId}/switch/devices/software/versions/targets/byDevice` (`getOrganizationSwitchDevicesSoftwareVersionsTargetsByDevice`) lists destination software versions for Cloud Monitoring for Catalyst switches. It is not in the installed Meraki SDK (4.7.0) and is not read by the app. When it is added, mark it **beta** everywhere it appears, and note that it does not say whether a switch can schedule an update.

### Who scheduled an upgrade

The firmware endpoints do not return the admin. The configuration change log does, and the app reads it with exact matches only:

- **Scheduled by:** the latest change log entry on the network with page "Firmware Upgrades", label "Scheduled firmware upgrade", and a new value of `<firmware id> at <date time>` whose firmware id equals the upgrade's target firmware id exactly (for example `wired-26-2-5`). A cancel is logged without " at " and is not a match.
- **Rescheduled by:** later entries on the same network with page "General" and the product's firmware label, with an old and a new value (the date or the time that was moved). The drawer lists every edit. The labels seen in the change log so far are "Security appliance firmware", "Camera firmware" and "Cellular gateway firmware"; other products show no edits rather than a guess.
- **API call:** when no scheduling entry exists but the change log has `PUT /api/v1/networks/<id>/firmwareUpgrades` on that network, the admin is shown with an **API call** badge. That entry does not record the product or version.
- **Not in change log:** nothing matched, for example because the upgrade was scheduled before the change log window.

### Canceling upgrades (optional)

Start with `--allow-writes` and a full-access key. Each Cancel button then:

1. Re-reads the network and confirms the upgrade is still pending.
2. Asks you to type the exact network name.
3. Cancels, re-reads to verify, writes an `AUDIT` line to the log, and clears the cache for that network.

A scheduled upgrade is canceled by setting the next upgrade's target back to the current version. A staged upgrade is canceled by rolling back its pending stages. These methods are inferred from the API behavior rather than documented as "cancel", so **verify them on a lab network first**.

## Dashboard API calls

The app talks only to the Meraki Dashboard API (`https://api.meraki.com/api/v1`), through the official `meraki` Python SDK 4.7. Calls are made one at a time. List calls use `total_pages="all"`, so every page is read. The SDK retries up to 5 times and waits when it is rate limited (429). Results are cached for 10 minutes per organization. The requests carry the caller tag `FirmwareControlCenter/1.0 SandroNardi`. The app calls no other endpoints and sends nothing to any other service.

### Read calls (all `GET`)

Run for every organization you load:

| SDK method | Endpoint | Parameters | Purpose |
|------------|----------|------------|---------|
| `getOrganizations` | `/organizations` | | Lists the organizations the key can see (id, name, API enabled, region) for the **Organizations** card, and resolves the ones you tick when you load. Cached once for all organizations. |
| `getOrganizationNetworks` | `/organizations/{organizationId}/networks` | | Network names, tags, time zone and product types. Decides which networks get the per-network firmware reads. **Required:** the load fails without it. |
| `getOrganizationDevices` | `/organizations/{organizationId}/devices` | `perPage=1000` | The device inventory: model, serial, MAC, IP, network, tags, product type, the raw `firmware` field and the `device mode` detail (Configuration source). **Required:** the load fails without it. |
| `getOrganizationDevicesAvailabilities` | `/organizations/{organizationId}/devices/availabilities` | `perPage=1000` | Device status: online, alerting, offline or dormant. Also reused for uptime. |
| `getOrganizationInventoryDevices` | `/organizations/{organizationId}/inventory/devices` | `perPage=1000`, `usedState=used` | Claim date and the end-of-sale and end-of-support dates (Lifecycle). |
| `getOrganizationFirmwareUpgrades` | `/organizations/{organizationId}/firmware/upgrades` | `perPage=1000` | Upgrade history: the **Recent upgrades** table (90 days) and its start and from/to versions. |
| `getOrganizationFirmwareUpgradesByDevice` | `/organizations/{organizationId}/firmware/upgrades/byDevice` | `perPage=1000` | Per-device upgrade outcomes (failed, skipped, completed). Used for the failed-upgrade and skipped-upgrade causes, device upgrade history and the device outcomes column. |
| `getOrganizationAdmins` | `/organizations/{organizationId}/admins` | | Administrators and the networks each can access, for **View as admin**. |
| `getOrganizationConfigurationChanges` | `/organizations/{organizationId}/configurationChanges` | `t0` = 180 days ago, `perPage=5000` | The change log, used for **Scheduled by** and **Rescheduled by** (see [Who scheduled an upgrade](#who-scheduled-an-upgrade)). The whole window is read, and the app keeps only entries whose page or label contains "firmware". |

Run once per network (see the counts below):

| SDK method | Endpoint | Purpose |
|------------|----------|---------|
| `getNetworkFirmwareUpgrades` | `/networks/{networkId}/firmwareUpgrades` | The network's firmware catalog per product: current (configured) version, available versions and release types, the next scheduled upgrade, the last upgrade. This is where the configured version, release type and **Scheduled upgrades** come from. Skipped for networks that only have Systems Manager. |
| `getNetworkFirmwareUpgradesStagedEvents` | `/networks/{networkId}/firmwareUpgrades/staged/events` | Staged upgrades and their stages. Only for networks with a switch or wireless product. A 400 or 404 answer means nothing is staged; any other error is reported as missing data (see [Partial data](#partial-data)). |

On demand:

| SDK method | Endpoint | Parameters | Purpose |
|------------|----------|------------|---------|
| `getOrganizationDevicesAvailabilitiesChangeHistory` | `/organizations/{organizationId}/devices/availabilities/changeHistory` | `timespan` = 31 days minus 5 minutes, `perPage=1000` | **Online since** and **Availability % (31 days)**. Called only when you click **Load uptime for this organization**. It also reuses the availabilities above. |

How many calls a load makes: `getOrganizations` once, then per organization 8 organization-wide reads (networks, devices, availabilities, inventory, upgrade history, per-device upgrades, admins, change log), plus one firmware read for each network with a firmware product and one staged read for each network with a switch or wireless product. With **Skip empty networks when loading firmware** on (the default), networks with no devices get no firmware or staged read until you click **Load firmware for empty networks**. The optional organization-wide reads can fail without stopping the load (for example, no license or a read-only scope); the page lists them under **Data not available**.

### Write calls (only with `--allow-writes`)

Without `--allow-writes` the app never sends a `PUT`, `POST` or `DELETE`. With it, each **Cancel** button makes the calls below. The two writes (PUT and POST) happen only after you type the exact network name; the reads happen when you click Cancel, again on confirm, and once more afterwards to verify.

| SDK method | Endpoint | Purpose |
|------------|----------|---------|
| `getNetwork` (read) | `/networks/{networkId}` | Step 1, when you click Cancel: confirms the network belongs to the organization and reads its name for the confirmation. |
| `getNetworkFirmwareUpgrades` or `getNetworkFirmwareUpgradesStagedEvents` (read) | as above | Confirms the upgrade is still pending, and afterwards verifies it is gone. |
| `updateNetworkFirmwareUpgrades` (`PUT`) | `/networks/{networkId}/firmwareUpgrades` | Cancels a **scheduled** upgrade by setting that product's next-upgrade target back to the current version id. |
| `rollbacksNetworkFirmwareUpgradesStagedEvents` (`POST`) | `/networks/{networkId}/firmwareUpgrades/staged/events/rollbacks` | Cancels the pending stages of a **staged** upgrade, with the reason category "other" and the comment "Pending stages canceled from Firmware Control Center". Stages already started or completed are kept. |

Each write is recorded as an `AUDIT` line in the log. See [Canceling upgrades](#canceling-upgrades-optional).
## Logging

The log file is `application.log` in the folder you launch from, at INFO level (`--debug` for more). Any 40-character hexadecimal string, such as an API key, is replaced before a line is written to the file or terminal. The file is gitignored.

## Troubleshooting

- **The page asks for a key although you set `MERAKI_API`:** restart the terminal or IDE so it picks up the new user variable, then check with `[bool]$env:MERAKI_API` or `[ -n "$MERAKI_API" ] && echo set`.
- **All ports busy:** start with `--port 8900` (or any free port).
- **401 or 403:** the key is wrong or lacks access to that organization. A 403 on cancel means the key is read-only.
- **429:** the API rate limit was hit; the SDK waits and retries automatically, so large organizations just load more slowly.
- **Proxy or TLS errors:** set `HTTPS_PROXY` for your network, and check that `api.meraki.com` is reachable.
- **Some data shows as unavailable:** some endpoints need licensing or features the organization does not have; the page lists them in the unavailable card and the rest still loads. Per-network gaps appear in the partial-data banner (see [Partial data](#partial-data)).
- **Windows `py` not found:** use `python -m venv .venv` instead, or install Python from python.org with the launcher option.

## Running tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

macOS / Linux: use `./.venv/bin/python` in the same commands. Tests use a fake Dashboard and never call the real API.

The browser-side rules in `static/rules.js` (mismatch, release type, switch platform, configured rings, filter matching) have their own tests. They need Node.js 21 or newer and no packages:

```powershell
node --test "tests/js/*.test.js"
```

## Security summary

- Binds `127.0.0.1` only. Requests with an unexpected `Host` or `Origin` header are refused, which blocks DNS rebinding and cross-site requests.
- Read-only by default. Writes need the `--allow-writes` flag, a single-use token, the typed network name, and a fresh re-check, and every attempt is audited. Only one module can call write methods, and a test enforces it.
- The API key is never stored on disk, sent to the browser, or logged.
- Strict Content Security Policy; the page renders text only, never HTML from API data.
- CSV cells that start with `=`, `+`, `-` or `@` are prefixed so spreadsheet apps do not run them as formulas.

## License

MIT License. Copyright (c) 2026 Sandro Nardi. See [LICENSE](LICENSE).
