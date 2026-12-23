# FindingHub 协作台账

使用 Docker Compose 和 Linux 容器。在仓库根目录运行以下命令。

```sh
docker compose up -d --build --wait
docker compose exec hub python -m backend.db
```

第二行仅首次执行，在私人终端显示一次管理员 Web 令牌。请妥善保存，30 天内到设置签发替代令牌并撤销旧令牌。打开[工作台](http://127.0.0.1:18766)，登录后新建项目。管理员可在设置创建用户，项目负责人通过用户 ID 添加成员。新用户凭自己的 Web 令牌登录。

## 接入 Agent

在设置签发 write 或 read 令牌。客户端使用 Streamable HTTP，地址为 `http://127.0.0.1:18766/mcp`，请求头为 `Authorization: Bearer <令牌>`。远程部署先配置 HTTPS 反向代理，并禁止记录请求头、正文和传输 URL。DSH 可复制 [Cordis 示例](examples/findinghub.cordis.yml)，替换地址并通过环境变量 FINDINGHUB_TOKEN 注入令牌，再运行 `dsh web --patch ./examples/findinghub.cordis.yml`。未实测 DSH。

1. 调用 get_context、list_projects 确认身份与项目。使用 search_findings 按 source_ref 查重。
2. 本地拆分混合资料。只上传授权片段。参考[虚构记录](examples/fixture.json)，补充 project_id 和唯一 idempotency_key 后调用 create_finding。
3. 附件先调用 prepare_upload，按返回的同源路径 PUT 原始字节，不携带长期令牌。complete_upload 成功后将 ID 放入 attachment_ids。路径用正斜杠。
4. 新会话按 mine=true、unclaimed=true 查本人未安排且无人认领的库存。claim_finding 传入 finding_id 与 expected_version。用 create_report 锁定版本，再通过 export_report、get_export 获取下载地址。同源下载需要认证。核对 manifest.json 和 missing。
5. 个人工具在本地生成成品。成功后才更新为 drafted，审核后更新为 reviewed。项目负责人确认交付后传 delivered 和 confirm=true。通报时间单独登记。

[接口对应表](docs/API.md) · [部署、备份与回滚](docs/OPS.md) · [验收记录](docs/STATUS.md)

## 自动验收

准备 Python 3.14 虚拟环境、Node 24 或更高版本、Docker。安装 `pip install -r requirements.txt`。Windows 使用本机 Chrome，Linux 执行 `python -m playwright install --with-deps chromium`。运行 `python verify.py`，测试会启动临时 PostgreSQL 实例与 18765 端口上的服务。

