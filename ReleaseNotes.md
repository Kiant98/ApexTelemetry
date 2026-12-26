# Apex Telemetry v1.5.2

## What's new in v1.5.2

- **Construction** tracks civilian factories, military factories and dockyards separately. Inspect province buildings, queues, daily construction IC and bonuses.
- **Production** groups lines by model and category. Select a row and open History to compare factory assignments, daily IC and efficiency across saves. Relationships compares output with resources and modifiers.
- **Insights** runs locally and reports changes, reversals, correlations and nearby events. Efficiency and some rates are estimates. Correlation does not establish cause.
- **Tables** support rectangular and separate selections. Ctrl+C copies selected cells. Ctrl+Alt+C includes headers. Right-click to copy rows, columns or the entire table.
- **Desktop** adds customizable tabs and File → Create desktop shortcut. Updated tab arrow colors and restored missing battalion and support company names and unit statistics.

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

## Using v1.5.2

Start recording before launching the game. Allow at least one game week for data. Regular weekly snapshots were verified without `-debug` on 1.20.2.1. Debug mode provides additional logs.

After recording stops, use File or Delete to remove a run or workspace. Check the run number, especially in Follow latest mode. Confirmation permanently removes records and their local archive folders, including reports and exports. Original game saves are preserved. Deleting the last workspace creates a blank baseline. IDs stay stable and the limit counts retained runs.

Add the MCP configuration to each client separately. AI access shows simultaneous sessions, last activity and call counts, refreshed every three seconds or on demand. Heartbeats are sent every 20 seconds. MCP sessions expire after 75 seconds of inactivity. HTTP entries show successful calls within five minutes. Client names are self-reported. The local Observer installation instructions below apply to the standalone distribution.


**Kiant · GPL-3.0-only · Windows x64 · Hearts of Iron IV 1.20.x**

A local desktop application for single-player observers and mod developers. Archive playthroughs, compare countries and factions, and investigate shifts in industry, equipment, manpower and deployed forces. Each workspace holds up to 20 runs.

[Full feature guide in Chinese](Apex%20Telemetry%20v1.5.2%20完整功能介绍.md) · [GitHub Releases](https://github.com/Kiant98/ApexTelemetry/releases)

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
