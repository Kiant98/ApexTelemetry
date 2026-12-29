"""Desktop commands and in-process language switching."""
import os,sys,time,ctypes,tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QFile,QStandardPaths
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QMessageBox,QTextBrowser,
    QTableWidget,QLineEdit,QDialogButtonBox)
from i18n import choose,display,use
from contract import ROOT,VERSION

def create_desktop_shortcut(w):
    title=choose('创建桌面快捷方式','Create desktop shortcut')
    exe=Path(sys.executable) if getattr(sys,'frozen',False) else ROOT/'ApexTelemetry.exe'
    desktop=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    if os.name!='nt' or not desktop or not Path(desktop).is_dir():
        QMessageBox.warning(w,title,choose('无法访问 Windows 桌面目录。','Cannot access the Windows desktop folder.'))
        return
    if not exe.is_file():
        QMessageBox.warning(w,title,choose('找不到桌面程序，请检查安装目录。','Desktop executable not found. Check the installation folder.')+'\n'+str(exe))
        return
    dest=Path(desktop)/'Apex Telemetry.lnk'
    replace=os.path.lexists(dest)
    if replace:
        answer=QMessageBox.question(w,title,choose(
            '桌面上已有同名快捷方式。是否将它替换为指向当前程序的快捷方式？',
            'A shortcut with this name already exists. Replace it with a shortcut to this application?')+'\n'+str(exe),
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
    try:
        # Create a fresh shell link without inheriting arguments from an old shortcut.
        with tempfile.TemporaryDirectory(dir=desktop,prefix='.apex-') as tmp:
            staged=Path(tmp)/dest.name
            target=QFile(str(exe))
            if not target.link(str(staged)):raise OSError(target.errorString())
            if replace:staged.replace(dest)
            else:staged.rename(dest)
    except OSError as err:
        QMessageBox.warning(w,title,choose('无法创建快捷方式，请检查桌面目录的写入权限。',
                                         'Could not create shortcut. Check desktop folder permissions.')+'\n'+str(err))
        return
    QMessageBox.information(w,title,choose('桌面快捷方式已创建。','Desktop shortcut created.')+'\n'+str(dest))

def switch_language(w):
    from desktop import Window
    import i18n
    if w.feed.pending:return
    target='en' if i18n.LANG=='zh' else 'zh'
    w.lib.cfg['language']=target;w.lib.store()
    w.opts.no_api=not w.api_wanted
    run=w.runs.currentData();tag=w.tag
    w.stop();use(target)
    new=Window(w.opts,w.export_csv)
    new.restoreGeometry(w.saveGeometry())
    new.search.setText(w.search.text());new.filter.setCurrentIndex(w.filter.currentIndex())
    new.tag=tag;new.reload()
    new.runs.setCurrentIndex(max(0,new.runs.findData(run)))
    new.tabs.setCurrentIndex(w.tabs.currentIndex())
    app=QApplication.instance();app.main_window=new
    app.aboutToQuit.connect(new.stop)
    new.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,w.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
    new.show();w.close();w.deleteLater()

def doc(w,file):
    d=QDialog(w);d.resize(880,680);d.setWindowTitle(file)
    v=QVBoxLayout(d);view=QTextBrowser();view.setSearchPaths([str(ROOT)]);v.addWidget(view)
    try:
        s=(ROOT/file).read_text(encoding='utf-8-sig')
        if file.endswith('.md'):view.setMarkdown(s)
        else:view.setPlainText(s)
    except OSError as ex:view.setPlainText(str(ex))
    d.exec()

def performance(w):
    from desktop import label
    d=QDialog(w);d.setWindowTitle(display('性能与诊断'));v=QVBoxLayout(d)
    line=label();v.addWidget(line);d.setMinimumWidth(478)
    class Counters(ctypes.Structure):
        _fields_=[('cb',ctypes.c_uint32),('faults',ctypes.c_uint32),('peak',ctypes.c_size_t),
                  ('working',ctypes.c_size_t),('other',ctypes.c_size_t*6)]
    old=[time.monotonic(),time.process_time()]
    def update():
        now=time.monotonic();cpu=time.process_time()
        pct=(cpu-old[1])*100/(max(.001,now-old[0])*(os.cpu_count() or 1))
        old[:]=[now,cpu]
        m=Counters();m.cb=ctypes.sizeof(m)
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(m),m.cb)
        def size(path):
            try:return path.stat().st_size/1048576
            except OSError:return 0
        line.setText(choose('遥测主进程 · 每秒刷新','Telemetry process · updated every second')+
            f'\n\nCPU    {pct:.2f}%      RAM    {m.working/1048576:.1f} MiB\n\n'+
            '\n'.join(f'{k}      {size(w.opts.logs/k):,.1f} MiB' for k in ('game.log','error.log','ai.log'))+
            '\nSQLite      '+f'{size(w.opts.db):,.1f} MiB\n\n'+
            choose('不含游戏进程。长期测试推荐每周或每月采样。','Excludes HOI4. Use weekly or monthly capture for long runs.'))
    timer=QTimer(d);timer.timeout.connect(update);timer.start(1000);update()
    try:d.exec()
    finally:timer.stop();d.deleteLater()

