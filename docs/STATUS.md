# v1 验收记录

在安装依赖后运行 `python verify.py`。本地采用 Python 3.14、Node 26、Chrome、PostgreSQL 17。测试使用独立容器、临时文件和虚构材料。26 个集成测试按场景合并验收项，另有迁移、导出恢复及备份对照检查。

| 编号 | 可复现检查 | 结果与范围 |
|---|---|---|
| T01 | verify.py、Compose 健康检查 | 冷启动、重复迁移及把含测试数据的旧版项目升级到 007，项目结构和内容对照一致 |
| T02 | test_story、test_dsh | 官方 Python SDK 1.30.0 协商 2025-11-25，发现 57 个业务工具，DSH 注册带前缀的工具 |
| T03 | test_story | 从 8 条虚构资料选择后 5 条，检索、审计及 ZIP 不含排除片段。裁剪由客户端完成 |
| T04 | test_story | 重试返回相同回执，变更参数冲突 |
| T05 | test_race | 两用户并发认领仅一次成功，旧版写入拒绝 |
| T06 | test_merge | 合并降低唯一漏洞数，保留贡献，撤销后恢复 |
| T07 | test_story | 重新连接后库存数量为 5、4、2，独立导出 |
| T08 | test_story、verify.py | 同名中文路径分别恢复，原图字节与摘要核对 |
| T09 | test_ticket_and_batch、test_boundaries | 错误字节数后重试、过期链接、缺图清单、预览不入库 |
| T10 | test_story | 本地写作进程失败保留计划，写出虚构报告后登记已写并依次推进，只有确认交付计入交付 |
| T11 | test_story | 编辑原文后按旧批次导出固定版本 |
| T12 | test_story、test_accounts、test_admin_login | 非成员、移除成员、成员统一读写、禁用、改密、撤销凭证 |
| T13 | test_browser、test_story | 非本机 HTTP 页面上传附件、原始脚本按纯文本呈现，拒绝越界路径。平台不解析执行原文命令 |
| T14 | test_browser、test_web_team | REST 建记录、MCP 修改、Web 查询，独立浏览器间共享项目 |
| T15 | verify.py | pg_dump 与 pg_restore 到第二个数据库，检查项目、账号、个人视图、7 个文件摘要、批次修订引用及过期导出任务恢复 |
| T16 | tests/clients/bridge.mjs | DSH 0.3.0-rc.4 的实际 Cordis、工具注册和 MCP 插件在两个独立上下文写入、搜索、取回，选一条回写已写状态并核对其他条目不变，切换至 JS SDK 1.32.3 读取 |
| T17 | test_ticket_and_batch、test_race | 仅附件、自由文本均可登记，无强制风险等级 |
| T18 | test_boundaries、test_batches | 通报与常规排期分离，复测可多次追加，批次可退回及取消 |
| T19 | test_markdown_refs_and_versions、test_merge_preview_conflict | 引用式插图、手工缺件、恢复旧版、合并目标并发修改 |
| T20 | test_private_views、test_web_team | 个人视图跨刷新、成员隔离、版本冲突、项目时区筛选 |
| T21 | test_duplicate_review | 候选依据排序、跨成员审核、反向排除、归档保护与项目权限 |
| T22 | test_report_rounds、test_direct_delivery | 已写直接交付、部分交付与未确认拦截、已交付后重新安排写作、按批次查询、重复更新拒绝、批量时区转换 |
| T23 | test_control_agent、test_admin_login | 无网页登录、建账号、建项目、批量登记与按条回写，本地 stdio 的 7 个管理工具发现、项目成员版本检查、会话注销、权限隔离 |
| T24 | test_imports、test_import_targeted_retry_and_provenance、test_default_archive、test_web_team | 预览、批内重复、缺件、断点、幂等重放、失败修正、默认项目、检索更新和操作来源 |
| T25 | test_accounts、test_web_team、verify.py | 管理员授权与撤销、备份计划、定期与手动备份轮换、恢复压缩包并验证原件 |
| T26 | test_mcp_config_download | 通过测试域名的 HTTP 页面下载项目级 Skill 与 DSH、Codex、Claude Code 配置，检查错误密码、配置字段和 MCP 身份。安装了 DSH CLI 时另用隔离的 DSH_HOME 验证配置加载。 |
| T27 | test_workspace_skill | 个人 Skill 包排除凭据，登录、默认台账和显式切换、证据检查、原件上传下载、导出、注销。安装 Windows npm 版 DSH 时额外验证独立代码和报告目录的 Skill 发现范围。 |
| T28 | test_optional_evidence_and_batch_versions | 仅标题与纯文字、批次版本差异、并发换版拦截、无附件交付及分阶段统计 |
| T29 | test_pool_handoff、test_stale_claim_scope、test_browser、test_web_team、test_workspace_skill | 待领取、部分写完、超时提醒、改派与回收、旧计划移出、网页版和 Skill 直接登记报告 |

## 边界

- DSH 测试使用实际插件直接调用工具，没有向外部模型发送数据。完整 DSH Web 对话、私人报告 Skill、个人自定义报告模板及公网 HTTPS 环境未联调。
- 测试验证关键流程，未覆盖所有浏览器尺寸、每个角色的每个按钮或大规模并发压测。项目内写入由行锁串行化，部分筛选在应用中完成。
- 附件采用本地私有卷。识别 Markdown 内联和引用式本地插图，其他缺件可通过 missing 显式补充。
- 仅在项目成员层面隔离。未引入计费、租户订阅或修复工单。仓库许可证由所有者决定。
