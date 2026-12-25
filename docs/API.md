# REST 与 MCP 对应表

报告工作区优先使用[项目级 Skill](../README.md#项目级-skill)。登录后 POST /api/v1/skill/download 下载 ZIP，请求无需指定项目。包内 operations.json 提供下表业务接口的参数，不含控制面接口。Skill 读取 get_context、list_projects 后按用户选择传 project_id，仅在未指定时使用默认项目。审计客户端名为 rest/FindingHub-Skill。

所有业务路由使用 POST 和 JSON。业务接口使用 HTTP Basic 或登录后的 HttpOnly Cookie，客户端可发送 X-Client 名称。请求体与 MCP 同名工具一致，字段见 [OpenAPI](http://127.0.0.1:18766/docs)。成功返回 request_id，业务错误返回 code、message、retryable 与 request_id。MCP 错误设置 isError。

|MCP|REST|用途|
|---|---|---|
|get_context|/api/v1/findings/get_context|先查本人 ID、时区、限制与默认项目。只读。仅限授权范围|
|list_projects|/api/v1/projects/list_projects|返回项目 ID 与角色。只读。仅限授权范围|
|get_project|/api/v1/projects/get_project|读取成员和项目约定。只读。仅限授权范围|
|create_project|/api/v1/projects/create_project|新建项目。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|update_project|/api/v1/projects/update_project|修改项目。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|archive_project|/api/v1/projects/archive_project|归档项目。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|restore_project|/api/v1/projects/restore_project|恢复项目。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|search_all_findings|/api/v1/findings/search_all_findings|跨全部可访问项目只读查询。无需 project_id，不接受 report_id。按项目分组，组内按登记时间排序。每条含 project_id、project_name、project_archived 和 timezone。|
|search_findings|/api/v1/findings/search_findings|直接领用查 queue=available，本人未写查 claimed，超7天未写查 stale。按时间和 ID 分页，默认20最多100。mine 表示本人提交或发现且未安排。例 unclaimed=true, report_status=unscheduled。翻页沿用筛选并将 next_cursor 传给 cursor，条件变化时清空 cursor。标签需全部匹配，忽略首尾空格。start 和 end 带时区，左闭右开，结束须晚于开始，不能与 period 混用。period 按项目时区选择 month、week 或 today，queue=incomplete 查询缺少附件的记录。只读。仅限授权范围|
|find_duplicates|/api/v1/findings/find_duplicates|查询同项目未关联的候选，按正文、来源、标题、共同标签、资产、接口、参数、漏洞类型和根因提供依据，默认20最多100。仅提示，需核对后再关联。只读。仅限授权范围|
|set_finding_note|/api/v1/findings/set_finding_note|提交 finding_id、expected_version、expected_note_version 和完整 note，空字符串清空。备注冲突返回 409 note_conflict。|
|batch_set_finding_notes|/api/v1/findings/batch_set_finding_notes|items 每项同单条备注，最多 100 条。支持 dry_run，任一冲突整批回滚。|
|get_finding|/api/v1/findings/get_finding|详情与历史。只读。仅限授权范围|
|list_discoveries|/api/v1/findings/list_discoveries|原始贡献。只读。仅限授权范围|
|list_attachments|/api/v1/findings/list_attachments|附件清单。只读。仅限授权范围|
|list_revisions|/api/v1/findings/list_revisions|修订快照。只读。仅限授权范围|
|list_retests|/api/v1/findings/list_retests|复测记录。只读。仅限授权范围|
|create_finding|/api/v1/findings/create_finding|标题、正文、附件至少提供一项，证据可选。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|update_finding|/api/v1/findings/update_finding|局部编辑并创建修订。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|batch_create_findings|/api/v1/findings/batch_create_findings|items 按单条参数填写，可带 client_ref，默认原子提交。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|batch_update_findings|/api/v1/findings/batch_update_findings|items 按单条参数填写，可带 client_ref，默认原子提交。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|claim_finding|/api/v1/findings/claim_finding|从库中领取未写项。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|release_finding|/api/v1/findings/release_finding|归还未写项并移出常规计划，管理员回收他人认领须填 reason。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|archive_finding|/api/v1/findings/archive_finding|归档。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|restore_finding|/api/v1/findings/restore_finding|恢复。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|assign_finding|/api/v1/findings/assign_finding|本人或管理员转交未写项给项目成员。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|add_discovery|/api/v1/findings/add_discovery|追加原始贡献。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|link_findings|/api/v1/findings/link_findings|记录关联或保留独立。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|merge_findings|/api/v1/findings/merge_findings|从属记录映射至 target_id，先 dry_run 再 confirm。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|undo_merge|/api/v1/findings/undo_merge|撤销映射。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|restore_revision|/api/v1/findings/restore_revision|根据旧版创建修订。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|add_retest|/api/v1/findings/add_retest|追加复测结论。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|prepare_upload|/api/v1/uploads/prepare_upload|取得相对 PUT 地址，仅向同源传输，不发送长期凭证。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|complete_upload|/api/v1/uploads/complete_upload|核对摘要并取得附件编号。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|prepare_download|/api/v1/uploads/prepare_download|申请短期同源下载地址，下载仍需认证。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|export_findings|/api/v1/exports/export_findings|仅打包所选漏洞原件。传入 expected_versions（漏洞 ID 到版本的映射）可阻止取回已变化的资料。需要写报告时由个人 Agent 在本地处理。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|get_export|/api/v1/exports/get_export|轮询状态 queued/running/ready/failed，ready 时返回清单与短期同源下载地址，下载仍需认证。只读。仅限授权范围|
|record_written_report|/api/v1/reports/record_written_report|本地写完直接登记常规报告，不用预建批次。仅传本人已领取且实际写入的编号 ID 和取材时的版本映射，自动记录已写，移出旧常规计划。不交付。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|create_report|/api/v1/reports/create_report|按当前版本原子组批，regular 为常规。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|list_reports|/api/v1/reports/list_reports|列出网页和 Agent 创建的报告批次，含名称、负责人、轮次和各阶段数量 counts。按名称定位后用 id 调 get_report，重名先核对。只读。仅限授权范围|
|get_report|/api/v1/reports/get_report|查批次条目，revision 为固定版本，current_version 为库存当前版本，版本不同时先核对。只读。仅限授权范围|
|add_report_items|/api/v1/reports/add_report_items|纳入记录。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|remove_report_items|/api/v1/reports/remove_report_items|移出未交付记录。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|update_report_items|/api/v1/reports/update_report_items|只更新指定条目。已写 drafted 可直接登记已交付 delivered，需用户明确说明已交付并传 confirm=true。items 例 [{"finding_id":"ID","status":"drafted"}]，refresh=true 刷新版本，条目内 expected_version 可校验库存版本。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|update_report_status|/api/v1/reports/update_report_status|仅登记已发生的进度，依次为已安排 planned、已写 drafted、已交付 delivered。平台不发送报告。用户明确说已交付时可直接从 drafted 更新为 delivered 并传 confirm=true，无需再问一次，退回需理由，可 cancelled。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|export_report|/api/v1/reports/export_report|下载批次中固定版本的原文和附件，不生成报告，不改变交付状态。建议传入批次 expected_version。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|set_default_project|/api/v1/projects/set_default_project|设为本账号的默认项目。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|preview_import|/api/v1/findings/preview_import|预览最多500条 create_finding 参数，支持 client_ref，检查库内和批内重复与缺件。只读。仅限授权范围|
|create_import|/api/v1/findings/create_import|保存待导入记录及来源，随后用 resume_import 分段提交。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|list_imports|/api/v1/findings/list_imports|查看本人最近100个任务，管理员可查看项目所有任务。只读。仅限授权范围|
|get_import|/api/v1/findings/get_import|查看逐行结果和来源。只读。仅限授权范围|
|resume_import|/api/v1/findings/resume_import|继续最多20条待处理记录，使用新幂等键继续下一段。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|retry_import|/api/v1/findings/retry_import|仅重试失败行，items 可用 row 行号和完整新参数修正失败行。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|check_evidence|/api/v1/findings/check_evidence|按需检查引用和已有附件，证据可选，无附件不算缺件。支持漏洞列表或报告快照。只读。仅限授权范围|
|get_activity|/api/v1/findings/get_activity|最近100次操作。只读。仅限授权范围|
|get_statistics|/api/v1/findings/get_statistics|项目库存、贡献与交付数量。只读。仅限授权范围|
|batch_manage_findings|/api/v1/findings/batch_manage_findings|批量 claim 领取、release 归还、assign 转交、archive 归档或 restore 恢复。每项含 finding_id 和 expected_version，改派需 assignee 和 reason，管理员回收他人需 reason。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|list_views|/api/v1/findings/list_views|列出本人在当前项目保存的筛选条件。只读。仅限授权范围|
|save_view|/api/v1/findings/save_view|保存私人筛选。filters 使用 search_findings 参数，不含项目和分页。覆盖时同时传视图 ID 和版本。写入，重试沿用幂等键，冲突后重读。仅限授权范围|
|delete_view|/api/v1/findings/delete_view|删除本人保存的筛选，不删除漏洞。写入，重试沿用幂等键，冲突后重读。仅限授权范围|

POST /api/v1/skill/login 使用账号密码换取长期业务凭据，返回 user 和 credential，响应禁止缓存。凭据通过 hub Cookie 使用，无固定过期时间，不可用于管理接口，当前凭据退出 logout 除外。网页调用 /api/v1/control/revoke_skills 可撤销本人全部长期 Skill 凭据。改密、停用和管理员角色变更也会撤销凭据。旧版 Basic 密码不受撤销 Skill 凭据影响。

POST /api/v1/login 接收 username 和 password，返回 12 小时 Web 会话。[本地管理 MCP](CONTROL.md) 和 Web 控制面使用 Web 身份访问 /api/v1/control/{op}，包括 users、create_user、reset_password、change_password、enable、disable、grant_admin、revoke_admin、backup_status、backup_settings、backup_now、logout、member。新建用户需传 user 和 password。

附件按服务端返回的 /transfer/ 相对路径传输，票据有效期十分钟。get_export 状态为 queued 或 running 时继续轮询，ready 时检查 missing 并下载，failed 时保留原业务状态。

## Web 选择清单

先执行清单中的 preflight 检查材料。复制的 JSON 包含 tool、arguments 和 items。仅允许调用已连接实例的 export_findings 或 export_report。先确认用户意图及项目范围，取回时给 arguments 补上唯一的 idempotency_key。漏洞清单的 expected_versions 必须覆盖全部 finding_ids，批次清单使用 expected_version。版本冲突时重新读取并核对范围，不要移除版本约束重试。下载需要项目权限和有效凭证。

## 并发与个人视图

两种搜索均支持以下条件。不同条件同时满足，默认隐藏已归档和已合并的记录。跨项目时包含可访问的归档项目，日期按各自时区计算。翻页原样传回 next_cursor，不解析或修改它。

| 参数 | 语义 |
| --- | --- |
| keyword | 大小写不敏感的连续文本，默认查编号、标题、正文 |
| full_text | true 时增加标签、metadata 键值、来源引用、原始贡献和关联附件路径，不解析附件内容 |
| all_terms / any_terms / exclude_terms | 字符串数组，各最多 32 项，分别表示全部命中、任意命中、全部排除 |
| linked_ip / linked_host / linked_company | 精确筛选明确关联的 IP、主机名、公司，每个条件传单一字符串，多个条件按记录取交集 |
| asset | 精确 IPv4/IPv6、CIDR、完整域名或 *.example.org（不含根域） |
| port | 1–65535 整数，匹配已记录的显式端口 |

组合词、资产或端口条件自动启用扩展全文。匹配单位为整条记录，多资产记录的主机与端口须回看原文确认对应关系。create_project 支持可选 IANA timezone，默认 Asia/Shanghai。update_project 修改已有项目时区须管理员权限和 expected_version。

项目共享备注最多 2000 字符。create_finding 可传 note。搜索和详情返回 note、note_at、note_by、note_version，未填写时版本为 0。只改备注不改变 version、报告状态或领取资格。追加备注须先读取当前值，再提交拼接后的完整内容。

日期时间以带偏移量的 ISO 8601 传输。按 get_project.timezone 解释项目内的日期和月份，使用 start、end 时先将当地起止时间转换为带偏移量的时间。

合并和关联时传入 expected_target_version 锁定对照记录版本，冲突后重新预览两条记录。save_view 新建时传 name 和 filters，覆盖时同时传 view_id 和 expected_version。filters 使用 search_findings 的条件，排除 project_id、limit 和 cursor。period 与 start、end 互斥，本周从项目当地周一开始。每个账号只能访问本项目内自己的视图。

## 候选与重复审核

`find_duplicates` 传入 project_id、finding_id 和可选的 limit，返回源记录 version、总数 total 以及候选 items。每项包含 id、number、title、version、reasons。优先按除标签外的匹配项数排序，再按共同标签数量和登记时间倒序排列。候选不会自动进入审核队列。

`link_findings` 的 relation 可用 possible、related、recurrence、independent。同一对记录以双方最近一次判断为准。`search_findings` 设置 queue 为 duplicate 返回仍待审核的来源记录，`get_finding` 的 pending_duplicates 列出待核对的目标。current_relations 返回双方当前有效的判断，peer_id 指向另一条记录。原有 relations 字段保留该记录发出的关联。已归档或已合并的记录不能发起或接受新关联。

## 直接从库中领取

管理员可以直接对未领取项调用 `assign_finding` 或批量 `action=assign`。用 `get_project.active_members` 获取启用的项目成员。直接分配时 `handoff.previous_assignee` 为空，接手人无需再次领取。

`queue=incoming` 只返回当前用户接手且仍未写的转交项，是 `queue=claimed` 的子集。支持单项目、跨项目、组合筛选及分页。本人负责的搜索结果含 `handoff`，有交接时包含 `previous_assignee`、`by`、`reason`、`time`。再次转交会更新，归还会清空，编辑和恢复内容版本不改变归属。历史版本升级前没有该标记的记录仍可通过 claimed 查询。交接说明与修订记录对项目成员可见。

`get_statistics.incoming` 为本人转交待办数。`workload` 按负责人账号返回项目内已领取未写数，未出现的成员为 0。归档和合并记录不计入。项目级 Skill 提供只读命令 `hub --project 项目ID inbox [claimed|incoming] [游标]`，默认 claimed，每页最多 100 条。

`search_findings` 的 available、claimed、stale 队列均按当前常规写作状态计算。待领取包含无人领取的未写计划项。claimed 只列本人未写项。stale 指本次领取或转交后满 7 天仍未写，管理员可见全项目。领取时间为 claimed_at。已写条目保留领取人用于追溯。

`batch_manage_findings` 每次最多 100 项，默认整体提交。claim 后用返回的新版本导出资料。release 归还并移出未写常规计划，回收他人时限管理员且每项须填 reason。assign 由领取人或管理员操作，填写项目成员 assignee 和 reason。归还或转入成品后若计划已空，则自动取消并保留历史。

`record_written_report` 传 name、finding_ids、expected_versions、project_id、idempotency_key。仅本人已领取且未写的有效条目可登记，版本必须与取材时一致。一次创建已写报告并返回 id 和 version，重试沿用同一幂等键。实际交付后调用 update_report_status 或 update_report_items。list_reports 返回 created_at 便于按日期定位。

## 按批次核对写作状态

search_findings 未传 report_id 时显示当前有效常规轮次的状态。已交付后开启下一轮，优先显示进行中的轮次。指定 report_id 时按该批次自己的条目状态筛选，包括通报、汇总和复测。update_report_items 的 items 中每个 finding_id 只能出现一次，退回需要非空理由。

## 分段导入

preview_import 接收 items 数组，每行使用 create_finding 的业务字段，可带 client_ref 和正整数 source_row 标记原始行号。对照预览结果后，向 create_import 提交所选 items 和 source。使用返回的 id 作为 import_id 调用 resume_import，直至 pending 为 0。网络错误重放同一幂等键，每个新分段换键。get_import 查看逐行结果。retry_import 不传 items 时取最多 20 条失败记录。传入 items 时仅处理指定的 1 到 20 行，row 为任务内行号，保留原 source_row。修正参数示例为 `{"items":[{"row":2,"content":"补齐材料"}]}`。断点粒度为记录，二进制附件先按原上传接口完成。check_evidence 传 finding_ids 或 report_id，后者根据批次固定版本验证。

## 关联资产

创建、更新和批量导入均可使用以下可选字段。每类最多 32 项，按记录独立维护，不推断三类之间的从属关系。

```json
{"title":"示例记录","asset_ips":["192.0.2.10"],"asset_hosts":["app.example.org","worker-1"],"asset_companies":["示例公司"]}
```

IP 接收单个 IPv4 或 IPv6 地址，主机名使用短名或完整域名，不含协议、端口和路径。主机名转小写并去除结尾的点，公司名称合并空白、匹配时忽略大小写。更新省略某字段时保留该类，传数组替换，传空数组清除。修订记录保留当时的关联。旧记录没有显式关联时返回空数组。

get_finding、search_findings 和 search_all_findings 的记录包含三个数组。用 linked_ip、linked_host、linked_company 查明确关联，沿用项目权限、分页、归档规则和私人视图。原 asset 和扩展全文检索也会查这些值，可能同时命中正文提及。系统不解析网络地址，不自动关联或合并记录。

## 自定义文件夹

- `POST /api/v1/findings/list_folders` 传 `project_id`，可选 `include_archived`。返回 `items`，每项为 `folder` 和 `count`。数量按项目统计，包含子目录，默认排除已归档和已合并记录。
- `create_finding`、`update_finding` 和相应批量接口、导入行可传 `folder`。例如 `{"folder":"示例单位/本周整理"}`。路径最长 256 字符，按斜线分层，每段去掉首尾空格，不允许空段。每条记录一个目录，空字符串为未分类。更新省略该字段时保留原路径。
- `search_findings` 和 `search_all_findings` 传 `folder` 匹配该目录和下级目录，区分大小写。省略查全部，空字符串仅查未分类。可与标签、关联资产、状态等组合，并可保存为私人视图。
- 虚拟文件夹由记录路径生成，不单独保存空目录。批量移动用 `batch_update_findings`，每项传 `finding_id`、`expected_version`、`folder`。操作生成新修订，不移动磁盘文件、不改变报告固定版本。
