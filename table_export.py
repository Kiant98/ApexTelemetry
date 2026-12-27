"""Stream one table to disk. No Office installation or third-party runtime required."""
import csv
import json
import math
import os
import re
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path
from xml.sax.saxutils import escape

from i18n import choose,display

FORMATS={'xlsx':'Excel (*.xlsx)','csv':'CSV (*.csv)','tsv':'TSV (*.tsv)','json':'JSON (*.json)'}

def choose_table(parent,title,dest):
    from PySide6.QtWidgets import QFileDialog
    path,fmt=QFileDialog.getSaveFileName(parent,display(title),str(dest),';;'.join(FORMATS.values()))
    if not path:return ''
    if Path(path).suffix.lower()[1:] in FORMATS:return path
    return path+'.'+next((k for k,v in FORMATS.items() if fmt==v),'xlsx')

def text_cell(x):
    if isinstance(x,(list,dict,tuple)):return json.dumps(x,ensure_ascii=False)
    if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@','\t','\r')):
        if not re.fullmatch(r'[+-](?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?%?',x):return "'"+x
    return x

def column(n):
    name=''
    while n:
        n,i=divmod(n-1,26)
        name=chr(65+i)+name
    return name

def xml_text(value):
    s=json.dumps(value,ensure_ascii=False) if isinstance(value,(list,dict,tuple)) else str(value)
    if len(s)>32767:raise ValueError(choose('单元格超出 Excel 的 32767 字符限制，请改用 CSV 或 JSON。',
                                            'An Excel cell exceeds 32,767 characters. Use CSV or JSON.'))
    s=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]','�',s)
    return escape(re.sub(r'_(?=x[0-9a-fA-F]{4}_)','_x005F_',s)).replace('\r','&#13;')

MAIN='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG='http://schemas.openxmlformats.org/package/2006/relationships'

class ExcelRows:
    def __init__(self,z):
        z.writestr('[Content_Types].xml','''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>''')
        z.writestr('_rels/.rels',f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets><sheet name="Apex Telemetry" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels',f'''<Relationships xmlns="{PKG}">
<Relationship Id="rId1" Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="{REL}/styles" Target="styles.xml"/></Relationships>''')
        z.writestr('xl/styles.xml',f'''<styleSheet xmlns="{MAIN}">
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF20655E"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>''')
        self.n=0
        self.out=z.open('xl/worksheets/sheet1.xml','w',force_zip64=True)
        self.out.write(f'''<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>
<sheetFormatPr defaultColWidth="20" defaultRowHeight="17"/><sheetData>'''.encode())

    def writerow(self,values):
        self.n+=1
        if self.n==1:
            if not 0<len(values)<=16384:raise ValueError(choose('列数超出 Excel 限制。','Invalid Excel column count.'))
            self.cols=[column(j+1) for j in range(len(values))]
        if self.n>1048576:raise ValueError(choose('行数超出 Excel 限制，请改用 CSV。','Too many rows for Excel. Use CSV.'))
        cells=[f'<row r="{self.n}">']
        for key,x in zip(self.cols,values,strict=True):
            if x is None:continue
            ref=key+str(self.n)
            if isinstance(x,(float,int)) and type(x)!=bool and math.isfinite(x) and abs(x)<1e15:
                cells.append(f'<c r="{ref}"><v>{x}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr" s="{int(self.n==1)}"><is><t xml:space="preserve">{xml_text(x)}</t></is></c>')
        cells.append('</row>')
        self.out.write(''.join(cells).encode())

    def finish(self):
        self.out.write(f'</sheetData><autoFilter ref="A1:{self.cols[-1]}{self.n}"/></worksheet>'.encode())

class TextRows:
    def __init__(self,f,fmt):
        self.f=f;self.keys=[];self.first=True
        self.csv=csv.writer(f,delimiter='\t' if fmt=='tsv' else ',') if fmt!='json' else None
        if not self.csv:f.write('[')

    def writerow(self,values):
        if self.csv:self.csv.writerow([text_cell(x) for x in values]);return
        if not self.keys:
            for i,x in enumerate(values):
                name=str(x or f'Column {i+1}');key=name;j=2
                while key in self.keys:key=f'{name} ({j})';j+=1
                self.keys.append(key)
            return
        self.f.write(('\n' if self.first else ',\n')+json.dumps(dict(zip(self.keys,values,strict=True)),ensure_ascii=False,allow_nan=False))
        self.first=False

@contextmanager
def table_writer(path):
    path=Path(path);fmt=path.suffix.lower()[1:]
    if fmt not in FORMATS:raise ValueError(choose('不支持的文件格式','Unsupported file format'))
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.part') as tmp:
        stage=Path(tmp.name)
    try:
        if fmt=='xlsx':
            with zipfile.ZipFile(stage,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
                rows=ExcelRows(z)
                with rows.out:
                    yield rows
                    rows.finish()
        else:
            with stage.open('w',encoding='utf8' if fmt=='json' else 'utf-8-sig',newline='') as f:
                yield TextRows(f,fmt)
                if fmt=='json':f.write('\n]\n')
        os.replace(stage,path)
    finally:stage.unlink(missing_ok=True)
