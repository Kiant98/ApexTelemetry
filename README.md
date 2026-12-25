# Apex Telemetry

**钢铁雄心 IV 单机 AI 遥测与分析工具** · Windows x64 · 简体中文 / English · GPL-3.0-only

[下载最新版本](https://github.com/Kiant98/ApexTelemetry/releases/latest) · [使用说明](使用说明.md) · [功能与发布说明](功能介绍与发布说明.md) · [本机 AI 接口](AI接口.md) · [English guide](UserGuide.md)

Apex Telemetry 帮助模组开发者回答具体的测试问题。比如，同样跑到 1940 年，AI 增加的军用工厂有没有减少步兵装备缺口？扩军后，现役师的人员满编率和装备供应发生了什么变化？

用两个工作区分别记录原版与模组对局，在同一时段对比多局趋势，再从存档查看具体编制、装备型号和生产线。每个工作区最多记录 20 局。

## 开始使用

1. 前往 [Releases](https://github.com/Kiant98/ApexTelemetry/releases)。下载名称含 **Setup** 的安装程序，或解压 **Portable** 压缩包后运行 `ApexTelemetry.exe`。安装程序未签名，发行页附 SHA-256 校验文件。
2. 选择可写的程序目录。如需国家快照和 AI 战略值，勾选 **Observer**，核对游戏用户目录下的 `mod` 文件夹，在启动器的单机测试播放集中启用并重启游戏。仅分析存档可以不安装探针。
3. 创建工作区，开始测试，再推进游戏。新装探针默认每周采样。工具会按工作区和对局转存自动存档，请留意磁盘空间。
4. 通过 **全部国家**、**趋势与关联**、**战争记录** 和 **统计分析** 查看多国、多阵营和跨工作区对比。用 **Ctrl+Shift+L** 切换语言。

## 数据与使用边界

- 面向单机观察测试，基于 HOI4 1.20.x。工具在本机读取日志和存档，不向游戏中的 AI 回写指令或资源。
- 快照以采样日为准。型号、编制、建筑、人口、学说和军工机构的明细以存档日期为准。空军满编率和交战方归类包含估算。国家的多线伤亡无法精确归因到单场战争。
- 可选事件记录模组会生成本机事件文件副本，可能与同名模组冲突。请勿上传游戏文件副本、存档、工作区、日志、数据库或 API 密钥。
- 本机只读 HTTP / MCP 接口见 [AI 接口](AI接口.md) 和 [OpenAPI](openapi.json)。程序不会在启动时检查更新。

## English

Apex Telemetry is a bilingual Windows desktop tool for single-player Hearts of Iron IV testing. Compare vanilla and modded campaigns using dated snapshots, archived saves and country-level trends. Inspect military production, equipment variants, force composition and wartime strength.

[Download for Windows x64](https://github.com/Kiant98/ApexTelemetry/releases/latest) · [User guide](UserGuide.md) · [Release notes](ReleaseNotes.md)

Choose **Setup** for installation or **Portable** for a standalone folder. Use `English.cmd` or **Ctrl+Shift+L** to switch languages. Observer is optional for save analysis. For live snapshots, enable it in a single-player playset and restart HOI4. The installer is unsigned. Check the release SHA-256 file before running it.

## 开发与许可 / Development and license

[构建步骤与第三方声明 / Build instructions and notices](NOTICE.md) · [许可证 / License](COPYING.txt)

Copyright © 2026 Kiant. Original project code is licensed under GPL-3.0-only. This independent project is not affiliated with Paradox Interactive.
