# Apex Telemetry v1.5.4

## Closing the window

When closing the window, choose **Exit the app** or **Run in background**. Select **Remember my choice** to skip the prompt. Change this under **File → When closing the window**. Active recording and the local API keep running in the background. Click the tray icon to restore the window. Before upgrading, use **File → Exit**, Ctrl+Q or the tray menu’s **Exit** command.

## Customize tabs

Click **Tabs** on the right of the country detail tabs or choose **View → Customize tabs**. Select at least one tab and click **Apply**. Choose **Show all → Apply** to restore all tabs. The dropdown and View menu follow your selection across restarts, languages and workspaces. Hiding tabs does not affect collection. If you hide Trends and correlations, double-clicking a metric opens its chart in a separate window.

## Automatically archive game logs

**Automatically archive game logs (*.log)** is enabled by default when starting a test. It copies new bytes from top-level log files in the game log directory, including game.log, ai.log and error.log. It works without the probe. Turning it off leaves telemetry parsing and autosave capture enabled.

Select a run and choose **File → Open run logs**. The status line shows the file count and size. Copies use the original filenames and numbered segments such as game.002.log after detected rewrites. Logs without launch markers are assigned to the run active when read.

Background recording continues to archive logs. Fully exiting pauses capture. Restarting resumes from saved positions if the data still exists. Logs overwritten between reads cannot be recovered. Low disk space pauses copying with a warning. Check for personal information before sharing logs. Removing a run deletes its copies and leaves game originals intact.

## Division equipment fill

In Army, use the summary card or select **Division equipment fill** in Trends. The probe divides issued equipment capped at each recorded category’s requirement by total required pieces. Stockpiles do not count. The save estimate uses local unit definitions and caps equipment separately per division and type. Mods can alter requirements. A dash means insufficient data. The two sources have separate trend lines.

Double-click a template’s estimated fill to chart it. For older archives, open **By type** and load a period. Export the chart data to get percentages by date and source.

## Compare types, templates and models

Select a country and a save. Open **By type** on the army, navy or air force page. Check several types or expand a type to select individual templates or models. Search by name or ID and click **Matches** to select only the matching entries.

- Army groups templates by the most numerous line battalion type, favoring armor in ties. Double-click issued equipment to track that model across the selected templates. Strength uses total actual personnel divided by total required personnel.
- Navy uses the deployed class when available and otherwise infers it from hulls and modules. Each line with assigned dockyards or existing progress counts as one project underway, possibly a refit. Other lines are queued. Subsequent orders are excluded.
- Air force totals include deployed aircraft and stock. A mixed wing counts once in the selection total.

Load a period to chart the selection total or separate lines by type, template or model. Blank dates use all archives in the run. The summary still refers to the selected save. External saves are analyzed individually.

## Workspace means

In **Compare experiments**, choose **Select groups** or check runs individually. Select your data source, country, dates and metrics, then generate the analysis and open **Workspace means**. The period mean averages each run’s valid daily values first. Every valid run then has equal weight. Runs with daily values [10, 20, 30] and [100] yield a workspace mean of 60.

**Mean curves** opens by default. Each workspace has its own color. Solid lines show A and dashed lines show B. Hover to compare values and valid run counts for the same game date. **Daily** averages runs with observations on that day. **Monthly** averages the selected days within each run first, then gives each run equal weight within the month. **Shared months only** requires each run to have a value in the same month, even if sampling days differ.

Switch to **Summary bars** for period means, mean final values or mean net changes. A change requires at least two dates. **Shared dates only** retains dates present in every selected run separately for A and B. Missing values do not count as zero. Choose a baseline to chart differences or relative changes. Relative change divides the difference by the absolute baseline mean and multiplies by 100. A zero or missing baseline leaves relative change blank. Export the table or use full JSON for the settings and rows in `workspace_means`.

In **Compare experiments**, choose A and B and regenerate the analysis. Display both metrics or isolate either one. Trend lines use solid strokes for A and dashes for B. **Scale 0–100** scales each line independently and puts constants at 50. Tables retain original values. Only scatter points and correlations require same-day pairs.

## Select and copy table data

Right-click the grid or its Copy button to export the visible table or selected cells with headers to Excel (.xlsx), CSV, TSV or JSON. The export keeps the visible column order and sorting. Unselected cells within separate selections remain blank.

Click a cell or drag to select a rectangle. Hold **Ctrl** to add separate selections or **Shift** to extend the selection. Click a row number to select the entire row.

- **Ctrl+C** copies selected cells. **Ctrl+Alt+C** includes the column headers.
- Right-click a cell or the **Copy** button to copy the selection, selected rows, selected columns or the entire visible table.
- Click **Copy** in the top left to copy the visible table with headers. Hidden rows and columns are excluded. Pasting uses display order and leaves unselected intersections blank.

