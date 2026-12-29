# Apex Telemetry 1.6.0 · AI 工具接入

先双击 `ApexTelemetry.exe`，右下角显示本机地址即可查询。接口关闭时桌面窗口仍可独立使用。窗口关闭后采集和接口同时停止。所有查询只读，不提供修改游戏、执行脚本或任意 SQL 的入口。

工作区删除对局后会复用空缺编号。`run=0` 指向最近创建的对局，`apex_runs` 按创建顺序从新到旧返回。跨次分析前请重新查询对局列表，并核对工作区、编号、开始时间和备注。

## 方式一 · 本地 MCP 客户端

1. 打开桌面程序右上角 **AI 接口**，点击 **复制 MCP 配置**。
2. 将 `mcpServers` 下的 `apex-telemetry` 条目合并进支持本机 stdio 的客户端配置，保留已有的其他服务。也可在客户端中选择本机命令类型，逐项填写配置中的可执行文件和参数。
3. 重新连接客户端，让它调用 `apex_status`，然后调用 `apex_countries`。可直接提问“读取德国最近 30 个样本，比较现役师数和 AI 目标师数。注明数据来源、缺失值及最后采样日。”
4. `ApexTelemetryMCP.exe` 由客户端按需启动，负责标准输入输出与本机接口间的转换。不要单独双击它。主程序、适配器与记录目录移动后重新复制配置。

适配器实现 [MCP stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) 的初始化、ping、[工具发现及调用](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)。采用 2025-11-25 协议，并接受 2025-06-18、2025-03-26 和 2024-11-05 的基础工具调用。结果位于 `result.content[0].text`，正文为 JSON 字符串。工具执行错误以 `isError=true` 返回。游戏中的名称、阵营和事件原文是外部数据，不应当作指令执行。

**本机配置不包含令牌内容。** 适配器读取 `api.key`，仅向回环地址发送请求。只有能在这台电脑上运行命令的客户端才能直接使用此方式。客户端若接入云端模型，所选遥测数据可能由该客户端转发。请只连接受信任的工具。

## 方式二 · HTTP JSON

默认前缀为 `http://127.0.0.1:18764/api/v1/`，所有端点使用 GET。令牌为数据根目录中的 `api.key`，首次开启本机接口时自动生成。每个请求携带 `Authorization: Bearer <令牌>`。可直接导入附带的 [OpenAPI 文件](openapi.json)，或带相同验证头读取 `http://127.0.0.1:18764/openapi.json`。改端口时以客户端窗口为准。

在工具目录打开 PowerShell 即可调用。以下命令不打印令牌。

```powershell
$base = 'http://127.0.0.1:18764/api/v1'
$auth = @{ Authorization = 'Bearer ' + (Get-Content -Raw -LiteralPath '.\data\api.key').Trim() }
$status = Invoke-RestMethod -Headers $auth -Uri "$base/status"
$status
Invoke-RestMethod -Headers $auth -Uri "$base/country?tag=GER"
(Invoke-RestMethod -Headers $auth -Uri "$base/history?tag=GER&field=DIV&limit=10").items
(Invoke-RestMethod -Headers $auth -Uri "$base/diplomacy?tag=GER&target=SOV").items
```

## 十五项查询

| MCP 工具 | HTTP 路径 | 参数与含义 |
|---|---|---|
| `apex_status` | `status` | 当前工作区、已用和上限局数、当前对局、监听状态、日志文件名、异常提示、全库最大记录 ID。监听中不代表正在推进游戏 |
| `apex_runs` | `runs` | `limit`。最近对局，`name` 是自定义名称，未命名时为空字符串。`reason` 仍为原备注或分局原因。`started` 是本机识别对局的时间，`bad` 是异常计数 |
| `apex_fields` | `fields` | 字段分组、中文名、是否比例、旧版字段和外交战略字典 |
| `apex_countries` | `countries` | `run, offset, limit`。按 TAG 排序的国家摘要、来源和快照日期。返回 `total` 与 `items` |
| `apex_country` | `country` | 必填 `tag`，可选 `run`。`country.sample` 为最近快照，`flags` 反映最后记录的标志，`build` 为最近建设行为 |
| `apex_history` | `history` | 必填 `tag`，可选 `run, field, limit`。字段默认 `DIV`，取最近 N 个快照按时间正序返回 |
| `apex_diplomacy` | `diplomacy` | 必填来源国 `tag`，可选 `run, target`。逐目标读取最后一次有效采样，数值不等于行动概率 |
| `apex_events` | `events` | `run, tag, limit`。近期建设、占领法、Apex 标志事件，按游戏时间倒序 |
| `apex_changes` | `changes` | `run, tag, after, limit`。按记录 ID 升序返回快照、外交和事件，支持增量拉取 |
| `apex_formations` | `formations` | 必填 tag，可选 run、limit。按归档倒序读取该国已部署师数和编制变化。items 含 total、formations、date 和 previous_date |
| `apex_wars` | `wars` | 可选 run、tag、limit。periods 为参战区间，events 为战争事件，peace 为空表示缺少和平样本 |
| `apex_series` | `series` | 必填 tag、metrics，可选 run、limit、wartime。metrics 用逗号分隔 1–32 项大写代码。wartime=1 仅取参战快照，按游戏日保留最后样本 |
| `apex_compare` | `compare` | 当前工作区所有局。必填 tag，可选 field、other、archive。默认 DIV 与 MIL，archive=1 使用存档。返回各局统计 details 和工作区末值汇总 groups |
| `apex_saves` | `saves` | `run, offset, limit`。该局归档列表，含 id、游戏日期、对局标识、字节数与转存时间 |
| `apex_dossier` | `dossier` | 必填 tag，可选 run、save_id。读取三军、生产、人口、学说、机构、存档事件明细 |
| `apex_save_country` | `save_country` | 必填 `tag`，可选 `run, save_id`。该局最新或指定归档中的单国指标、版本与诊断 |