def shortcuts(w):
    title=choose('快捷键与图表操作','Shortcuts and chart controls')
    body=choose(
        '图表操作（单击图表后使用键盘）\n'
        'Ctrl + 滚轮　以鼠标位置为中心缩放\n'
        'Ctrl + 加号 / 减号　从中心放大或缩小\n'
        'Ctrl + 0 或点击缩放百分比　恢复原视图\n'
        'Ctrl + Shift + S　调整曲线、颜色和线条粗细\n'
        'Ctrl + K　打开日期图的 K 线分析\n'
        '右键或中键拖动 / 方向键　平移已放大的图表\n'
        '双击或 Ctrl + Enter　打开或关闭大图，Esc 返回\n'
        'Ctrl + C　复制当前图表视图\n'
        '左键横向拖选　选取时段（支持此功能的日期图）\n\n'
        '主窗口\nF2 / Shift + F2　重命名对局 / 工作区\n'
        'Ctrl + Shift + E　统计分析\nCtrl + Shift + I　AI 接口\n'
        'Ctrl + F　查找国家\nCtrl + O　存档与对比\nF5　刷新',
        'Charts (click the chart before using the keyboard)\n'
        'Ctrl + wheel    Zoom around the pointer\n'
        'Ctrl + plus / minus    Zoom around the center\n'
        'Ctrl + 0 or click the percentage    Reset view\n'
        'Ctrl + Shift + S    Customize chart styles\n'
        'Ctrl + K    Open candlesticks for a date chart\n'
        'Right or middle drag / arrows    Pan while zoomed\n'
        'Double-click or Ctrl + Enter    Toggle large view. Esc returns.\n'
        'Ctrl + C    Copy the current chart view\n'
        'Left drag    Select a period on supported time charts\n\n'
        'Main window\nF2 / Shift + F2    Rename run / workspace\n'
        'Ctrl + Shift + E    Compare experiments\nCtrl + Shift + I    AI API\n'
        'Ctrl + F    Find a country\nCtrl + O    Save comparison\nF5    Refresh')
    QMessageBox.information(w,title,body)