## Construction, production and chart insights

- **Construction** shows civilian factories, military factories and dockyards together. Select one type to focus its chart. The table counts controlled states in the save. Charts show national probe samples, which may cover a different time or scope. Choosing a historical archive limits samples to that date.
- **Province buildings** includes empty provinces. State factories remain in the state breakdown. Province membership uses the local map, which can differ from a modded map.
- **Construction queue** shows assignments, progress and estimated time left. **Rates and bonuses** breaks down daily IC by building type and factory. An idle type has no observed rate. Identified technology effects can already be part of the sampled national modifiers.
- **Production** groups lines by model and category. Select a row and use **History → Load period** for archived daily IC, factory counts and progress. Estimated units per day assume continuous production at the current cost. Efficiency and the national cap are estimates. Military factory efficiency does not apply to dockyards.
- **Relationships** pairs original values by date. Overlays scale each series to 0–100 for display. Correlations require at least three matched dates and variation in both series. Daily output uses elapsed days and counter differences, skipping resets.
- **Insights** runs locally. It measures changes, peaks and correlations. Archived daily IC can be broken down by factory count and rate per factory. For an identified country and run, it checks events in the interval and samples up to 14 days before each endpoint. These clues suggest possible causes. An external save preview stays separate from the current run.

## Installation

In the installed or portable app, choose **File → Create desktop shortcut** to add **Apex Telemetry** to your Windows desktop. If you move the app folder, run the command again and confirm replacement of the old shortcut.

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

Under **Edit → AI API**, leave **Start the API automatically after a restart or update** checked. Choose **Run in background** to keep access uninterrupted. Exiting pauses the API. After a restart or an update in the same folder, running MCP clients reconnect automatically. HTTP clients reappear on their next successful request. Stopping the API manually also disables automatic startup. The application remembers the last working fixed port. Reload an older MCP adapter once in your AI client to enable fast reconnection.


[Full feature guide in Chinese](Apex%20Telemetry%20v1.5.4%20完整功能介绍.md) · [GitHub Releases](https://github.com/Kiant98/ApexTelemetry/releases)

## First run

Use the English setup option, run English.cmd, or press Ctrl+Shift+L in Apex Telemetry. Choose Edit → Find paths to check the Steam installation and HOI4 user folders. The installer places the optional Observer in the user mod folder. Enable it in your single-player test playset and restart HOI4.

Use File → New workspace for a baseline or variant. Labels do not activate mods. Click Start run before starting a campaign. Enable automatic run splitting for new games or reloads. Disable it if you want a reload to continue the same run. End run after all saves have finished writing.

## Explore

Use Ctrl+F to find a country by name or tag. Select Columns to add and reorder metrics. Events only means a log entry exists without a usable snapshot. Missing values are dashes. A k represents 1,000.

- Overview and Trends and correlations use snapshots. Select multiple metrics, choose a date range or drag along the date axis. Inspect daily values, correlations and summary statistics. Use Axes to adjust scale or tick intervals and Copy to copy a chart.
- Equipment shows the signed stockpile and net balance. Balance equals stockpile plus deployed minus required. Select a specific model in the hierarchy to see archive history.
- Army, Navy, Air force, Production and Construction show template composition, crew, deployed aircraft, models, production lines and building levels. Manpower separates national totals from archived state estimates. Doctrines and MIO show research progress and industrial organizations.
- All countries supports Ctrl and Shift selection. Wars groups observations by declaration and national war interval. Compare countries, sides or factions. Ratios are averaged and quantities summed. Casualty changes exclude counter resets.
- Save analysis opens local saves and archived campaigns. Archive detail is designed for HOI4 1.20 binary saves. Select a date or follow the newest archive. History can take time on first scan.
- Analysis compares runs and workspaces. Use consistent observation windows and check sample counts before comparing endpoints. Export tables as Excel, CSV, TSV or JSON.
- Event options require the separate Event Log mod. Generate it locally only for compatible single-player tests. Never redistribute generated copies of game files.

## Menus and data

File opens your workspace and export commands. Edit provides paths, Observer settings and local AI API access. View changes theme, language and page. Help provides process measurements, license, version and release checks. Use F5 to refresh.

The read-only API binds to loopback. Use the AI API dialog to copy MCP settings or a bearer token. Do not share tokens or databases. The API schema is available at /openapi.json. Metric IDs are language independent.

Updates are optional. Help → Check for updates uses Kiant98/ApexTelemetry by default. Existing repository preferences are preserved. The updater checks the latest stable release, asks before downloading and verifies its SHA-256 digest. Choose the existing application directory when upgrading. See ReleaseNotes.md for limitations.
