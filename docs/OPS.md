# 部署与数据恢复

```mermaid
flowchart LR
  Agent -->|Streamable HTTP| MCP
  Web --> REST
  MCP --> Dispatch
  REST --> Dispatch
  Dispatch --> PostgreSQL
  Dispatch --> Files[私有卷]
```

默认只监听本机 18766。密码通过根目录 .env 配置，见[快速开始](../README.zh-CN.md)。数据库容器首次健康检查通过本地套接字同步 postgres 密码，随后验证 TCP 登录。pg 卷保存 PostgreSQL 17 数据，files 卷保存以 UUID 命名的原件。保留两个数据卷。部署团队实例时配置 HTTPS、限制到可信网络、设置上传大小和请求速率、关闭代理访问日志，并在代理层限制请求体。不要把内部数据库端口或文件卷公开。令牌由持有人妥善保管，Web 会话使用 sessionStorage。配额见 .env.example。

业务操作共用 dispatch，在同一 PostgreSQL 事务内检查成员、作用域和版本，项目内写操作获取行锁。迁移 002 将已有项目按成员、漏洞、发现、附件、修订、关联、报告、条目、复测和导出任务拆表。每行使用 JSONB 保存灵活字段，常用查询有专项索引。迁移 003 新增 saved_views 表，按项目和账号存储个人筛选。普通账号的 Argon2id 摘要存于 accounts。导出工作线程以数据库租约领取任务，进程异常退出后最长约一分钟重新领取，下载重新校验身份。令牌、用户、审计和幂等回执单独存表。数据库迁移由启动命令执行。容器健康检查使用 /health。

## 离线备份

以下命令在仓库根目录执行。选择新的备份目录，保证数据库和附件处于同一停写窗口。备份包含敏感内容，须加密并限制访问。

```sh
mkdir backup
docker compose stop hub
docker compose exec -T db pg_dump -U postgres -Fc -f /tmp/hub.dump postgres
docker compose cp db:/tmp/hub.dump backup/hub.dump
docker compose cp hub:/app/data/. backup/files
docker compose start hub
```

## 空实例恢复

在隔离的新 Compose 项目下操作。目标必须是空库与空文件卷，不要覆盖运行中的实例。先用原版本代码。将备份置于 backup 目录。

```sh
docker compose up -d --wait db
docker compose cp backup/hub.dump db:/tmp/hub.dump
docker compose exec -T db pg_restore -e -U postgres -d postgres /tmp/hub.dump
docker compose build hub
docker compose run --rm --no-deps --user root -v ./backup/files:/restore:ro hub sh -ec 'cp -R /restore/. /app/data/ && chown -R 10001 /app/data'
docker compose up -d --wait
```

对照记录数、批次版本和原件 SHA-256。旧令牌会随备份恢复，恢复后核查撤销状态。自动验收在独立测试容器中执行 pg_dump 与 pg_restore 并验证文件副本，未逐行测试上述生产操作命令。

## 升级与回滚

先备份并记录当前提交，检出目标提交，执行 `docker compose up -d --build --wait`。确认健康检查和登录。回滚时使用原提交及匹配的备份恢复到新实例，验证后切换服务。003 的 downgrade 会删除个人视图，002 的 downgrade 会丢失新建账号的密码摘要，初始迁移的 downgrade 会删除业务表，禁止用于生产回滚。