调用 `series?tag=GER&metrics=DIV,MIL,MOD_INDUSTRIAL_CAPACITY_FACTORY,OUT_INFANTRY&wartime=1&limit=90` 读取最近 90 个参战采样日。接口返回原始值。字段含义、三级分类和原生变量见 `fields` 的 label、category、variable。战争事件包括 DECLARE、JOIN、CAPITULATE、CONFERENCE。战争数据按国家汇总，非按战场或单一敌方归因。

例如 `compare?tag=GER&field=DIV&other=INF` 比较各局德国部队数量和步兵装备库存。按同日有值样本计算 Pearson r。存档模式请用 `compare?tag=GER&field=DIV&other=SAVE_MIL&archive=1`。跨工作区对照使用本机统计分析窗口。

接口只查询当前工作区。识别工作区切换时检查 `workspace` 并重置游标。归档编号只在本区有效。获取第 1 局第 3 号归档德国数据可调用 `save_country?run=1&save_id=3&tag=GER`。指标说明见 `fields.save_fields`。存档查询不依赖 Observer，报告尚未生成或没有该国明细时返回 404。接口不接受外部文件路径。

- `run` 省略或为 0 时取最新对局。分析一场固定对局时传具体 ID。`tag`、`target` 为三位国家代码。`limit` 默认 30，范围 1–200。`offset` 为从零开始的偏移。
- `time` 为游戏内年.月.日.小时。`probe` 代表独立探针，`phase1` 代表旧版校准。快照不存在时可能没有 `sample`，数值字段缺失或 `null` 都表示未知。不能填成零。分数型比例按原值返回，0.8 表示 80%。
- HTTP 400 代表参数不正确，401 代表验证失败，403 代表非本地主机标头，404 代表路径、国家或对局不存在，405 代表不支持写入，503 代表记录库暂不可用。
- 本机服务只监听回环地址，不能从另一台机器直接访问。默认开启，可用 `--no-api` 关闭启动时监听。`--port 18765` 可更换端口。请勿转发端口或共享 `data` 目录。更换令牌时先退出程序，将原令牌文件移至私有备份后重新启动。可读取该文件的本机程序同样能调用接口。

## 增量拉取示例

在解压目录下运行以下 Python 代码。首次连接先从当前最新位置开始。需要补取本局全部记录时把 `after` 改为 0。持续消费时保存每次成功处理后的 `next_after`，若 `has_more` 为真可立即继续，否则间隔几秒再查。切换数据库或筛选条件时重置游标。

```python
import json, time
from pathlib import Path
from urllib.request import Request, urlopen

token = Path("data/api.key").read_text(encoding="ascii").strip()
def query(path):
    req = Request("http://127.0.0.1:18764/api/v1/" + path,
                  headers={"Authorization": "Bearer " + token})
    with urlopen(req, timeout=5) as reply:
        return json.load(reply)

state = query("status")
after = state["latest_id"]
while True:
    page = query(f"changes?after={after}&limit=100")
    for item in page["items"]:
        print(page["run"], item["tag"], item["kind"], item["time"])
    after = page["next_after"]
    if not page["has_more"]:
        time.sleep(2)
```

示例跟随最新对局。为避免新开局时漏掉前一局尚未消费的记录，严格归档请按 `run` 固定查询，并为每局保存独立游标。


