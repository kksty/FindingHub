# FindingHub 协作台账

在仓库根目录运行 `docker compose up -d --build --wait`，打开[工作台](http://127.0.0.1:18766)。

|用途|用户名|本机默认密码|配置项|
|---|---|---|---|
|平台管理员|admin|`FindingHub_2026!`|ADMIN_PASSWORD|
|PostgreSQL|postgres|`HubDB_2026!`|POSTGRES_PASSWORD|

数据库名 postgres，容器内地址 db:5432。默认不映射数据库端口。默认密码仅限本机开发。团队部署前，请将 .env.example 复制为 .env（已有文件直接编辑），为两项设置不同的强密码。包含 $ 或 # 的值请使用单引号。保存后执行 `docker compose up -d --wait`，已有数据库也会同步密码，无需删除卷。不要提交 .env。

首次密码登录自动建立管理员。需要通过 Agent 管理账号、项目成员和令牌时，按[管理 MCP 指南](docs/CONTROL.md)单独配置本地连接。网页登录会话有效期 12 小时。打开「设置 → 用户管理 → 新建用户」，为每位成员创建独立账号和密码。项目负责人在「设置 → 项目成员」分配负责人、贡献者或只读权限。成员用账号密码登录，可在「账号与令牌」自行改密。旧账号仍支持 Web 令牌登录。普通用户改密、管理员重置密码或停用账号都会撤销该账号的所有令牌。更换 .env 管理员密码后，独立签发的管理员令牌需单独撤销。

## 漏洞写作流程

在「漏洞池」登记自由文本或原始附件。来源、通报与复测默认折叠，不要求填写风险等级。通过「我的库存」筛选本人提交或发现且尚未安排、无人认领的漏洞。跨页选择后可以整批认领，组批前核对编号、标题、版本和写作负责人。在「报告批次」中拖动排序，导出原件用于本地写作。生成失败时保留原状态。将写进报告的漏洞标记为「已写」。审核通过后标记为「已审核」。实际交给客户后，负责人再登记「已交付」。已写条目刷新版本必须主动操作。

可选通报仅记录截止时间及实际通报时间。队列区分未来 48 小时临期与逾期。不会自动发送通知或改变报告排期。

## 接入 Agent

在设置签发 write 或 read 令牌。客户端使用 Streamable HTTP，地址为 `http://127.0.0.1:18766/mcp`，请求头为 `Authorization: Bearer <令牌>`。远程部署先配置 HTTPS 反向代理，并禁止记录请求头、正文和传输 URL。DSH 可复制 [Cordis 示例](examples/findinghub.cordis.yml)，替换地址并通过环境变量 FINDINGHUB_TOKEN 注入令牌，再运行 `dsh web --patch ./examples/findinghub.cordis.yml`。已通过 DSH 0.3.0-rc.4 的 Cordis 插件联调，未运行外部模型或私人模板。

1. 调用 get_context、list_projects 确认身份与项目。使用 search_findings 按 source_ref 查重。
2. 本地拆分混合资料。只上传授权片段。参考[虚构记录](examples/fixture.json)，补充 project_id 和唯一 idempotency_key 后调用 create_finding。
3. 附件先调用 prepare_upload，按返回的同源路径 PUT 原始字节，不携带长期令牌。complete_upload 成功后将 ID 放入 attachment_ids。路径用正斜杠。
4. 新会话按 mine=true、unclaimed=true 查本人未安排且无人认领的库存。claim_finding 传入 finding_id 与 expected_version。用 create_report 锁定版本，再通过 export_report 创建导出任务，轮询 get_export，状态为 ready 时获取下载地址。同源下载需要认证。核对 manifest.json 和 missing。
5. 个人工具在本地生成成品。成功后才标记为「已写」（drafted），审核后更新为 reviewed。项目负责人确认交付后传 delivered 和 confirm=true。通报时间单独登记。

[接口对应表](docs/API.md) · [部署、备份与回滚](docs/OPS.md) · [验收记录](docs/STATUS.md)

## 自动验收

准备 Python 3.14 虚拟环境、Node 24 或更高版本、Docker。安装 `pip install -r requirements.txt`。Windows 使用本机 Chrome，Linux 执行 `python -m playwright install --with-deps chromium`。运行 `python verify.py`，测试会启动临时 PostgreSQL 实例与 18765 端口上的服务。

