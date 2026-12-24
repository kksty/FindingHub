# FindingHub 协作台账

在仓库根目录运行 `docker compose up -d --build --wait`，打开[工作台](http://127.0.0.1:18766)。

|用途|用户名|本机默认密码|配置项|
|---|---|---|---|
|平台管理员|admin|`FindingHub_2026!`|ADMIN_PASSWORD|
|PostgreSQL|postgres|`HubDB_2026!`|POSTGRES_PASSWORD|

数据库名 postgres，容器内地址 db:5432。默认不映射数据库端口。默认密码仅限本机开发。团队部署前，请将 .env.example 复制为 .env（已有文件直接编辑），为两项设置不同的强密码。包含 $ 或 # 的值请使用单引号。保存后执行 `docker compose up -d --wait`，已有数据库也会同步密码，无需删除卷。不要提交 .env。

使用账号密码登录。Web 会话有效期 12 小时。管理员在「平台设置 → 用户管理」创建账号，在「项目设置 → 项目成员」添加或移除成员。项目内成员统一读写。原有只读成员升级后也能写入，升级前请核对成员列表。以前仅凭令牌使用的账号需要管理员重置密码。只有内置 admin 可授予或收回管理员权限。其他管理员可以访问所有项目、管理普通账号和安排备份。密码、权限变更或停用将结束该用户的现有会话。

## 首选项目级 Skill

进入「平台设置 → Agent 接入」，下载项目级 Skill，将压缩包里的 .agents 目录解压到独立的 DSH 报告工作区。在报告目录运行 `python .agents/skills/findinghub/scripts/hub.py login`，仅首次在终端输入密码，升级旧版后需重新登录一次。Skill 授权无固定到期时间，可在「平台设置 → Agent 接入」撤销。不要将密码发到对话中。新建报告会话，说「Hub 帮助」即可查看[使用指南与对话示例](backend/skill_package/findinghub/references/guide.md)。也可以直接问「列出我能访问的 Hub 项目」。一个工作区可以使用同一账号的所有授权项目。代码工作区无需安装，也无需全局 MCP。参见[安装步骤、项目边界与登录说明](README.md#项目级-skill)。

## 漏洞写作流程

**团队交接**　管理员可在「待领取」直接勾选记录并点「分配给成员」。撰写人可勾选自己已领取的未写项，点「转交给成员」。结合成员当前未写数量选择接手人，填写交接说明。接手人可以从「转交给我的未写项」继续处理。升级前的旧转交请从「我领取的未写项」查看。

**交给 Agent**　勾选待领取项后点「领取并生成 Agent 清单」。已领取项可直接预览清单。清单使用领取后的版本号，不含正文或附件。更新工作区的 Skill 后，也可以说「查看转交给我的未写项，列出下一步，先不改状态」。

在指定文件夹下登记漏洞时，表单会预填当前路径。保存前可以改选其他文件夹，也可以清空路径移至「未分类」。按上级文件夹筛选时，列表会包含子目录中的记录。

编辑漏洞时，可在「已有附件」中移除文件，保存前可撤销。要替换正文引用的插图，先移除旧文件，再添加相同相对路径的新文件。旧版本和已锁定的报告仍保留原附件。恢复历史版本会一并恢复当时的正文、附件、文件夹、关联资产等资料。

如果保存时网络中断，请保留当前表单并直接重试。同一份未修改的表单会复用原请求编号。关闭表单或刷新页面后，请先查找已登记的记录，避免重复录入。

打开「漏洞池 → 新手指南」查看具体步骤。顶部的「待领取」「已领取」「已写待交付」「已交付」展示全项目常规报告进度，点击即可查看对应记录。下方的「我领取的未写项」「疑似重复」「待复测」等是可以重叠的筛选条件。

在「漏洞池」填写标题、正文或上传附件，任选一项即可。证据可选。来源、通报与复测默认折叠，不要求填写风险等级。在「待领取」选择漏洞，写完由 Agent 自动登记一份报告记录，无需手动建批次。未写项留在「我领取的未写项」，可归还或转交，管理员可说明理由批量回收。满 7 天未写时提示，不自动归还。实际交给客户后直接登记「已交付」，无需单独登记审核。已写条目刷新版本必须主动操作。参见[批次对话和提醒示例](README.md#agent-如何登记写作进度)。

可选通报仅记录截止时间及实际通报时间。队列区分未来 48 小时临期与逾期。不会自动发送通知或改变报告排期。

## 可选的 MCP 接入

如需跨工作区使用 MCP，可用[网页一键生成配置](README.md#可选的-mcp-接入)，保存后由客户端自动加载。以下是手动配置方式。

业务 MCP 使用 Streamable HTTP，地址为 `http://127.0.0.1:18766/mcp`。客户端通过 HTTP Basic 提交 UTF-8 账号密码，填写 X-Client 区分客户端。Base64 不提供加密，支持 HTTP 和 HTTPS，远程推荐 HTTPS，HTTP 仅用于可信网络，禁止记录请求头、正文和传输 URL。[Cordis 示例](examples/findinghub.cordis.yml) 使用 FINDINGHUB_USERNAME 和 FINDINGHUB_PASSWORD。管理操作见[本地管理 MCP](docs/CONTROL.md)。

在「项目设置 → 设为默认项目」保存个人偏好。Agent 可以创建项目，长期使用时先取 get_context.default_project_id，后续业务请求仍需传 project_id。写报告前用 check_evidence 检查固定批次或选中的漏洞。

1. 调用 get_context、list_projects 确认身份与项目。使用 search_findings 按 source_ref 查重。
2. 本地拆分混合资料。只上传授权片段。参考[虚构记录](examples/fixture.json)，补充 project_id 和唯一 idempotency_key 后调用 create_finding。
3. 附件先调用 prepare_upload，按返回的同源路径 PUT 原始字节，无需发送密码。complete_upload 成功后将 ID 放入 attachment_ids。路径用正斜杠。
4. 新会话用 queue=available 查询待领取项，queue=claimed 查询本人未写项。claim_finding 传 finding_id 与 expected_version。用领取后的版本调用 export_findings，再轮询 get_export 取材。完成后用 record_written_report 登记实际写入的条目。
5. 个人工具在本地生成成品。成功后才标记为「已写」（drafted）。项目成员确认交付后传 delivered 和 confirm=true。通报时间单独登记。

[接口对应表](docs/API.md) · [部署、备份与回滚](docs/OPS.md) · [验收记录](docs/STATUS.md)

## 自动验收

准备 Python 3.14 虚拟环境、Node 24 或更高版本、Docker。安装 `pip install -r requirements.txt`。Windows 使用本机 Chrome，Linux 执行 `python -m playwright install --with-deps chromium`。运行 `python verify.py`，测试会启动临时 PostgreSQL 实例与 18765 端口上的服务。