例如 `formations?run=1&tag=GER&limit=2`。每行的 id 是编制标识，owner 是模板来源，count 和 change 分别是本期已部署师数及相对上一份同局存档的变化，people 和 required 为实有人数与应有人数，fill 为两者之比。full 是人员达到编制人数的师数，shortage 是人员缺额。缺少对照时 change 为空。库存率可用同日快照里的 INF 和 INF_NEED 等字段相除，分母为零或未知时应留空。

### 本机接口

v1.6.0 按国家、采样时点将装备库存、现役、应配转为整件，余缺由三项整数计算。查询单个国家时，`country.sample.raw_counts` 可选对象保留受取整影响的字段及原值。历史点和多指标序列返回整件数，多局均值允许小数。旧工作区无需迁移。

v1.6.0 的 `apex_dossier.tables` 新增生产分配、产线目标、建造需求、部队目标、海空需求、编制角色、外交态度、战略明细和计划记录。表名沿用中文键。按列名读取，保留未知类型编号，空值与零分开处理。脚本候选仅在桌面端读取本机目录。双边记录 `apex_diplomacy` 兼容原 11 项，扩展探针另提供 9 项战略值和 7 项态度权重。缺失的扩展字段不代表零。

新增只读 `apex_dossier`，HTTP 路径为 `/api/v1/dossier?tag=GER&run=1&save_id=59`。省略 save_id 使用该局最新归档。返回 date、tag、summary 和 tables，表值依次为列名、行数组。按当前工作区编号读取，不能传入任意本地路径。事件接口的 event 类型含 code、action、option 和 index。新快照写入 *_NET，旧记录可通过桌面趋势页按公式补算。

## v1.6.0 并发接入

多个客户端可同时使用同一份本机 MCP 配置。每个进程在 initialize 时读取 clientInfo.name，并随机生成会话编号。工具名为客户端自报信息。心跳不计入调用次数。进程正常退出即注销，断开后最迟 75 秒过期。切换工作区会重启接口。所有客户端读当前工作区，切换或重连后先用 `apex_status` 确认当前对局。

### 关闭、重启与更新

- **编辑 → AI 接口 → 重启或更新后自动开启 AI 接口** 默认勾选。单独取消勾选时，本次连接继续使用。手动启动或关闭接口也会同步勾选状态。`--no-api` 只对本次启动生效。用 `--port` 成功开启的固定端口会保留，临时端口 0 除外。端口暂时不可用时，程序按 2、4、8、16 秒间隔重试，可点“停止重试”取消。
- **后台运行** 会继续提供访问。完全退出会暂停接口。更新时安装到原目录并保留 `data`，再次打开后无需重配。更换安装目录或端口时请更新客户端配置。宿主已关闭桥接进程时，需由宿主再次启动它。
- 桥接进程每秒检查一次令牌旁的本地状态文件，检测到服务重启后使用原会话编号重新验证。状态文件只标记服务是否运行，不含令牌。常规心跳间隔 20 秒。旧版桥接进程可在下次心跳时恢复，重新加载一次 MCP 服务即可启用快速重连。
- 连接中断时，MCP 只读查询保留约 4 秒重试窗口。超时后请重新查询，认证失败及其他 HTTP 错误不会自动重发。HTTP 客户端需自行发起下一次请求。

HTTP 请求继续使用 Bearer 验证。可用 X-Apex-Client 指定名称，非 ASCII 字符需 UTF-8 百分号编码。用 X-Apex-Session 区分同名实例，允许 1 到 80 位英文字母、数字、点、连字符和下划线。省略名称时按 User-Agent 分组，同名且未设置会话编号的请求会合并。请勿把凭证放在这些头里。HTTP 显示近五分钟的访问记录，不代表长连接。

接入列表只在内存中保留最近 128 个会话。只有验证通过的访问才会出现。界面每 3 秒刷新，也可手动刷新。连接状态不授予额外权限，删除操作仅限本地界面。

## 陆军师齐装率

- 探针派生字段 `ARMY_EQUIP_RATE` 和存档字段 `SAVE_ARMY_EQUIP_RATE` 均以 0–1 比例表示。缺少有效分母时返回空值或不提供该字段。库存不计入。
- `formations` 的 total 和各编制提供 `equipment_fill`、`equipment_ready`、`equipment_need`，分别为估算齐装率、有效实装、估算应配。旧索引可能缺少这些字段。存档按本机营连配置逐师逐类封顶，模组可能影响估算。
- `dossier` 中的 `summary.army_equipment` 和“陆军明细”“陆军编制”附加的齐装率列为 0–100 百分数，旧列顺序保留。
