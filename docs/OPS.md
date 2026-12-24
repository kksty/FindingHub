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

数据库、Web 和备份服务均使用 `unless-stopped`，Docker 启动后会恢复未手动停止的容器。内置 admin 在首页可以看到仍使用默认密码的配置项。管理员首页同时提示备份失败、关闭和服务失联。

默认只监听本机 18766。密码通过根目录 .env 配置，见[快速开始](../README.zh-CN.md)。数据库容器首次健康检查通过本地套接字同步 postgres 密码，随后验证 TCP 登录。pg 卷保存 PostgreSQL 17 数据，files 卷保存以 UUID 命名的原件。保留两个数据卷。部署团队实例时配置 HTTPS、限制到可信网络、设置上传大小和请求速率、关闭代理访问日志，并在代理层限制请求体。不要把内部数据库端口或文件卷公开。Web 会话由 HttpOnly Cookie 保存，12 小时有效。REST 和 MCP 可通过 HTTP Basic 使用账号密码。控制接口需要先登录。升级后旧凭据失效，原只读项目成员获得写权限，必要时由管理员移除。没有密码的旧账号由管理员重置。

## 升级已有实例

1. 保存原版本代码、镜像及私密的 .env。先确认有足够空间存放数据库、附件副本与压缩包。数据库用户需能安装 pg_trgm 扩展。默认 Compose 已满足。
2. 更新代码后从仓库运行 PowerShell 命令 `./upgrade.ps1`。脚本先验证配置和构建镜像，再停止应用与备份服务，用 PostgreSQL 17 客户端备份旧库与附件。备份失败会尝试启动原应用，并中止升级。首次安装直接使用 `docker compose up -d --build --wait`。
3. 成功生成 backup/upgrades/pre-upgrade-*.tar.gz 后，脚本启动新版本，执行 Alembic 迁移并检查 /health。004 为旧记录回填大小写折叠的标题、正文和编号，建立 GIN 三元组索引并保存导入进度和默认项目。005 保存备份计划。006 将旧的 reviewed 条目和对应视图筛选转为 drafted，保留历史操作，不自动标记交付。007 按历史修订中最近一次领取或转交时间补齐 claimed_at，不改变归属或报告进度。已下载的项目 Skill 可重新下载覆盖以刷新接口说明。大库需预留回填时间。
4. 检查登录、项目、附件和备份状态。若升级后异常，保留现场，用原代码和对应升级前备份恢复到另一套空实例，验证后切换。不要在生产库执行 downgrade。

## 自动备份

全平台共用一份备份计划，自动和手动备份均涵盖所有项目（含归档项目）、平台账号与权限、操作记录和附件。切换项目不影响备份范围。

管理员在「平台设置 → 自动备份」开启或暂停，设置每 1 至 3650 天一次、保留 1 至 100 份。默认首次启动即执行，以后每 24 小时一次，保留 3 份。服务每 15 秒检查一次，到期或手动请求会生成一个 tar.gz 包。失败后 5 分钟重试。手动执行成功也会重置周期。日志用 `docker compose logs backup` 查看。

宿主机备份根目录默认为服务器部署目录下的 backup，可在 .env 设置 BACKUP_ROOT 后重建 backup 服务。网页可指定一级子目录，默认 daily。每次成功后只轮换当前子目录中符合系统命名规则的定期与手动包。换目录不清理旧目录。upgrades 专用于升级包，需另行管理。挂载目录请限制访问，压缩包未加密，建议另存加密的异地副本。不要把数据库卷或附件卷用作备份目录。

打包时短暂锁定项目表以同步数据库与原件，复制完成后释放锁再压缩。包内含 hub.dump、files、revision.txt 和 SHA256SUMS。排除会话表数据、临时上传和可再生成的导出包。备份不包含 .env。保留独立的配置副本。

## 隔离恢复

在同版本的单独工作目录准备 .env 和压缩包。指定新 Compose 项目名、独立 BACKUP_ROOT 和空数据卷，先处理端口冲突。以下为 Bash 示例，restore 目录需为空，使用可信备份。

```sh
set -eu
export COMPOSE_PROJECT_NAME=findinghub-restore
mkdir restore
tar -xzf "$ARCHIVE" -C restore
(cd restore && sha256sum -c SHA256SUMS)
docker compose up -d --wait db
docker compose cp restore/hub.dump db:/tmp/hub.dump
docker compose exec -T db pg_restore -e -U postgres -d postgres /tmp/hub.dump
docker compose build hub
docker compose run --rm --no-deps --user root -v ./restore/files:/restore:ro hub sh -ec 'cp -R /restore/. /app/data/ && chown -R 10001 /app/data'
docker compose up -d --wait hub
```

检查记录数、批次版本和附件摘要，登录后确认备份计划，再启动备份服务。恢复点可能保留正在执行的状态，备份服务启动后会重新判断。项目内普通读写共用成员权限，数据库中保留旧角色值的记录会在后续保存时归一化。
