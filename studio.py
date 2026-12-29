"""Workspace toolbar, directory setup, multi-save inspector."""
from i18n import display,choose
import contextlib, hashlib, json, os, threading, queue, time, sqlite3
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QThread,Signal
from PySide6.QtWidgets import (QApplication,QDialog,QLabel,QFormLayout,QLineEdit,QVBoxLayout,
 QHBoxLayout,QPushButton,QComboBox,QCheckBox,QTabWidget,QFileDialog,QMessageBox,QProgressBar,
 QHeaderView,QAbstractItemView,QWidget,QDialogButtonBox,QPlainTextEdit)
from workspaces import Library,Recorder,MAX_RUNS,discover,paths,valid_path,record_paths,read,next_run_number
from save_reader import cached,compare,METRICS,transaction
from labels import NAMES,FLAGS
from local_api import API,reader
from collector import recent_runs

class Feed:
    def __init__(self,opts):
        self.space=opts.lib.space;self.name=opts.lib.meta['name']
        self.opts=opts;self.rev=-1;self.halt=threading.Event();self.commands=queue.Queue()
        self.error='';self.warn='';self.status='准备中';self.active=0;self.count=0;self.saved=0;self.pending=False
        self.log_stats=None
        self.thread=threading.Thread(target=self.loop,daemon=True);self.thread.start()
    def loop(self):
        rec=None
        # A reused run number can have the same row counts as the deleted run.
        generation=time.monotonic_ns()
        try:
            rec=Recorder(self.opts)
            while not self.halt.is_set():
                try:
                    if not self.commands.empty():
                        op,args=self.commands.get_nowait()
                        try:
                            getattr(rec,op)(*args)
                            self.error=''
                        finally:self.pending=False
                    n=rec.poll()
                    if rec.active:self.error=''
                except Exception as e:
                    self.error=str(e);n=0
                self.active=rec.active;self.saved=rec.saved;self.count=rec.count()
                self.log_stats=(rec.logs.state['count'],rec.logs.state['bytes']) if rec.logs and rec.active else None
                self.warn=(rec.logs.warning if rec.logs else '') or rec.warning or rec.worker.warn
                self.status=rec.worker.status if rec.active else '浏览历史'
                self.rev=(rec.worker.revision,self.count,self.active,self.saved,len(rec.backlog),generation)
                self.halt.wait(.06 if n>1000 else .55 if rec.active or rec.backlog else 1.2)
        except Exception as e:self.error=str(e)
        finally:
            if rec:rec.close()
    def submit(self,op,*args):
        self.pending=True;self.commands.put((op,args))
    def state(self):
        return dict(_game=self.opts.lib.cfg.get('paths',{}).get('game',''),source=self.status,collecting=bool(self.active and self.thread.is_alive()),
                    warning=self.warn,read_error=bool(self.error),workspace=self.space,
                    workspace_name=self.name,active_run=self.active,capacity=MAX_RUNS,run_count=self.count,archive_count=self.saved)
    def stop(self):
        self.halt.set();self.thread.join()

def dialog(parent,title,width=540):
    d=QDialog(parent);d.setWindowTitle(display(title));d.setMinimumWidth(width)
    l=QVBoxLayout(d);l.setContentsMargins(20,18,20,18);l.setSpacing(14)
    return d,l
def actions(d,l,desc):
    r=row();l.addLayout(r);r.addStretch()
    r.addWidget(button('取消',d.reject));b=button(desc,d.accept);b.setObjectName('main');r.addWidget(b)

