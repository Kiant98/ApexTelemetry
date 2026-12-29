# Apex Telemetry v1.6.0

## v1.6.0 Stable · 2026-12-29

- **AI priorities**　Compare assigned and target factories, active and requested divisions by role, templates, and air and naval demand. Inspect candidate designs, plans and conditions in base-game or mod scripts. A candidate does not establish that the AI selected it.
- **War and country comparisons**　Group countries by side, faction, major status or TAG initial. Legends identify subjects and metrics. Hover for the contributing countries on each date, raw values and normalized scores.
- **Charts and candlesticks**　Press Ctrl+K for daily through yearly OHLC periods and moving averages. Label visible extremes, zoom with Ctrl+wheel, customize line styles and double-click for independent snapshots.
- **Equipment counts**　Stockpiles, deployed and required equipment use whole units. Net balance uses the three displayed counts. Hover for signed raw readings. Unit allocations reconcile with model totals. Rates, averages and estimated daily output retain decimals.
- **Workspaces and integrations**　Rename workspaces and runs, browse grouped selectors and query nine new AI tables over HTTP or MCP. Observer adds nine strategy values and seven attitude weights for a total of 27 bilateral fields.

**Upgrade**　Stop recording, exit the desktop app and install in the same folder to keep workspaces, runs and saves. For GitHub installations, select Observer in Setup or update it in the collection settings. Workshop users should enable only the Workshop mod and reinstall the bundled desktop app once the Workshop update is available. Restart the game after updating the probe. Older logs still work but cannot supply the 16 new fields retroactively.

## v1.5.4 stable release · 2026-12-29 · Changes since v1.5.3

- **Workspace means**　Compare daily or monthly mean curves across workspaces. Each valid run has equal weight. Hover to see values and run counts. Compare A and B, filter shared dates or months and plot differences from a baseline. Summary bars show period means, mean final values or mean changes.
- **AI connections**　Remember API startup preferences and fixed ports. Running MCP clients reconnect when the desktop app reopens in the same folder. HTTP clients reappear on the next authenticated request. Closing the app completely pauses access.
- **Exports**　Game months such as 1936.10 retain their trailing zero in exported tables.
- **Division equipment fill**　Inspect national, unit type, template and division coverage. Track changes, export results or query the local API. Probe values use national equipment categories. Save estimates use local unit definitions for each division and appear separately.

The v1.5.3 probe remains compatible. Existing workspaces and runs are preserved.

## Closing the window

When closing the window, choose **Exit the app** or **Run in background**. Select **Remember my choice** to skip the prompt. Change this under **File → When closing the window**. Active recording and the local API keep running in the background. Click the tray icon to restore the window. Before upgrading, use **File → Exit**, Ctrl+Q or the tray menu’s **Exit** command.

## Installation

Choose one of the two installation methods below.

**Option 1 · Steam Workshop**

1. [Subscribe to this mod](https://steamcommunity.com/sharedfiles/filedetails/?id=3862929253). Once the download finishes, open `steamapps/workshop/content/394360/3862929253/` in your Steam library.
2. Extract `ApexTelemetry-Desktop-Windows-x64.zip` and run the `.exe` installer inside. Choose a location outside the Workshop folder.
3. Enable **Apex Telemetry - Workshop** in the game launcher. The subscription includes the probe.

**Option 2 · GitHub**

Visit the [Apex Telemetry open-source project](https://github.com/Kiant98/ApexTelemetry) and follow its instructions to download the installer from [the latest stable release](https://github.com/Kiant98/ApexTelemetry/releases/latest). Select **Observer** during setup, then enable **Apex Telemetry - Observer** in the launcher. **No Workshop subscription is required.**

## Using v1.5.4

Start recording before launching the game. Allow at least one game week for data. Regular weekly snapshots were verified without `-debug` on 1.20.2.1. Debug mode provides additional logs.

After recording stops, use File or Delete to remove a run or workspace. Check the run number, especially in Follow latest mode. Confirmation permanently removes records and their local archive folders, including reports and exports. Original game saves are preserved. Deleting the last workspace creates a blank baseline. Existing runs keep their numbers. New runs reuse the lowest available number. After deleting runs 4 and 5, the next run is 4. Follow latest uses creation order. Only retained runs count toward the limit.

Add the MCP configuration to each client separately. AI access shows simultaneous sessions, last activity and call counts, refreshed every three seconds or on demand. Heartbeats are sent every 20 seconds. MCP sessions expire after 75 seconds of inactivity. HTTP entries show successful calls within five minutes. Client names are self-reported. The local Observer installation instructions below apply to the standalone distribution.


**Kiant · GPL-3.0-only · Windows x64 · Hearts of Iron IV 1.20.x**

A local desktop application for single-player observers and mod developers. Archive playthroughs, compare countries and factions, and investigate shifts in industry, equipment, manpower and deployed forces. Each workspace holds up to 20 runs.

[Full feature guide in Chinese](Apex%20Telemetry%20v1.6.0%20完整功能介绍.md) · [GitHub Releases](https://github.com/Kiant98/ApexTelemetry/releases)

## Changes

- Switch between English and Simplified Chinese from the toolbar or View menu. Both languages share the same data. Original save content, names, paths and API keys remain unchanged.
- Compact branding, four menus, keyboard shortcuts, revised in-game terms and an open-source notice.
- Choose a writable application directory, detect the HOI4 user mod directory and optionally install Observer. New installations use weekly sampling. Existing probe schedules and targets are preserved.
- Help now includes process CPU, working set, log sizes and manual GitHub release checks. The default release source is [Kiant98/ApexTelemetry](https://github.com/Kiant98/ApexTelemetry/releases/latest).
- Reduced temporary allocations when opening uncompressed saves. In one local benchmark using three 44–70 MiB saves, peak process working set fell from 788.4 to 365.9 MiB. Replaying 16 MiB of existing logs took 0.85 seconds. This was a desktop test with HOI4 closed. Game speed and FPS effects remain unmeasured.

## Upgrade

Exit the application and point setup at the existing installation directory. Your data and workspaces stay in place. Use a separate folder for a new installation. Select the user mod directory and enable Observer in a single-player launcher playset. Restart HOI4. The optional Event Log mod is separate and conflicts with edits to the same event files.

## Known limitations

Archive detail is sampled at save time. Air wing capacity and war sides can be estimates. Casualty counters cover all fronts. The installer is unsigned. Online updates require an actual GitHub Release with a matching installer asset and digest. See UserGuide.md and NOTICE.md.