def build(w,export_menu):
    from updater import updates
    from desktop import button
    from panels import choose_columns
    bar=w.menuBar()
    def menu(name):return bar.addMenu(display(name))
    def action(m,name,fn,shortcut=None):
        a=QAction(display(name),m);a.triggered.connect(lambda checked=False:fn())
        if shortcut:a.setShortcut(shortcut)
        m.addAction(a);return a
    f=menu('文件')
    create=action(f,'新建工作区',w.create_btn.click,'Ctrl+N')
    action(f,'打开工作区目录',lambda:os.startfile(w.lib.path),'Ctrl+Shift+O')
    def open_run_logs():
        run=w.runs.currentData() or w.feed.active or w.world.get('run')
        if not run:return
        path=w.lib.path/f'第 {run:02} 局'/'游戏日志'
        title=choose('打开本局游戏日志','Open run logs')
        if not path.is_dir():
            QMessageBox.information(w,title,choose('本局尚无日志副本。开始测试时可勾选“自动转存游戏日志”。',
                                                   'No archived logs for this run. Enable log archiving when starting a test.'))
            return
        try:os.startfile(path)
        except OSError as e:QMessageBox.warning(w,title,str(e))
    run_logs=action(f,choose('打开本局游戏日志','Open run logs'),open_run_logs)
    f.aboutToShow.connect(lambda:run_logs.setEnabled(bool(w.feed.active or w.world.get('run'))))
    w.rename_run.setShortcut('F2');w.rename_space.setShortcut('Shift+F2')
    f.addAction(w.rename_run);f.addAction(w.rename_space)
    f.addAction(w.delete_run);f.addAction(w.delete_space)
    action(f,'存档与对比',w.inspect_saves,'Ctrl+O')
    share=f.addMenu(display('导出表格'));share.addActions(export_menu.actions())
    from close_behavior import CloseBehavior
    f.addSeparator()
    action(f,'创建桌面快捷方式',lambda:create_desktop_shortcut(w))
    w.closing=CloseBehavior(w,f)
    action(f,'退出',w.closing.exit_app,'Ctrl+Q')
    f.aboutToShow.connect(lambda:create.setEnabled(w.create_btn.isEnabled()))
    edit=menu('编辑')
    def copy():
        target=QApplication.focusWidget()
        if isinstance(target,QLineEdit):target.copy()
        elif hasattr(target,'copy_data'):target.copy_data(False)
        else:w.table.copy_data(False)
    action(edit,'查找国家',lambda:(w.search.setFocus(),w.search.selectAll()),'Ctrl+F')
    action(edit,'复制当前表格',copy,'Ctrl+Shift+C')
    action(edit,'自定义列',lambda:choose_columns(w))
    edit.addSeparator()
    paths=action(edit,'检测路径',w.detect_btn.click)
    edit.aboutToShow.connect(lambda:paths.setEnabled(w.detect_btn.isEnabled()))
    action(edit,'采集设置',w.settings);action(edit,'AI 接口',w.gateway,'Ctrl+Shift+I')
    view=menu('视图')
    action(view,'刷新',w.reload,'F5');action(view,'切换主题',w.toggle_theme,'Ctrl+Shift+T')
    action(view,'English / 简体中文',lambda:switch_language(w),'Ctrl+Shift+L')
    view.addSeparator();action(view,'统计分析',w.compare_btn.click,'Ctrl+Shift+E');action(view,'战争记录',w.wars.click)
    action(view,choose('自定义工具卡','Customize tabs'),w.tabs.customize)
    view.addSeparator()
    tab_actions=[action(view,w.tabs.tabText(i),lambda j=i:w.tabs.setCurrentIndex(j)) for i in range(w.tabs.count())]
    w.tabs.bind(w.nav,tab_actions)
    helpmenu=menu('帮助')
    action(helpmenu,choose('快捷键与图表操作','Shortcuts and chart controls'),lambda:shortcuts(w),'Ctrl+F1')
    action(helpmenu,'使用说明',lambda:doc(w,choose('使用说明.md','UserGuide.md')),'F1')
    action(helpmenu,'功能介绍与发布说明',lambda:doc(w,choose('功能介绍与发布说明.md','ReleaseNotes.md')))
    action(helpmenu,'性能与诊断',lambda:performance(w))
    action(helpmenu,'检查更新',lambda:updates(w))
    helpmenu.addSeparator()
    action(helpmenu,'开源许可与源代码',lambda:doc(w,'NOTICE.md'))
    action(helpmenu,'GPL-3.0-only',lambda:doc(w,'COPYING.txt'))
    action(helpmenu,'打开程序目录',lambda:os.startfile(ROOT))
    action(helpmenu,'关于 Apex Telemetry',lambda:QMessageBox.about(w,display('关于 Apex Telemetry'),
        f'Apex Telemetry  v{VERSION}\n© 2026 Kiant\nGPL-3.0-only\n\n'+choose(
            '开源的《钢铁雄心 IV》单机测试工具。\n源码、构建脚本及许可证随程序提供。','Open-source single-player test tool for Hearts of Iron IV.\nSource, build scripts and licenses are included.')))
