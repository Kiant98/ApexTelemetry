# Apex Telemetry v1.5.1

**Copyright © 2026 Kiant · GPL-3.0-only**

Apex Telemetry 是独立开发的《钢铁雄心 IV》单机遥测与分析工具。项目自有代码、Observer 脚本、安装器和文档按 GNU 通用公共许可证第 3 版发布，仅适用此版本。许可全文见同目录 COPYING.txt。程序不提供任何担保。

All original Apex Telemetry code, Observer scripts, setup code and documentation are licensed under the GNU General Public License, version 3 only. This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY, without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See COPYING.txt for the full terms.

## 源码与构建 / Corresponding source

安装目录同时是源码目录。帮助菜单可打开该目录。app.py 为桌面入口，bridge.py 为 MCP，probe.py 生成脚本，Setup.cs 为安装程序。源码文件与可执行程序同版。发行时请保留完整包、署名、许可证、构建脚本和修改记录。

The installation folder includes source, tests, the icon, setup source and build script. To rebuild in a writable directory on 64-bit Windows, use a separate 64-bit CPython 3.14 environment and the .NET Framework 4.x C# compiler. From the source folder run

```powershell
python -m pip install PySide6-Essentials==6.12.1 PyInstaller==6.22.3
python -m unittest
python build_release.py
```

The build writes the setup EXE and portable ZIP to the parent directory. Use a clean copy of the source folder for builds. Set APEX_BUILD to change the temporary build path. To exercise the installer in isolated test folders run `python build_release.py --package-only --test` after a build.

## 第三方组件 / Third-party components

- Python 3.14.8, Python Software Foundation license. See licenses/Python.txt and [CPython source](https://github.com/python/cpython/tree/v3.14.8).
- PySide6 Essentials, Shiboken6 and Qt 6.12.1. Original third-party terms apply. GPL and LGPL texts are included in licenses. See [Qt source packages](https://download.qt.io/official_releases/qt/) and [Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/). The Python source can run with a compatible replacement binding or be rebuilt with replacement libraries.
- PyInstaller 6.22.3. See licenses/PyInstaller.txt for its bootloader exception and terms. [PyInstaller source](https://github.com/pyinstaller/pyinstaller).
- Windows and .NET Framework are provided by the operating system.

Hearts of Iron IV and its game data belong to their respective owners. This project is unaffiliated with Paradox Interactive. The optional event mod uses locally installed game files. Do not redistribute generated game event copies, user saves, databases, logs, API keys or private configuration.


The Workshop installer can be built with `python build_release.py --workshop`. It installs only the desktop application.
