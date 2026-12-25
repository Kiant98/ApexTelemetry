# Apex Telemetry v1.4.0

**Kiant · GPL-3.0-only · Windows x64 · Hearts of Iron IV 1.20.x**

A local desktop application for single-player observers and mod developers. Archive playthroughs, compare countries and factions, and investigate shifts in industry, equipment, manpower and deployed forces. Each workspace holds up to 20 runs.

[Full feature guide in Chinese](Apex%20Telemetry%20v1.4.0%20完整功能介绍.md) · [GitHub Releases](https://github.com/Kiant98/ApexTelemetry/releases)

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
