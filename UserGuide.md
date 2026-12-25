# Apex Telemetry v1.5.1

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

## Using v1.5.1

Start recording before launching the game. Allow at least one game week for data. Regular weekly snapshots were verified without `-debug` on 1.20.2.1. Debug mode provides additional logs.

After recording stops, use File or Delete to remove a run or workspace. Check the run number, especially in Follow latest mode. Confirmation permanently removes records and their local archive folders, including reports and exports. Original game saves are preserved. Deleting the last workspace creates a blank baseline. IDs stay stable and the limit counts retained runs.

Add the MCP configuration to each client separately. AI access shows simultaneous sessions, last activity and call counts, refreshed every three seconds or on demand. Heartbeats are sent every 20 seconds. MCP sessions expire after 75 seconds of inactivity. HTTP entries show successful calls within five minutes. Client names are self-reported. The local Observer installation instructions below apply to the standalone distribution.


[Full feature guide in Chinese](Apex%20Telemetry%20v1.5.1%20完整功能介绍.md) · [GitHub Releases](https://github.com/Kiant98/ApexTelemetry/releases)

## First run

Use the English setup option, run English.cmd, or press Ctrl+Shift+L in Apex Telemetry. Choose Edit → Find paths to check the Steam installation and HOI4 user folders. The installer places the optional Observer in the user mod folder. Enable it in your single-player test playset and restart HOI4.

Use File → New workspace for a baseline or variant. Labels do not activate mods. Click Start run before starting a campaign. Enable automatic run splitting for new games or reloads. Disable it if you want a reload to continue the same run. End run after all saves have finished writing.

## Explore

Use Ctrl+F to find a country by name or tag. Select Columns to add and reorder metrics. Events only means a log entry exists without a usable snapshot. Missing values are dashes. A k represents 1,000.

- Overview and Trends and correlations use snapshots. Select multiple metrics, choose a date range or drag along the date axis. Inspect daily values, correlations and summary statistics. Use Axes to adjust scale or tick intervals and Copy to copy a chart.
- Equipment shows the signed stockpile and net balance. Balance equals stockpile plus deployed minus required. Select a specific model in the hierarchy to see archive history.
- Army, Navy, Air force and Construction show template composition, crew, deployed aircraft, models, production lines and building levels. Manpower separates national totals from archived state estimates. Doctrines and MIO show research progress and industrial organizations.
- All countries supports Ctrl and Shift selection. Wars groups observations by declaration and national war interval. Compare countries, sides or factions. Ratios are averaged and quantities summed. Casualty changes exclude counter resets.
- Save analysis opens local saves and archived campaigns. Archive detail is designed for HOI4 1.20 binary saves. Select a date or follow the newest archive. History can take time on first scan.
- Analysis compares runs and workspaces. Use consistent observation windows and check sample counts before comparing endpoints. Export supports CSV reports.
- Event options require the separate Event Log mod. Generate it locally only for compatible single-player tests. Never redistribute generated copies of game files.

## Menus and data

File opens your workspace and export commands. Edit provides paths, Observer settings and local AI API access. View changes theme, language and page. Help provides process measurements, license, version and release checks. Use F5 to refresh.

The read-only API binds to loopback. Use the AI API dialog to copy MCP settings or a bearer token. Do not share tokens or databases. The API schema is available at /openapi.json. Metric IDs are language independent.

Updates are optional. Help → Check for updates uses Kiant98/ApexTelemetry by default. Existing repository preferences are preserved. The updater checks the latest stable release, asks before downloading and verifies its SHA-256 digest. Choose the existing application directory when upgrading. See ReleaseNotes.md for limitations.
