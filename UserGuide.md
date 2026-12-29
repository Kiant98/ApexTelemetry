# Apex Telemetry v1.6.0

## Equipment counts

Individual observations show whole units, rounding halves away from zero. Net balance uses the displayed stockpile plus deployed minus required. Hover over the category table to see the signed reading before rounding, including small negative values shown as zero. Existing logs and databases retain their original precision. Archived unit allocations use the largest remainders to keep totals consistent by model. Averages, rates, manpower in thousands, normalized scores and estimated daily output can still have decimals.

## Inspect AI priorities

Select a country and open the AI tab. Live goals compare target and active divisions. Double-click a bilateral weight for its history. Older probes provide 11 fields. The extended probe adds nine strategy values and seven attitude weights. Missing values stay blank.

Use an archived save to inspect factories assigned versus requested, production by equipment group, construction demand, army role targets and gaps, naval and air demand, actual template roles, battalions, estimated equipment coverage, diplomatic attitudes and saved strategy or plan records. Select an available numeric row for a history across saves. Inferred categories retain their original IDs.

Search **Script candidates** by role or code in the base game or a selected local mod folder. Double-click to inspect conditions and sources. The TAG filter only screens simple rules. Candidates do not establish which triggers passed, which design was chosen or what the engine will do next.

## Reading the charts

**Extrema** labels the highest and lowest visible samples in each series, including candle highs and lows. Coincident values appear once. When space is tight, some labels are omitted. In the multi-country and war pickers, group countries by faction, major status, TAG initial or war side. Group checkboxes affect visible matches. Clearing deselects everyone. Choose chart aggregation separately and recalculate.

Legends identify the subject and metric. Hover over a coalition point for the countries contributing to that metric on that date, the raw value and any scaled score or index. Double-click a chart or press **Ctrl+Enter** to keep a snapshot open while moving or minimizing the source window. Press **Esc** to close the snapshot.

## Candlestick analysis

Click **OHLC** on a populated date chart or focus it and press **Ctrl+K**. The window follows the source chart. Choose a series to inspect. Normalized values, workspace means and differences from a baseline retain the source chart's units. Select raw values first to inspect actual equipment counts.

- Choose day, week, month (default), quarter or year. Seven-day weeks start on 1936.01.01 and continue across 365-day game years. Monthly inputs default to quarters and allow month, quarter or year.
- Open, high, low and close are the first, highest, lowest and last observed values. Change is close minus open. Red indicates an increase, green a decrease, a dash an unchanged value and a hollow circle a single sample. Empty periods stay blank. Extremes between observations are unknown.
- MA5, MA10 and MA20 average the last 5, 10 and 20 consecutive closes. Missing periods restart the calculation. Check sample counts and first and last dates for partial periods.
- Drag across the chart to select complete periods. **Full range** clears the selection. Ctrl + wheel zooms. **Style** adjusts colors and body width. **Insights** summarizes net change, extremes, direction counts and the widest observed range.
- Copy the chart or export the table. The grid also supports selected cells. Switch scatter plots, bars or numeric axes to a date chart to use OHLC.

## Find an item in a long dropdown

- The main **Production** and **Construction** selectors open with category names and counts. Expand **Army equipment → Artillery** to choose daily or cumulative output. Overlay metrics are grouped by topic, such as production bonuses and current industry.
- Search by name, category or metric code. Separate terms with spaces, for example `artillery daily`, or enter `OUT_ARTILLERY`. Matching branches expand and their counts update as you type.
- Use **Find current** to reveal the active item and **Collapse all** to return to the categories. Press ↓ to focus the results, ← / → to collapse or expand, Enter to select and Esc to cancel.
- Long country lists group items by the first letter of the TAG. Save dates are grouped by year and month. Short lists remain directly selectable.

## Customize chart styles

1. Click **Style** in the upper right of a populated chart, or focus the chart and press **Ctrl+Shift+S**. Select a series from the list.
2. Choose straight lines, smooth curves, steps or points only. Adjust the line pattern, width (0.5–12 px), markers, fill and opacity. Click the color button to enter a hex value, pick a preset or use automatic colors. Bar charts offer bar width controls. Scatter plots offer marker shape and size.
3. Check the preview and click **Save**. **Apply to all series** copies the settings to the other series in this chart. **Reset series** restores the selected series only. **Cancel** discards all changes made since opening the dialog.

For example, compare workspace averages with a dashed blue line for vanilla and a solid orange line for the mod. The app remembers styles by page, chart type and series name. Enlarged views, copied charts and PNG exports retain the styling. Smoothing changes how samples are connected and leaves the readings and statistics intact.

## Shortcuts and chart controls

Use **Ctrl + mouse wheel** over a chart to zoom around the pointer. Click the chart to focus it for keyboard commands.

| Control | Action |
|---|---|
| Ctrl+Shift+S | Customize the current chart |
| Ctrl+K | Open candlesticks on date charts |
| Ctrl + plus or minus | Zoom around the center |
| Ctrl+0 or click the zoom percentage | Restore the original axis range |
| Arrow keys or right or middle drag | Pan the zoomed view |
| Double-click or Ctrl+Enter | Toggle an enlarged snapshot. Esc returns to the original chart. |
| Ctrl+C | Copy the current chart view |
| Left drag | Select a visible date range on supported charts |

Zoom preserves custom axes and the analysis range. The enlarged snapshot stays fixed while recording continues. Return to the main window for live data.

In the main window, **F2** renames a run and **Shift+F2** renames the workspace. Use **Ctrl+Shift+E** for experiments and **Ctrl+Shift+I** for the AI API. Press **Ctrl+F1** or choose **Help → Shortcuts and chart controls** for a quick reference.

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

## Using v1.6.0

Start recording before launching the game. Allow at least one game week for data. Regular weekly snapshots were verified without `-debug` on 1.20.2.1. Debug mode provides additional logs.

Choose **Manage → Rename workspace** or **Manage → Rename run**. Both actions are also available under **File** or by right-clicking a selector. You can rename during recording. Folder paths, run numbers, notes and saves stay unchanged. Use **Restore default** to show the original run label again.

After recording stops, use File or Manage to remove a run or workspace. Check the run number, especially in Follow latest mode. Confirmation permanently removes records and their local archive folders, including reports and exports. Original game saves are preserved. Deleting the last workspace creates a blank baseline. Existing runs keep their numbers. New runs reuse the lowest available number. After deleting runs 4 and 5, the next run is 4. Follow latest uses creation order. Only retained runs count toward the limit.

Add the MCP configuration to each client separately. AI access shows simultaneous sessions, last activity and call counts, refreshed every three seconds or on demand. Heartbeats are sent every 20 seconds. MCP sessions expire after 75 seconds of inactivity. HTTP entries show successful calls within five minutes. Client names are self-reported. The local Observer installation instructions below apply to the standalone distribution.

Under **Edit → AI API**, leave **Start the API automatically after a restart or update** checked. Choose **Run in background** to keep access uninterrupted. Exiting pauses the API. After a restart or an update in the same folder, running MCP clients reconnect automatically. HTTP clients reappear on their next successful request. Stopping the API manually also disables automatic startup. The application remembers the last working fixed port. Reload an older MCP adapter once in your AI client to enable fast reconnection.


[Full feature guide in Chinese](Apex%20Telemetry%20v1.6.0%20完整功能介绍.md) · [GitHub Releases](https://github.com/Kiant98/ApexTelemetry/releases)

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