class Studio:
    def toolbar(self,main):
        self.lib=self.opts.lib
        bar=row(8);main.addLayout(bar)
        bar.addWidget(label('工作区',GRAY,12,True));self.spaces=QComboBox();self.spaces.setMinimumWidth(155)
        self.fill_spaces();bar.addWidget(self.spaces,1)
        self.spaces.activated.connect(self.choose_space)
        self.create_btn=button('＋ 新建',self.new_space);bar.addWidget(self.create_btn)
        from PySide6.QtWidgets import QMenu
        self.remove_btn=QPushButton(choose('管理','Manage'))
        self.remove_btn.setEnabled(False)
        options=QMenu(self.remove_btn)
        self.rename_run=options.addAction(choose('重命名对局…','Rename run…'),lambda:self.edit_name(False))
        self.rename_space=options.addAction(choose('重命名工作区…','Rename workspace…'),lambda:self.edit_name(True))
        for widget,action in ((self.spaces,self.rename_space),(self.runs,self.rename_run)):
            widget.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
            widget.addAction(action)
            action.setEnabled(False)
        options.addSeparator()
        self.delete_run=options.addAction(choose('删除对局…','Delete run…'),lambda:self.confirm_remove(False))
        self.delete_space=options.addAction(choose('删除工作区…','Delete workspace…'),lambda:self.confirm_remove(True))
        self.remove_btn.setMenu(options);bar.addWidget(self.remove_btn)
        bar.addWidget(button('目录',lambda:os.startfile(self.lib.path)))
        from warview import show_wars
        bar.addWidget(self.runs,1)
        self.wars=button('战争记录',lambda:show_wars(self));bar.addWidget(self.wars)
        self.counter=label('0 / 20',GRAY,13,True,True);bar.addWidget(self.counter)
        self.capture_btn=button('开始测试',self.capture);self.capture_btn.setObjectName('main');bar.addWidget(self.capture_btn)
        self.capture_btn.setEnabled(False)
        for b in (self.spaces,self.create_btn):b.setEnabled(False)

        self.detect_btn=button('检测路径',self.detect);bar.addWidget(self.detect_btn);self.detect_btn.setEnabled(False)

    def toggle_theme(self):
        light=not self.lib.cfg.get('light')
        self.lib.cfg['light']=light;self.lib.store()
        theme(QApplication.instance(),light)
        self.appearance.setText(display('深色' if light else '浅色'))
        self.populate()
    def fill_spaces(self):
        self.spaces.clear()
        for key,meta in self.lib.list().items():
            self.spaces.addItem('  ·  '.join(filter(None,(meta['name'],meta['profile'],meta['version']))),key)
            self.spaces.setItemData(self.spaces.count()-1,'\n'.join(filter(None,(meta['name'],meta.get('notes','')))),Qt.ItemDataRole.ToolTipRole)
        self.spaces.setCurrentIndex(self.spaces.findData(self.lib.space))
        self.spaces.setToolTip(self.spaces.currentText())
    def sync_bar(self):
        active=self.feed.active
        ready=self.feed.rev!=-1 and not self.feed.pending and self.feed.thread.is_alive()
        for b in (self.spaces,self.create_btn,self.detect_btn):b.setEnabled(ready and not active)
        self.remove_btn.setEnabled(ready)
        self.rename_run.setEnabled(bool(ready and self.world.get('run')))
        self.rename_space.setEnabled(ready)
        self.delete_run.setEnabled(bool(ready and not active and self.feed.count and self.world.get('run')))
        self.delete_space.setEnabled(ready and not active)
        self.capture_btn.setEnabled(ready and (bool(active) or self.feed.count<MAX_RUNS))
        self.capture_btn.setText(display('结束本局' if active else '工作区已满' if self.feed.count>=MAX_RUNS else '开始测试'))
        self.counter.setText(display(f'{self.feed.count} / 20 局'))
        self.status.setText(display(f'●  第 {active} 局 · 已存 {self.feed.saved} 份' if active else '●  未开始测试'))
        if self.feed.error:
            self.status.setText(display('●  需要检查'))
            self.line.setText(display(self.feed.error))
    def edit_name(self,workspace):
        if self.feed.pending:return
        ident=self.lib.space
        run=None if workspace else self.world.get('run')
        if not workspace and not run:return
        if workspace:
            title=choose('重命名工作区','Rename workspace')
            original=self.lib.meta['name']
        else:
            item=next((r for r in self.world['runs'] if r['id']==run),None)
            if not item:return
            title=choose(f'重命名对局 · 第 {run} 局',f'Rename run #{run}')
            original=item['name'] or item['reason']
        d,l=dialog(self,title)
        field=QLineEdit();field.setMaxLength(64 if workspace else 100)
        field.setText(original);field.selectAll();l.addWidget(field)
        note=label(choose('仅修改显示名称。工作区目录、对局编号、备注和存档保持不变。',
                          'Only the display name changes. Folders, run numbers, notes and saves stay intact.'),GRAY,12)
        note.setWordWrap(True);l.addWidget(note)
        warning=label('',AMBER,12);warning.setWordWrap(True);l.addWidget(warning);warning.hide()
        buttons=row();l.addLayout(buttons)
        def save(reset=False):
            try:self.lib.rename(ident,None if reset else field.text(),run)
            except (ValueError,OSError,sqlite3.Error) as e:
                warning.setText(str(e));warning.show();field.setFocus();return
            if workspace:
                self.feed.name=field.text().strip()
                self.fill_spaces()
            else:self.reload()
            d.accept()
        if not workspace and item['name']:
            reset=button(choose('恢复默认名称','Restore default'),lambda:save(True))
            reset.setAutoDefault(False);buttons.addWidget(reset)
        buttons.addStretch()
        cancel=button('取消',d.reject);cancel.setAutoDefault(False);buttons.addWidget(cancel)
        ok=button(choose('保存','Save'),lambda:save());ok.setObjectName('main')
        ok.setDefault(True);buttons.addWidget(ok)
        field.setFocus()
        try:d.exec()
        finally:d.deleteLater()
    def confirm_remove(self,workspace):
        if self.feed.pending or self.feed.active or not self.remove_btn.isEnabled():return
        ident=self.lib.space
        run=None if workspace else self.world.get('run')
        if not workspace and not run:return
        path=self.lib.path if workspace else self.lib.path/f'第 {run:02} 局'
        title=choose('删除工作区','Delete workspace') if workspace else choose('删除对局','Delete run')
        target=self.lib.meta['name']+' / '+(choose(f'全部 {self.feed.count} 局',f'All {self.feed.count} runs')
                if workspace else choose(f'第 {run} 局',f'Run {run}'))
        if run:
            name=next((r['name'] for r in self.world['runs'] if r['id']==run),'')
            if name:target+=' · '+name
        msg=QMessageBox(self);msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle(title);msg.setTextFormat(Qt.TextFormat.PlainText)
        msg.setText(target+'\n'+str(path))
        note=choose('永久删除该范围内的记录、转存档、游戏日志副本、报告和导出文件。游戏原存档和原日志不受影响。此操作无法撤销。',
                    'Permanently delete these records, archived saves, log copies, reports and exports. Original game saves and logs are unchanged. This cannot be undone.')
        if workspace and len(self.lib.list())==1:
            note+=choose('\n删除后将创建空白的原版基线工作区。','\nAn empty baseline workspace will be created.')
        msg.setInformativeText(note)
        confirm=msg.addButton(title,QMessageBox.ButtonRole.DestructiveRole)
        cancel=msg.addButton(choose('取消','Cancel'),QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(cancel);msg.setEscapeButton(cancel);msg.exec()
        if msg.clickedButton()!=confirm or self.feed.pending or self.feed.active:return
        self.switch(lambda:self.lib.remove(ident,run))
    def switch(self,mutation=None):
        self.timer.stop();up=self.api_wanted
        self.api.stop();self.feed.stop();self.atlas.stop();self.relations.stop()
        error=None
        if mutation:
            try:mutation()
            except Exception as exc:error=str(exc)
        self.lib.apply(self.opts)
        self.rev=None;self.runs.blockSignals(True);self.runs.clear();self.runs.blockSignals(False)
        self.search.clear();self.filter.setCurrentIndex(0)
        self.feed=Feed(self.opts);self.api=API(self.opts.db,self.feed.state,self.opts.port,self.lib.base/'api.key')
        self.switch_api(up);self.fill_spaces();self.sync_bar()
        self.reload();self.timer.start();QTimer.singleShot(150,self.poll)
        if error:QMessageBox.warning(self,choose('删除操作提示','Deletion notice'),error)
    def choose_space(self,*_):
        ident=self.spaces.currentData()
        if self.feed.active or self.feed.pending:self.fill_spaces();return
        if ident!=self.lib.space:self.lib.select(ident);self.switch()
    def new_space(self):
        d,l=dialog(self,'新建测试工作区')
        l.addWidget(label('每个工作区最多 20 局。分组标签不会开关游戏模组。',GRAY))
        form=QFormLayout();l.addLayout(form)
        name=QLineEdit();name.setPlaceholderText(display('例如 原版基线、Apex 对照组'))
        profile=QLineEdit();profile.setPlaceholderText(display('原版 / 模组 A / 模组 B'))
        version=QLineEdit();version.setPlaceholderText(display('例如 V2.0.0'))
        notes=QLineEdit();notes.setPlaceholderText(display('难度、DLC、观察目标等'))
        for k,w in [('工作区名称',name),('测试配置',profile),('版本',version),('备注',notes)]:form.addRow(k,w)
        actions(d,l,'创建并切换')
        while d.exec():
            try:self.lib.create(name.text(),profile.text(),version.text(),notes.text());self.switch();break
            except (ValueError,OSError) as e:QMessageBox.warning(self,display('未创建'),display(str(e)))
    def capture(self):
        if self.feed.active:self.feed.submit('finish')
        else:
            d,l=dialog(self,'开始游戏测试')
            from local_api import reader
            with contextlib.closing(reader(self.opts.db)) as c:
                next_id=next_run_number(c,self.lib.path)
            l.addWidget(label(f"{self.lib.meta['name']}   /   第 {next_id} 局",WHITE,17,True))
            name=QLineEdit();name.setMaxLength(100);name.setPlaceholderText(choose('对局名称（可选）','Run name (optional)'));l.addWidget(name)
            note=QLineEdit();note.setPlaceholderText(display('本次测试备注（可选）'));l.addWidget(note)
            auto=QCheckBox(display('连续测试，检测到新开局或读档时自动分局'));auto.setChecked(True);l.addWidget(auto)
            logs=QCheckBox(choose('自动转存游戏日志（*.log）','Automatically archive game logs (*.log)'))
            logs.setChecked(True);l.addWidget(logs)
            hint=label(choose('仅保存测试开始后新增的原始日志。文件 → 打开本局游戏日志。日志可能较大，分享前请检查私人信息。',
                              'Only new log data is saved. See File → Open run logs. Logs can be large and may contain personal information.'),GRAY,12)
            hint.setWordWrap(True);l.addWidget(hint)
            msg=label('从现在开始记录新日志，并复制存档目录中新写入的自动存档。建议在开局前开始。若需要跨重启或读档延续同一局，请取消连续分局。',GRAY)
            msg.setWordWrap(True);l.addWidget(msg)
            msg=label('完全不开模组时仍可转存和分析存档，逐日国家快照需要启用 Observer。',AMBER)
            msg.setWordWrap(True);l.addWidget(msg);actions(d,l,'开始记录')
            if not d.exec():return
            self.runs.setCurrentIndex(0);self.feed.submit('start',note.text(),auto.isChecked(),False,logs.isChecked(),name.text())
        self.sync_bar()
    def detect(self):
        from app import home
        d,l=dialog(self,'检测游戏与数据目录',735)
        fields={};icons={};l.addWidget(label('检测 Steam 库和 Windows 文档目录。可逐项选择自定义文件夹。',GRAY))
        def show(k):
            ok=valid_path(k,fields[k].text())
            icons[k].setText(display('已找到' if ok else '未发现'))
        def browse(k):
            v=QFileDialog.getExistingDirectory(d,display('选择文件夹'),fields[k].text())
            if not v:return
            fields[k].setText(v)
            if k in ('game','user'):
                found=paths(fields['game'].text(),fields['user'].text())
                for attr in (('logs','mods','saves') if k=='user' else ('workshop',)):fields[attr].setText(found[attr])
        for k,t in [('game','游戏安装'),('user','用户目录'),('logs','游戏日志'),('saves','本地存档'),('mods','本地模组'),('workshop','创意工坊')]:
            r=row();l.addLayout(r);txt=label(t);txt.setFixedWidth(65);r.addWidget(txt)
            edit=QLineEdit();fields[k]=edit;r.addWidget(edit,1)
            icons[k]=label('未发现',GRAY,12);r.addWidget(icons[k]);edit.textChanged.connect(lambda _,k=k:show(k))
            r.addWidget(button('选择',lambda ch=False,k=k:browse(k)))
        def load(found):
            for k,v in found.items():
                if k in fields:fields[k].setText(str(v))
        load(discover(home(),self.lib.cfg['paths'].get('game')))
        line=row();line.addWidget(button('重新检测',lambda:load(discover(home()))));line.addWidget(button('恢复当前配置',lambda:load(self.lib.cfg['paths'])));line.addStretch()
        line.addWidget(button('取消',d.reject));save=button('应用路径',d.accept);save.setObjectName('main');line.addWidget(save);l.addLayout(line)
        while d.exec():
            cfg={k:f.text().strip() for k,f in fields.items()}
            if not all(valid_path(k,cfg[k]) and Path(cfg[k]).is_absolute() for k in ('user','logs','saves')) or not Path(cfg['mods']).is_absolute():
                QMessageBox.warning(d,display('目录无效'),display('请检查用户、日志、存档目录是否存在，并填写本地模组绝对路径。'));continue
            self.lib.cfg['paths']=cfg;self.lib.store();self.switch();break
    def inspect_saves(self):
        dlg=Inspector(self);dlg.exec();dlg.deleteLater()

class Scan(QThread):
    progress=Signal(int,str)
    row=Signal(object)
    def __init__(self,items,parent):
        super().__init__(parent);self.items=items
        self.game=getattr(parent,'win',parent).lib.cfg['paths'].get('game','')
    def run(self):
        for i,item in enumerate(self.items,1):
            if self.isInterruptionRequested():break
            try:item['report']=cached(item['path'],item['cache'],self.game)
            except Exception as e:item['report']={'warnings':[str(e)],'countries':{}}
            self.row.emit(item);self.progress.emit(i,Path(item['path']).name)

class Inspector(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.lib=parent.lib;self.items={};self.worker=None
        self.setWindowTitle(display('存档分析   /   跨工作区对照'))
        area=QApplication.primaryScreen().availableGeometry();self.resize(min(1340,area.width()-20),min(890,area.height()-58))
        self.setMinimumSize(910,600)
        lay=QVBoxLayout(self);lay.setContentsMargins(16,14,16,14);lay.setSpacing(9)
        tools=row();lay.addLayout(tools)
        self.source=combo([('*','全部工作区')])
        for k,v in self.lib.list().items():self.source.addItem(v['name'],k)
        self.source.setCurrentIndex(self.source.findData(self.lib.space));tools.addWidget(self.source)
        self.load_btn=button('读取归档',self.archived);tools.addWidget(self.load_btn)
        self.add_btn=button('＋ 选择本地存档',self.external);tools.addWidget(self.add_btn)
        self.clear_btn=button('清空列表',self.clear);tools.addWidget(self.clear_btn)
        self.army_btn=button('陆军建设',self.show_forces);tools.addWidget(self.army_btn)
        tools.addStretch()
        self.csv=button('导出表格',lambda:self.export(False));tools.addWidget(self.csv)
        self.bundle=button('导出 JSON',lambda:self.export(True));tools.addWidget(self.bundle)
        self.progress=QProgressBar();self.progress.setMaximumHeight(10);self.progress.setTextVisible(False);self.progress.hide();lay.addWidget(self.progress)
        self.files=table(['工作区',choose('对局','Run'),'日期','玩家','版本及校验码','国家','诊断','文件名'])
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.setMinimumHeight(110);lay.addWidget(self.files,2)
        self.files.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.ResizeToContents)
        self.files.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Interactive);self.files.setColumnWidth(1,140)
        self.files.itemSelectionChanged.connect(self.changed);self.files.currentCellChanged.connect(self.describe)
        tools=row();lay.addLayout(tools)
        tools.addWidget(button('全选',self.files.selectAll))
        from metric_menu import MetricMenu
        from metric_groups import calendar,country
        self.dates=MetricMenu([('','全部日期')],group=calendar,flat_limit=12);tools.addWidget(self.dates)
        self.dates.currentIndexChanged.connect(self.filter_dates)
        self.tags=MetricMenu([('*','全球合计')],group=country,flat_limit=12);self.tags.setMinimumWidth(145);tools.addWidget(self.tags)
        self.measure=MetricMenu(METRICS.items(),archive=True);self.measure.setMinimumWidth(130);tools.addWidget(self.measure)
        self.latest=QCheckBox(display('每局仅取最新存档'));self.latest.setChecked(True);tools.addWidget(self.latest)
        self.status=label('',GRAY,12);tools.addWidget(self.status,1)
        self.measure.currentIndexChanged.connect(self.calculate);self.tags.currentIndexChanged.connect(self.calculate);self.latest.toggled.connect(self.calculate)
        self.tabs=QTabWidget();lay.addWidget(self.tabs,3)
        self.stats=table(['工作区','有效样本','均值','中位数','最小值','最大值','标准差'])
        self.tabs.addTab(self.stats,display('分组统计'))
        self.comparison=table(['工作区',choose('对局','Run'),'日期','国家','指标','数值','相对首个有效样本'])
        self.tabs.addTab(self.comparison,display('逐档比较'))
        self.detail=table(['国家',*METRICS.values(),'当前国策','敌对对象','Apex 标志'])
        self.detail.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i in range(self.detail.columnCount()):self.detail.setColumnWidth(i,158 if not i else 230 if i>len(METRICS) else 100)
        self.tabs.addTab(self.detail,display('当前档 · 各国明细'))
        self.info=QPlainTextEdit();self.info.setReadOnly(True);self.tabs.addTab(self.info,display('当前档 · 诊断'))
        self.alert=label('选择多份存档后，按工作区统计。可用 Ctrl 或 Shift 多选。',AMBER,12);self.alert.setWordWrap(True);lay.addWidget(self.alert)
        self.order=[];self.selected=[];self.stats_data=[];self.values=[]
        self.archived()
    def clear(self):
        self.files.setRowCount(0);self.order=[];self.items.clear();self.detail.setRowCount(0);self.info.clear();self.changed()
        self.dates.blockSignals(True);self.dates.clear();self.dates.addItem(display('全部日期'),'');self.dates.blockSignals(False)
    def filter_dates(self,*_):
        day=self.dates.currentData()
        self.files.blockSignals(True);self.files.clearSelection()
        first=None
        for i,item in enumerate(self.order):
            visible=not day or item['report'].get('date','')[:10]==day
            self.files.setRowHidden(i,not visible)
            if visible and first is None:first=i
        if first is not None:self.files.setCurrentCell(first,0);self.files.selectAll()
        self.files.blockSignals(False);self.changed();self.describe(self.files.currentRow())
    def show_forces(self):
        from force_view import present
        tag=self.tags.currentData()
        present(self.parent(),self.selected,tag if tag!='*' else self.parent().tag or 'GER')
    def archived(self):
        key=self.source.currentData();tasks=[]
        for ident,meta in self.lib.list().items():
            if key not in ('*',ident):continue
            folder=self.lib.root/ident
            try:
                with contextlib.closing(reader(folder/'遥测.sqlite3')) as c:
                    names={f"第 {r['id']:02} 局":r['name'] for r in recent_runs(c)}
            except sqlite3.Error:names={}
            for f in record_paths(folder):
                run=f.parent.parent.name
                tasks.append(dict(path=str(f),space=meta['name'],run=run,run_name=names.get(run,''),cache=f.parent.parent/'存档报告'/(f.stem+'.json')))
        self.clear()
        self.scan(tasks)
    def external(self):
        paths,_=QFileDialog.getOpenFileNames(self,display('选择一份或多份存档'),str(self.lib.cfg['paths']['saves']),display('游戏存档 (*.hoi4 *.zip *.txt);;全部文件 (*)'))
        if paths:self.add_paths(paths)
    def add_paths(self,paths):
        todo=[]
        for p in paths:
            f=Path(p).resolve()
            if str(f) in self.items:continue
            key=hashlib.sha256(str(f).encode()).hexdigest()
            todo.append(dict(path=str(f),space='外部存档',run='',cache=self.lib.base/'analysis-cache'/(key+'.json')))
        if todo:self.scan(todo)
    def scan(self,tasks):
        if not tasks:
            self.status.setText(display('暂无归档，可选择本地存档'));return
        if self.worker and self.worker.isRunning():return
        for b in (self.clear_btn,self.add_btn,self.load_btn,self.csv,self.bundle,self.source,self.army_btn):b.setEnabled(False)
        self.progress.setRange(0,len(tasks));self.progress.setValue(0);self.progress.show()
        self.status.setText(display('正在读取 …'))
        self.worker=Scan(tasks,self)
        self.worker.row.connect(self.store);self.worker.progress.connect(self.step);self.worker.finished.connect(self.scan_done);self.worker.start()
    def step(self,i,name):
        self.progress.setValue(i);self.status.setText(display(f'已读取 {i} / {self.progress.maximum()}'))
    def store(self,item):
        self.items[item['path']]=item
    def scan_done(self):
        for b in (self.clear_btn,self.add_btn,self.load_btn,self.csv,self.bundle,self.source,self.army_btn):b.setEnabled(True)
        self.progress.hide();self.files.blockSignals(True)
        self.order=sorted(self.items.values(),key=lambda r:(r['space'],r['run'],r['report'].get('date','')))
        self.files.setRowCount(len(self.order));tags=set()
        for i,r in enumerate(self.order):
            d=r['report'];tags.update(d['countries'])
            status='无明细' if not d['countries'] else '有提示' if d['warnings'] else '已读取'
            run_label=r['run'].replace('第 ','').replace(' 局','') or display('外部')
            if r.get('run_name'):run_label+=' · '+r['run_name']
            vals=(r['space'],run_label,d.get('date','—'),d.get('player','—'),
                  d.get('version','—').replace('Operation Postern ',''),len(d['countries']),status,Path(r['path']).name)
            for j,v in enumerate(vals):
                item=cell(v,(MINT if not d['warnings'] else AMBER) if j==6 else WHITE)
                if j<2:item.setText(v);item.setToolTip(v)
                if j==7:item.setToolTip(display(r['path']))
                self.files.setItem(i,j,item)
        old=self.tags.currentData()
        self.tags.blockSignals(True);self.tags.clear();self.tags.addItem(display('全球合计'),'*')
        for tag in sorted(tags):self.tags.addItem(display(tag+' '+NAMES.get(tag,'')),tag)
        self.tags.setCurrentIndex(max(0,self.tags.findData(old)));self.tags.blockSignals(False)
        self.tags.caption()
        self.dates.blockSignals(True);self.dates.clear();self.dates.addItem(display('全部日期'),'')
        for day in sorted({r['report'].get('date','')[:10] for r in self.order}-{''}):self.dates.addItem(display(day),day)
        self.dates.blockSignals(False);self.dates.caption();self.filter_dates()
    def changed(self):
        self.selected=[self.order[i] for i in self.files.selected_row_ids() if i<len(self.order)]
        self.calculate()
    def describe(self,i,*_):
        if not 0<=i<len(self.order):return
        r=self.order[i];d=r['report'];countries=d['countries']
        self.detail.setSortingEnabled(False);self.detail.setRowCount(len(countries))
        for n,(t,data) in enumerate(sorted(countries.items(),key=lambda p:-(p[1].get('DIV') or 0))):
            vals=[t+' '+NAMES.get(t,''),*[fmt(k,data.get(k)) if k=='ARMY_EQUIP_RATE' else data.get(k) for k in METRICS],data.get('focus') or '—',
                  ' '.join(data.get('hostile',[])) or '—',' · '.join(FLAGS.get(s,s) for s in data.get('apex',[])) or '—']
            for j,v in enumerate(vals):
                item=cell('—' if v is None else v,MINT if not j else WHITE)
                if isinstance(v,int):item.setData(Qt.ItemDataRole.DisplayRole,v)
                self.detail.setItem(n,j,item)
        self.detail.setSortingEnabled(True)
        lines=[r['path'],'',f"格式  {d.get('format','未知')}    日期  {d.get('date','—')}    玩家  {d.get('player','—')}    难度  {d.get('difficulty','—')}",
               '游戏构建  '+d.get('version','—'),'对局标识  '+(d.get('campaign') or '不可用'),'存档列出的模组  '+(' / '.join(d.get('mods',[])) or '无或未记录'),
               f"地区  {d.get('state_count','—')}    有效记录国家代码  {len(countries)}",
               '','文件诊断  '+('；'.join(d.get('warnings',[])) or '已识别预期结构。未验证文件校验值或实际可加载性。')]
        for k in ['DIV','SHIPS','MIL','CIV','TECH']:
            ranked=sorted([(v[k],t) for t,v in countries.items() if v.get(k) is not None],reverse=True)
            if ranked:lines.append(METRICS[k]+' 前五    '+'    '.join(f'{tag} {v}' for v,tag in ranked[:5]))
        alerts=[f"{t}  "+'、'.join(FLAGS.get(x,x) for x in v['apex']) for t,v in countries.items() if v.get('apex')]
        lines+=['','Apex 状态（存档记录）']+(alerts or ['无可用标志'])
        self.info.setPlainText(display('\n'.join(lines)))
    def calculate(self,*_):
        k=self.measure.currentData();tag=self.tags.currentData()
        self.values,self.stats_data,missing=compare(self.selected,tag,k,self.latest.isChecked())
        self.stats.setRowCount(len(self.stats_data));self.comparison.setRowCount(len(self.values))
        for i,vals in enumerate(self.stats_data):
            for j,v in enumerate(vals):self.stats.setItem(i,j,cell(fmt(k if j>1 and k=='ARMY_EQUIP_RATE' else '',v) if j else v,MINT if j==2 else WHITE,j>0))
        first=next((v for r,v in self.values if v is not None),None)
        for i,(r,v) in enumerate(self.values):
            diff=f'{v-first:+,.2f}' if v is not None else '—'
            if k=='ARMY_EQUIP_RATE' and v is not None:diff=f'{100*(v-first):+.2f} '+display('百分点')
            run_label=display(r['run'] or '外部')+(' · '+r['run_name'] if r.get('run_name') else '')
            vals=[r['space'],run_label,r['report'].get('date','—'),tag,METRICS[k],fmt(k if k=='ARMY_EQUIP_RATE' else '',v),diff]
            for j,value in enumerate(vals):
                item=cell(value,MINT if j==5 else WHITE)
                if j<2:item.setText(value);item.setToolTip(value)
                self.comparison.setItem(i,j,item)
        self.status.setText(display(f'选中 {len(self.selected)} 份 · 有效 {len(self.values)-missing} 份'))
        warns=[]
        if any(not r['report']['countries'] for r in self.selected):warns.append('无明细的文件未计入统计，查看诊断')
        if missing:warns.append(f'{missing} 份缺少该指标')
        if len({r['report'].get('date','')[:10] for r,v in self.values})>1:warns.append('包含不同游戏日期')
        if len({r['report'].get('version') for r,v in self.values})>1:warns.append('构建或校验码不同')
        if len({tuple(r['report'].get('mods',[])) for r,v in self.values})>1:warns.append('模组组合不同')
        if len({r['report'].get('campaign') for r,v in self.values if r['report'].get('campaign')})<sum(bool(r['report'].get('campaign')) for r,v in self.values):warns.append('同一对局存在多个样本')
        if any(not r['run'] and not r['report'].get('campaign') for r in self.selected):warns.append('无标识的外部存档按文件计数')
        self.alert.setText(display('  ·  '.join(warns) or '支持 Ctrl / Shift 多选。辖区工业为控制地区内建筑等级合计，非可用工厂。'))
    def export(self,as_json):
        if not self.selected:QMessageBox.information(self,display('导出'),display('请先选择存档。'));return
        from table_export import choose_table,table_writer
        dest=self.lib.path/'导出'/('存档对比 - '+time.strftime('%Y-%m-%d %H%M%S'))
        if as_json:path,_=QFileDialog.getSaveFileName(self,display('导出所选存档'),str(dest)+'.json','JSON (*.json)')
        else:path=choose_table(self,'导出所选存档',dest)
        if not path:return
        try:
            if as_json:
                transaction(path,dict(tag=self.tags.currentData(),metric=self.measure.currentData(),latest=self.latest.isChecked(),
                    summary_fields=['workspace','n','mean','median','min','max','population_sd'],summary=self.stats_data,
                    comparison=[dict(name=Path(r['path']).name,space=r['space'],run=r['run'],run_name=r.get('run_name',''),value=v) for r,v in self.values],
                    saves=[{k:r.get(k,'') for k in ('run','space','report','run_name')} for r in self.selected]))
            else:
                with table_writer(path) as w:
                    w.writerow(display(['工作区','局号','文件','日期','版本','对局标识','国家',*METRICS.values(),'国策','敌对','标志','诊断','对局名称']))
                    for r in self.selected:
                        d=r['report']
                        for tag,v in (d['countries'] or {'':{}}).items():
                            w.writerow([r['space'],r['run'],Path(r['path']).name,d.get('date'),d.get('version'),d.get('campaign'),
                                tag,*[v.get(k) for k in METRICS],v.get('focus'),' '.join(v.get('hostile',[])),' '.join(v.get('apex',[])),' '.join(d['warnings']),r.get('run_name','')])
            self.status.setText(display('导出完成'))
        except (OSError,ValueError) as e:QMessageBox.warning(self,display('导出失败'),display(str(e)))
    def done_dialog(self):
        if self.worker and self.worker.isRunning():self.worker.requestInterruption();self.worker.wait()
    def reject(self):
        self.done_dialog();super().reject()
    def closeEvent(self,event):
        self.done_dialog();event.accept()

from desktop import row,label,table,button,combo,cell,theme,GRAY,MINT,WHITE,AMBER,fmt
