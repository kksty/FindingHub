<script setup lang="ts">
import { defineAsyncComponent } from "vue";
const History = defineAsyncComponent(() => import("./History.vue"));
const Team = defineAsyncComponent(() => import("./Team.vue"));
import {
  Layers,
  LayoutDashboard,
  ShieldAlert,
  GitCompare,
  NotebookTabs,
  Settings2,
  ChevronDown,
  LogOut,
  Inbox,
  UserRound,
  ClipboardCheck,
  AlarmClock,
  RefreshCcw,
  ArrowUpRight,
  PanelLeft,
  SlidersHorizontal,
  LockKeyhole,
} from "@lucide/vue";
import { ref, onMounted, computed } from "vue";
import { ElMessage } from "element-plus";
import { Search, Plus } from "@element-plus/icons-vue";
const pages = ["我的工作", "漏洞池", "疑似重复", "报告记录", "设置"],
  icons = [LayoutDashboard, ShieldAlert, GitCompare, NotebookTabs, Settings2];
const badges: any = {
  available: Inbox,
  claimed: UserRound,
  review: ClipboardCheck,
  duplicate: GitCompare,
  due: AlarmClock,
  retest: RefreshCcw,
};
const ImportPanel = defineAsyncComponent(() => import("./ImportPanel.vue"));
const panel = ref("");
const users = ref<any[]>([]),
  compact = ref(false),
  advanced = ref(false),
  newProject = ref(false),
  projectName = ref(""),
  retest = ref<any>();
const purposes: any = {
  regular: "常规报告",
  urgent: "紧急通报",
  summary: "汇总",
  retest: "复测",
};

const queues = {
  available: "待领取",
  claimed: "我领取的未写项",
  review: "常规已写待交付",
  duplicate: "疑似重复",
  due: "通报临期",
  retest: "待复测",
};
const states: Record<string, string> = {
  unscheduled: "未安排",
  planned: "已安排",
  drafted: "已写",
  delivered: "已交付",
  cancelled: "已取消",
};
const params = new URLSearchParams(window.location.search);
const val = (k: string) => params.get(k) || "";
const username = ref(""),
  password = ref("");
const me = ref<any>(),
  projects = ref<any[]>([]),
  pid = ref(val("project")),
  page = ref(pages[+val("page")] ? +val("page") : 0),
  q = ref(val("q")),
  queue = ref(val("queue")),
  arch = ref(val("arch") === "true"),
  sort = ref(val("sort") || "desc");
const filter = ref<any>({
  period: val("period"),
  assignee: val("assignee"),
  created_by: val("created_by"),
  discovered_by: val("discovered_by"),
  report_status: val("report_status"),
  report_id: val("report_id"),
  source_ref: val("source_ref"),
  tags: val("tags"),
  start: val("start"),
  end: val("end"),
  mine: val("mine") === "true",
  unclaimed: val("unclaimed") === "true",
});
const activeFilters = computed(() =>
  Object.fromEntries(Object.entries(filter.value).filter(([, v]) => v)),
);
const viewKey = computed(() => "hub-view:" + me.value?.user + ":" + pid.value);
const viewList = ref<any[]>([]),
  viewDialog = ref(false),
  viewName = ref(""),
  viewId = ref("");
function parseTags(value: string) {
  return value
    .split(/[,，]/)
    .map((tag) => tag.trim())
    .filter(Boolean);
}
const searchArgs = computed(() => ({
  ...activeFilters.value,
  tags: filter.value.tags ? parseTags(filter.value.tags) : undefined,
  keyword: q.value,
  queue: queue.value || undefined,
  sort: sort.value,
  include_archived: arch.value,
}));
function useView(v: any) {
  const {
    tags,
    keyword,
    queue: k,
    sort: order,
    include_archived,
    ...rest
  } = v.filters;
  filter.value = { ...rest, tags: tags?.join(",") || "" };
  q.value = keyword || "";
  queue.value = k || "";
  sort.value = order || "desc";
  arch.value = !!include_archived;
  page.value = 1;
  advanced.value = Object.keys(activeFilters.value).length > 0;
  viewDialog.value = false;
  return load();
}
async function saveView() {
  const v = viewList.value.find((x) => x.id === viewId.value);
  await api(
    "save_view",
    {
      name: viewName.value,
      filters: searchArgs.value,
      view_id: v?.id,
      expected_version: v?.version,
    },
    true,
  );
  viewName.value = viewId.value = "";
  viewList.value = (await api("list_views")).items;
  ElMessage.success("已保存到当前项目的个人视图");
}
async function removeView(v: any) {
  if (!confirm("删除个人视图「" + v.name + "」？漏洞和附件会保留。")) return;
  await api(
    "delete_view",
    { view_id: v.id, expected_version: v.version },
    true,
  );
  viewList.value = viewList.value.filter((x) => x.id !== v.id);
  if (viewId.value === v.id) viewId.value = viewName.value = "";
}
async function showViews() {
  viewId.value = viewName.value = "";
  viewList.value = (await api("list_views")).items;
  viewDialog.value = true;
}
const canWrite = computed(() => !project.value.archived);
const trend = computed(() =>
  Object.entries(stats.value.trend || {}).map(([day, total]) => ({
    day,
    total: Number(total),
  })),
);
const peak = computed(() => Math.max(1, ...trend.value.map((d) => d.total)));
const stats = ref<any>({}),
  pool = ref<any>({ items: [] }),
  selected = ref<any[]>([]),
  project = ref<any>({}),
  reports = ref<any[]>([]),
  busy = ref(false),
  error = ref(""),
  detail = ref<any>(),
  compare = ref<any>(),
  activity = ref<any[]>([]),
  report = ref<any>(),
  draft = ref<any>(),
  files = ref<{ file: File; path: string; uploaded?: string }[]>([]),
  saving = ref(false),
  cursor = ref<string[]>([]),
  purpose = ref("regular"),
  drag = ref(0);
const auth = () => ({
  "X-Client": "web",
});
const group = (n: string) =>
  n.includes("report")
    ? "reports"
    : n.includes("export")
      ? "exports"
      : n.includes("load")
        ? "uploads"
        : n.includes("project")
          ? "projects"
          : "findings";
function requestKey() {
  return (
    crypto.randomUUID?.() ??
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
      b.toString(16).padStart(2, "0"),
    ).join("")
  );
}
async function fileDigest(file: File) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  // Web Crypto digest is unavailable on non-loopback HTTP origins.
  const digest = crypto.subtle
    ? new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))
    : (await import("@noble/hashes/sha2.js")).sha256(bytes);
  return Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("");
}
async function api(n: string, a: any = {}, write = false) {
  const control = n.startsWith("control/");
  const body = {
    ...(!control &&
    !["get_context", "list_projects", "create_project"].includes(n)
      ? { project_id: pid.value }
      : {}),
    ...a,
    ...(write ? { idempotency_key: requestKey() } : {}),
  };
  const res = await fetch("/api/v1/" + (control ? n : group(n) + "/" + n), {
    method: "POST",
    headers: { ...auth(), "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (res.status === 401 && me.value) {
    location.replace("/");
    throw Error("请重新登录");
  }
  if (!res.ok)
    throw Error(
      (
        {
          unauthorized: "凭证无效或已过期",
          forbidden: "权限不足",
          version_conflict: "版本已变化，请刷新后重试",
          view_exists: "视图名称已存在，可选择覆盖已有视图",
          conflicting_range: "相对时间和具体日期不能同时使用",
          invalid_range: "结束时间必须晚于开始时间",
          invalid_cursor: "列表已变化，请重新应用筛选条件返回第一页",
          scheduled: "记录已安排",
          path_collision: "附件路径重复或冲突",
          inactive_finding: "归档或已合并的记录不能参与对比处理",
          has_merged_sources: "这条记录已是主记录，请先核对合并来源",
          already_merged: "该记录已合并，请刷新",
          password_length: "密码长度应为 8 到 256 位",
          invalid_transition: "请先登记已写，退回已安排时请填写理由",
          inactive_member: "接手账号已停用，请选择其他成员",
          claimed_by_other: "有条目已由其他成员领取，请由领取人登记或先转交",
          already_claimed: "已被领取或不可用，请刷新后重选",
          already_written: "已写或已交付的记录不能再次领取或归还",
          not_claimed: "这条记录已无人领取，请刷新后重选",
          selection_mismatch: "请核对所选记录及版本",
          locked: "此批次已交付或已取消，请刷新后查看",
          empty_finding: "请填写标题、正文或添加附件，任选一项即可",
          invalid: "请检查输入内容",
        } as any
      )[data.code] || data.code,
    );
  return data;
}
async function signIn() {
  {
    const res = await fetch("/api/v1/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: username.value,
        password: password.value,
      }),
    });
    if (!res.ok)
      throw Error(
        res.status === 429 ? "登录过于频繁，请稍后再试" : "账号或密码错误",
      );

    password.value = "";
  }
  await login();
}
async function login() {
  me.value = await api("get_context");

  projects.value = (await api("list_projects")).items;
  if (!projects.value.some((p) => p.id === pid.value))
    pid.value =
      projects.value.find((p) => p.id === me.value.default_project_id)?.id ||
      projects.value[0]?.id ||
      "";
  await load();
}
let loadId = 0;
const backupWarning = ref(""),
  defaultCredentials = ref<string[]>([]);
async function backupHealth(id: number) {
  try {
    const b = await api("control/backup_status");
    if (id !== loadId) return;
    defaultCredentials.value = b.default_credentials || [];
    backupWarning.value =
      b.state === "failed"
        ? "最近一次备份失败，请检查自动备份设置"
        : !b.enabled
          ? "定期备份已关闭"
          : b.state !== "running" &&
              (!b.heartbeat || Date.now() / 1000 - b.heartbeat > 90)
            ? "备份服务未响应，请检查运行状态"
            : "";
  } catch {
    if (id === loadId) backupWarning.value = "无法读取备份状态";
  }
}
const searchRequest = computed(() =>
  JSON.stringify({ project_id: pid.value, ...searchArgs.value }),
);
const lastSearch = ref("");
async function load(
  direction: false | "prev" | "next" = false,
  searchOnly = false,
) {
  if (direction && busy.value) return;
  const id = ++loadId;
  const query = searchRequest.value;
  const paging = direction && query === lastSearch.value;
  const target = paging ? [...cursor.value] : [];
  if (paging && direction === "next") target.push(pool.value.next_cursor);
  if (paging && direction === "prev") target.pop();
  if (!paging) {
    lastSearch.value = "";
    cursor.value = [];
    selected.value = [];
  }
  busy.value = true;
  error.value = "";
  history.replaceState(
    {},
    "",
    "?" +
      new URLSearchParams({
        ...(activeFilters.value as Record<string, string>),
        project: pid.value,
        page: String(page.value),
        queue: queue.value,
        q: q.value,
        arch: String(arch.value),
        sort: sort.value,
      }),
  );
  try {
    const currentPage = page.value;
    const full = !searchOnly && !direction;
    if (currentPage === 0 && me.value.admin && full) void backupHealth(id);
    const [accounts, info, summary, batches, results] = await Promise.all([
      currentPage === 4 && me.value.admin ? api("control/users") : null,
      pid.value && full ? api("get_project") : null,
      pid.value && full && currentPage === 0 ? api("get_statistics") : null,
      pid.value && full && currentPage !== 4 ? api("list_reports") : null,
      pid.value && currentPage < 3
        ? api("search_findings", {
            ...searchArgs.value,
            cursor: target.at(-1),
          })
        : null,
    ]);
    if (id !== loadId) return;
    if (accounts) users.value = accounts.items;
    if (info) project.value = info;
    if (summary) stats.value = summary;
    if (batches) reports.value = batches.items;
    if (results) {
      lastSearch.value = query;
      cursor.value = target;
      pool.value = results;
    }
  } catch (e: any) {
    if (id !== loadId) return;
    if (searchOnly || direction) {
      if (!paging) pool.value = { items: [] };
      ElMessage.error(e.message);
    } else error.value = e.message;
  } finally {
    if (id === loadId) busy.value = false;
  }
}
const batchQuery = ref(""),
  batchFilter = ref("all");
function closed(r: any) {
  return r.cancelled || (r.count > 0 && r.count === r.counts.delivered);
}
const openReports = computed(() => reports.value.filter((r) => !closed(r)));
const visibleReports = computed(() =>
  reports.value
    .filter((r) => {
      const key = batchQuery.value.trim().toLowerCase();
      if (![r.name, r.owner].some((v) => v.toLowerCase().includes(key)))
        return false;
      switch (batchFilter.value) {
        case "open":
          return !closed(r);
        case "mine":
          return !closed(r) && r.owner === me.value.user;
        case "planned":
          return !r.cancelled && r.counts.planned > 0;
        case "drafted":
          return !r.cancelled && r.counts.drafted > 0;
        case "closed":
          return closed(r);
        default:
          return true;
      }
    })
    .sort(
      (a, b) =>
        Number(closed(a)) - Number(closed(b)) ||
        (b.created_at || "").localeCompare(a.created_at || "") ||
        a.name.localeCompare(b.name, "zh-CN", { numeric: true }),
    ),
);
function progressText(r: any) {
  if (r.cancelled) return "已取消 · 已交付 " + r.counts.delivered + " 条";
  if (!r.count) return "尚未加入漏洞";
  if (closed(r)) return "全部已交付";
  return (
    "未写 " +
    r.counts.planned +
    " · 已写待交付 " +
    r.counts.drafted +
    " · 已交付 " +
    r.counts.delivered
  );
}
function changeProject() {
  project.value = {};
  stats.value = {};
  reports.value = [];
  pool.value = { items: [] };
  go(0);
}
function go(i: number, k = "") {
  batchQuery.value = "";
  batchFilter.value = "all";
  filter.value = {};
  advanced.value = false;
  page.value = i;
  queue.value = k;
  q.value = "";
  arch.value = false;
  load();
}
async function createProject() {
  const name = projectName.value.trim();
  if (name) {
    pid.value = (await api("create_project", { name }, true)).id;
    newProject.value = false;
    projectName.value = "";
    await login();
  }
}
onMounted(() => {
  sessionStorage.removeItem("hub");
  login().catch(() => {});
});
const ids = computed(() => selected.value.map((x) => x.id));
const handoff = ref("");
const selection = computed(() => ({
  finding_ids: ids.value,
  expected_versions: Object.fromEntries(
    selected.value.map((x) => [x.id, x.version]),
  ),
}));
const issueLabels: any = {
  attachment_incomplete: "附件未完成",
  missing_reference: "缺少附件",
  missing_file: "原件丢失",
  integrity: "大小或摘要不符",
  unreadable: "无法读取",
};
const evidence = ref<any>();
async function checkEvidence(batch?: any) {
  evidence.value = await api(
    "check_evidence",
    batch ? { report_id: batch.id } : { finding_ids: ids.value },
  );
}
function shareSelection(batch?: any) {
  const items = batch
    ? batch.items.map((i) => ({
        number: i.number,
        finding_id: i.finding_id,
        revision: i.revision,
      }))
    : selected.value.map((i) => ({
        number: i.number,
        finding_id: i.id,
        revision: i.version,
      }));
  const request = batch
    ? {
        project_id: pid.value,
        report_id: batch.id,
        expected_version: batch.version,
      }
    : { project_id: pid.value, ...selection.value };
  handoff.value = JSON.stringify(
    {
      source: "FindingHub",
      preflight: {
        tool: "check_evidence",
        arguments: {
          project_id: pid.value,
          ...(batch ? { report_id: batch.id } : { finding_ids: ids.value }),
        },
      },
      tool: batch ? "export_report" : "export_findings",
      arguments: request,
      items,
    },
    null,
    2,
  );
}
async function copySelection() {
  try {
    await navigator.clipboard.writeText(handoff.value);
    ElMessage.success("已复制资料清单");
  } catch {
    ElMessage.warning("浏览器未允许访问剪贴板，请在下方手动复制");
  }
}
function edit(f?: any) {
  files.value = [];
  draft.value = {
    notified_at: f?.notified_at,
    source_ref: "",
    discovered_by: "",
    retest_pending: f?.retest_pending ?? f?.tags.includes("待复测"),
    title: f?.title || "",
    content: f?.content || "",
    tags: f?.tags.join(",") || "",
    deadline: f?.deadline,
    id: f?.id,
    version: f?.version,
    attachment_ids: f?.attachment_ids || [],
  };
}
function pickFiles(e: Event) {
  const input = e.target as HTMLInputElement;
  const additions = Array.from(input.files || []).map((file) => ({
    file,
    path: file.webkitRelativePath || file.name,
  }));
  if (additions.some((x) => x.file.size > me.value.max_bytes))
    ElMessage.error("文件超过单文件限制");
  else if (
    files.value.length + additions.length + draft.value.attachment_ids.length >
    500
  )
    ElMessage.error("每条漏洞最多 500 个文件");
  else files.value.push(...additions);
  input.value = "";
}
async function save() {
  if (saving.value) return;
  saving.value = true;
  try {
    await uploadDraft();
  } finally {
    saving.value = false;
  }
}
async function uploadDraft() {
  const d = draft.value,
    attachment_ids = [...d.attachment_ids];
  const paths = [
    ...(detail.value?.attachments || []).map((b) => b.path),
    ...files.value.map((f) => f.path),
  ].map((path) => path.normalize().toLowerCase());
  if (new Set(paths).size !== paths.length)
    throw Error("存在同名附件，请先调整相对路径");
  for (const item of files.value) {
    if (item.uploaded) {
      attachment_ids.push(item.uploaded);
      continue;
    }
    const file = item.file;
    const sha256 = await fileDigest(file);
    const up = await api(
      "prepare_upload",
      { path: item.path, size: file.size, media_type: file.type, sha256 },
      true,
    );
    if (!(await fetch(up.url, { method: "PUT", body: file })).ok)
      throw Error("文件传输失败");
    await api("complete_upload", { attachment_id: up.attachment_id }, true);
    item.uploaded = up.attachment_id;
    attachment_ids.push(up.attachment_id);
  }
  const saved = await api(
    d.id ? "update_finding" : "create_finding",
    {
      finding_id: d.id,
      expected_version: d.version,
      notified_at: d.notified_at
        ? new Date(d.notified_at).toISOString()
        : undefined,
      clear_deadline: d.id && !d.deadline ? true : undefined,
      clear_notified_at: d.id && !d.notified_at ? true : undefined,
      source_ref: d.source_ref || undefined,
      discovered_by: d.discovered_by || undefined,
      retest_pending: d.retest_pending,
      title: d.title,
      content: d.content,
      tags: parseTags(d.tags),
      attachment_ids,
      deadline: d.deadline ? new Date(d.deadline).toISOString() : undefined,
    },
    true,
  );
  if (saved.missing?.length)
    ElMessage.warning("已保存，仍缺少 " + saved.missing.join("、"));
  else ElMessage.success("已保存 " + saved.number);
  draft.value = detail.value = null;
  await load();
}
async function open(id: string) {
  detail.value = await api("get_finding", { finding_id: id });
  compare.value = null;
  comparing.value = false;
  candidates.value = [];
  activity.value = [];
  activity.value = (await api("get_activity", { finding_id: id })).items;
}
async function act(n: string, f: any, extra: any = {}) {
  await api(
    n,
    { finding_id: f.id, expected_version: f.version, ...extra },
    true,
  );
  detail.value = null;
  await load();
}
function unfinished(f: any) {
  return (
    !f.archived &&
    !f.merged_into &&
    ["unscheduled", "planned"].includes(f.writing_status)
  );
}
const mineSelected = computed(
  () =>
    selected.value.length > 0 &&
    selected.value.every((f) => unfinished(f) && f.assignee === me.value.user),
);
const manageable = computed(() =>
  selected.value.every(
    (f) =>
      unfinished(f) &&
      f.assignee &&
      (me.value.admin || f.assignee === me.value.user),
  ),
);
const taskDialog = ref(""),
  taskName = ref(""),
  taskReason = ref(""),
  submitting = ref(false);
const taskTitles: Record<string, string> = {
  release: "归还或回收",
  assign: "转交给成员",
  written: "登记已写报告",
};
const taskRows = ref<any[]>([]);
function startTask(kind: string, f?: any) {
  taskRows.value = f ? [f] : [...selected.value];
  taskName.value = "";
  taskReason.value = "";
  taskDialog.value = kind;
}
async function submitTask() {
  if (submitting.value) return;
  const rows = taskRows.value,
    action = taskDialog.value,
    reason = taskReason.value.trim(),
    name = taskName.value.trim();
  if (action === "written" && !name) return ElMessage.warning("请填写成品名称");
  if (action === "assign" && !name) return ElMessage.warning("请选择接手人");
  if (
    (action === "assign" || rows.some((f) => f.assignee !== me.value.user)) &&
    !reason
  )
    return ElMessage.warning("请填写转交或回收理由");
  submitting.value = true;
  try {
    if (action === "written") {
      await api(
        "record_written_report",
        {
          name,
          finding_ids: rows.map((f) => f.id),
          expected_versions: Object.fromEntries(
            rows.map((f) => [f.id, f.version]),
          ),
        },
        true,
      );
    } else {
      await api(
        "batch_manage_findings",
        {
          action,
          items: rows.map((f) => ({
            finding_id: f.id,
            expected_version: f.version,
            reason: reason || undefined,
            assignee: action === "assign" ? name : undefined,
          })),
        },
        true,
      );
    }
    taskDialog.value = "";
    detail.value = null;
    ElMessage.success(
      action === "written"
        ? "已登记报告，尚未交付"
        : action === "release"
          ? "已归还到漏洞池"
          : "已转交",
    );
    await load();
  } finally {
    submitting.value = false;
  }
}
async function bulk(n: string) {
  const data = {
    action: n.split("_")[0],
    items: selected.value.map((f) => ({
      finding_id: f.id,
      expected_version: f.version,
    })),
  };
  await api("batch_manage_findings", { ...data, dry_run: true }, true);
  if (
    confirm(
      "确认批量" +
        (n === "claim_finding"
          ? "领取"
          : n === "archive_finding"
            ? "归档"
            : "恢复") +
        "这 " +
        data.items.length +
        " 条记录？" +
        selected.value.map((f) => f.number).join("、"),
    )
  ) {
    await api("batch_manage_findings", data, true);
    await load();
  }
}
async function link(n: string) {
  const f = detail.value,
    target_id = compare.value.id,
    reason = prompt("处理理由")?.trim();
  if (!reason) return;
  const args = {
    finding_id: f.id,
    expected_version: f.version,
    target_id,
    expected_target_version: compare.value.version,
    reason,
  };
  if (n === "merge_findings") {
    const r = await api(n, { ...args, dry_run: true }, true);
    if (
      confirm(
        f.number +
          " 将归入 " +
          compare.value.number +
          "。保留原记录的 " +
          r.contributions +
          " 条贡献和 " +
          r.attachments.length +
          " 份附件。历史批次 " +
          (r.reports.join("、") || "无") +
          "。确认合并至 " +
          compare.value.number +
          "？",
      )
    )
      await act(n, f, { ...args, confirm: true });
  } else await act("link_findings", f, { ...args, relation: n });
}
const exportProgress = ref<number>();
async function download(n: string, args: any, name = "FindingHub.zip") {
  let r = await api(n, args, true);
  if (r.export_id) {
    const export_id = r.export_id;
    try {
      for (let i = 0; i < 240; i++) {
        r = await api("get_export", { export_id });
        exportProgress.value = r.progress;
        if (r.status === "ready") break;
        if (r.status === "failed") throw Error("导出失败，请检查附件");
        await new Promise((done) => setTimeout(done, 500));
      }
      if (!r.url) throw Error("任务仍在处理，请稍后重试");
    } finally {
      exportProgress.value = undefined;
    }
  }
  if (r.missing?.length) ElMessage.warning("缺少 " + r.missing.join("、"));
  const res = await fetch(r.url, { headers: auth() });
  if (!res.ok) throw Error("下载失败");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await res.blob());
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
const batchForm = ref<any>();
function batch() {
  batchForm.value = {
    name: "",
    owner: me.value.user,
    round: selected.value.some((x) => x.report_status === "delivered") ? 2 : 1,
  };
}
async function submitBatch() {
  const b = batchForm.value;
  if (!b.name.trim()) return ElMessage.warning("请输入批次名称");
  await api(
    "create_report",
    { ...b, purpose: purpose.value, ...selection.value },
    true,
  );
  batchForm.value = null;
  go(3);
}
const editableReport = computed(
  () =>
    canWrite.value &&
    report.value &&
    !report.value.cancelled &&
    (!report.value.items.length ||
      report.value.items.some((i) => i.status !== "delivered")),
);
const stages = ["planned", "drafted", "delivered"];
const batchReady = computed(
  () =>
    report.value?.items.some((i) => i.status === "drafted") &&
    report.value.items.every((i) => i.status !== "planned"),
);
function itemStage(i: any, status: string) {
  if (
    status === "delivered" &&
    !confirm("确认此项已在平台外交付？这里只登记状态。")
  )
    return;

  const reason =
    stages.indexOf(status) < stages.indexOf(i.status)
      ? prompt("退回理由")
      : undefined;
  if (reason !== undefined && !reason?.trim()) return;
  return updateReport("update_report_items", {
    items: [{ finding_id: i.finding_id, status }],
    reason,
    confirm: status === "delivered",
  });
}
function inventory() {
  filter.value = { mine: true, unclaimed: true };
  queue.value = "";
  arch.value = false;
  page.value = 1;
  q.value = "";
  advanced.value = true;
  load();
}
async function updateReport(n: string, extra: any) {
  const r = report.value;
  await api(
    n,
    { report_id: r.id, expected_version: r.version, ...extra },
    true,
  );
  if (report.value === r) await showReport(r.id);
  await load();
}
function refreshItem(i: any) {
  if (
    !confirm(
      "将 " +
        i.number +
        " 从 v" +
        i.revision +
        " 更新到 v" +
        i.current_version +
        "，替换本批次引用的正文与附件。" +
        (i.status === "drafted" ? "已写内容需要重新核对。" : "") +
        "确定更新？",
    )
  )
    return;
  return updateReport("update_report_items", {
    items: [
      {
        finding_id: i.finding_id,
        refresh: true,
        expected_version: i.current_version,
      },
    ],
  });
}
function transition(status: string) {
  if (
    status === "delivered" &&
    !confirm("确认已在平台外交付？这里只登记状态，不会发送报告。")
  )
    return;
  if (status === "cancelled" && !confirm("确认取消批次？")) return;
  const rollback =
    status === "planned" &&
    report.value.items.some((i) => i.status === "drafted");
  const reason = rollback ? prompt("退回理由")?.trim() : undefined;
  if (rollback && !reason) return;
  return updateReport("update_report_status", {
    status,
    confirm: true,
    reason,
  });
}
function reorder(to: number) {
  const order = report.value.items.map((i) => i.finding_id);
  order.splice(to, 0, ...order.splice(drag.value, 1));
  return updateReport("update_report_items", { order });
}
async function control(op: string, data: any) {
  await api("control/" + op, data, true);
  if (op === "change_password") return;
  await load();
}
async function settingsDefault() {
  await api("set_default_project", {}, true);
  me.value.default_project_id = pid.value;
  ElMessage.success("已设为 Web 和 Agent 的默认项目");
}
async function settings(n: string, a: any = {}) {
  await api(n, { expected_version: project.value.version, ...a }, true);
  await login();
}
async function logout() {
  await api("control/logout").catch(() => {});
  sessionStorage.removeItem("hub");
  location.href = "/";
}
async function showReport(id: string) {
  const source = pid.value;
  const result = await api("get_report", { report_id: id });
  if (source === pid.value) report.value = result;
}
const preview = ref(""),
  previewText = ref("");
async function viewFile(b: any) {
  const r = await api("prepare_download", { attachment_id: b.id }, true);
  const res = await fetch(r.url, { headers: auth() });
  if (!res.ok) throw Error("下载失败");
  const blob = await res.blob();
  if (/\.(png|jpe?g|webp|gif)$/i.test(b.path))
    preview.value = URL.createObjectURL(blob);
  else previewText.value = (await blob.slice(0, 65536).text()) || "空文件";
}
function closePreview() {
  URL.revokeObjectURL(preview.value);
  preview.value = previewText.value = "";
}
async function appendToReport(id: string) {
  const r = reports.value.find((x) => x.id === id);
  await api(
    "add_report_items",
    { report_id: id, expected_version: r.version, ...selection.value },
    true,
  );
  go(3);
}
const comparing = ref(false),
  candidates = ref<any[]>([]),
  compareCursor = ref<string>(),
  compareQuery = ref("");
const suggested = ref(false),
  candidateTotal = ref(0),
  checking = ref(false);
let lookup = 0;
async function searchCompare(more = false) {
  const id = detail.value.id;
  const seq = ++lookup;
  checking.value = false;
  suggested.value = false;
  const result = await api("search_findings", {
    keyword: compareQuery.value,
    cursor: more ? compareCursor.value : undefined,
  });
  if (seq !== lookup || id !== detail.value?.id) return;
  candidates.value = [
    ...(more ? candidates.value : []),
    ...result.items.filter((x) => x.id !== id),
  ];
  compareCursor.value = result.next_cursor;
}
const pairDecision = computed(() =>
  detail.value?.current_relations.find(
    (r: any) => r.peer_id === compare.value?.id,
  ),
);
const decisions: Record<string, string> = {
  recurrence: "复发",
  possible: "疑似重复",
  related: "相关",
  independent: "保持独立",
};
async function compareWith(id: string) {
  const source = detail.value;
  const f = await api("get_finding", { finding_id: id });
  if (source && detail.value === source && f.id !== source.id) {
    compare.value = f;
    comparing.value = false;
  }
}
async function chooseCompare() {
  comparing.value = true;
  compareQuery.value = "";
  const current = detail.value;
  if (current.archived || current.merged_into) return searchCompare();
  const seq = ++lookup;
  checking.value = true;
  suggested.value = true;
  compareCursor.value = undefined;
  candidates.value = [];
  try {
    const result = await api("find_duplicates", {
      finding_id: current.id,
      limit: 100,
    });
    if (seq !== lookup || current !== detail.value) return;
    if (current.version !== result.version)
      throw Error("记录已变化，请重新打开");
    candidates.value = result.items;
    candidateTotal.value = result.total;
  } finally {
    if (seq === lookup) checking.value = false;
  }
}
async function undoMerge() {
  const reason = prompt("请填写撤销合并的理由")?.trim();
  if (reason) await act("undo_merge", detail.value, { reason });
}
async function restoreRevision(revision: number) {
  if (confirm("将以所选版本的正文和附件创建新修订，确认恢复？"))
    await act("restore_revision", detail.value, { revision });
}
const confirm = window.confirm.bind(window),
  localStorage = window.localStorage,
  location = window.location,
  prompt = window.prompt.bind(window);
</script>
<template>
  <div v-if="!me" class="login">
    <div class="art">
      <div class="brand">
        <i><Layers /></i>FindingHub
      </div>
      <div class="orbit">
        <div class="core"><Layers :size="60" /></div>
        <span
          v-for="(icon, i) in [
            ShieldAlert,
            ClipboardCheck,
            UserRound,
            LockKeyhole,
          ]"
          :key="i"
          ><component :is="icon"
        /></span>
      </div>
      <div>
        <h1>漏洞协作，一处归档。</h1>
        <p>归档漏洞资料，认领写作任务，追踪报告交付。</p>
      </div>
    </div>
    <div class="entry">
      <form @submit.prevent="signIn">
        <b class="brand"
          ><i><Layers /></i> FindingHub</b
        >
        <h2>欢迎回来</h2>
        <p>登录团队漏洞台账</p>
        <el-input
          v-model="username"
          placeholder="账号"
          autocomplete="username"
        /><el-input
          v-model="password"
          type="password"
          placeholder="平台密码"
          autocomplete="current-password"
          show-password
        /><el-button type="primary" native-type="submit">登录</el-button>
      </form>
    </div>
  </div>
  <div v-else class="layout" :class="{ compact }">
    <aside>
      <b class="brand"
        ><i><Layers /></i> FindingHub</b
      >
      <el-select v-model="pid" @change="changeProject" placeholder="选择项目"
        ><el-option
          v-for="p in projects"
          :key="p.id"
          :value="p.id"
          :label="p.name + (p.archived ? ' · 已归档' : '')"
      /></el-select>
      <button class="addProject" @click="newProject = true">＋ 新建项目</button
      ><small>工作空间</small>
      <nav>
        <button
          v-for="(p, i) in pages"
          :key="p"
          :class="{ active: i === page }"
          @click="go(i, i === 2 ? 'duplicate' : '')"
        >
          <el-icon><component :is="icons[i]" /></el-icon>{{ p }}
        </button>
      </nav>
      <footer>
        <span class="avatar">{{ me.name[0].toUpperCase() }}</span><button
          @click="go(4)"
        >
          {{ me.name
          }}<small>{{ me.admin ? "平台管理员" : "团队成员" }}</small></button
        ><button aria-label="退出" title="退出" @click="logout">
          <LogOut :size="17" />
        </button>
      </footer>
    </aside>
    <main v-loading="busy">
      <div class="top">
        <button aria-label="收起侧栏" @click="compact = !compact">
          <PanelLeft :size="18" /></button
        ><span>/</span> {{ project.name || "工作空间" }} <span>/</span
        >{{ pages[page] }}
        <div class="spacer" />
        <button @click="go(4)" class="account">
          <span class="avatar">{{ me.name[0].toUpperCase() }}</span>{{ me.name
          }}<ChevronDown :size="14" />
        </button>
      </div>
      <header>
        <div>
          <h1>{{ pages[page] }}</h1>
          <small v-if="pid"
            >{{ me.admin ? "管理员" : "项目成员" }}　·　{{
              Object.keys(project.members || {}).length
            }}
            位成员　·　{{ project.timezone }}</small
          >
        </div>
        <div class="bar" v-if="pid">
          <el-button
            v-if="page === 4 && !project.archived"
            :disabled="me.default_project_id === pid"
            @click="settingsDefault"
            >{{
              me.default_project_id === pid ? "已设为默认项目" : "设为默认项目"
            }}</el-button
          >
          <el-button @click="panel = '操作记录'">操作记录</el-button>
          <el-button v-if="canWrite" @click="panel = '批量导入'"
            >批量导入</el-button
          >
          <el-button
            v-if="pid && page < 3 && canWrite"
            :icon="Plus"
            type="primary"
            @click="edit()"
            >登记漏洞</el-button
          >
        </div>
      </header>
      <ImportPanel
        v-if="panel"
        :key="pid"
        :mode="panel"
        :api="api"
        @close="
          panel = '';
          load();
        "
      />
      <div v-if="exportProgress !== undefined">
        正在打包漏洞资料<el-progress :percentage="exportProgress" />
      </div>
      <el-alert
        v-if="page === 0 && defaultCredentials.length"
        :title="
          defaultCredentials.join('、') +
          '仍使用默认密码。正式使用前请修改 .env 并重新部署。'
        "
        type="warning"
        style="margin-bottom: 16px"
        show-icon
      />
      <el-alert v-if="error" type="error" :title="error"
        ><el-button @click="load()">重试</el-button>
        <el-button v-if="page < 3" @click="go(1)">重置筛选</el-button></el-alert
      >
      <el-empty v-else-if="!pid && page !== 4" description="还没有可用项目"
        ><el-button type="primary" @click="newProject = true"
          >新建项目</el-button
        ></el-empty
      >
      <template v-else-if="page < 3">
        <template v-if="page === 0">
          <el-alert
            v-if="me.admin && backupWarning"
            :title="backupWarning"
            type="warning"
            :closable="false"
            style="margin-bottom: 16px"
            ><el-button link @click="go(4)">前往设置</el-button></el-alert
          >
          <div class="overview">
            <article>
              <div class="line">
                <h3>工作队列</h3>
                <button @click="inventory">我的库存</button
                ><button v-if="stats.overdue" @click="go(1, 'overdue')">
                  通报逾期 {{ stats.overdue }}
                </button>
                <button @click="go(1)">
                  全部漏洞 <ArrowUpRight :size="14" />
                </button>
              </div>
              <section>
                <button v-for="(label, k) in queues" :key="k" @click="go(1, k)">
                  <i><component :is="badges[k]" :size="19" /></i>
                  <div>
                    {{ label }}<strong>{{ stats[k] || 0 }}</strong>
                  </div>
                </button>
              </section>
            </article>
            <article>
              <div class="line">
                <h3>漏洞登记趋势</h3>
                <small>近 7 天</small>
              </div>
              <div class="chart">
                <div
                  v-for="d in trend"
                  :title="d.day + ' · ' + d.total + ' 条'"
                >
                  <b>{{ d.total }}</b>
                  <div
                    class="column"
                    :style="{
                      height: Math.max(2, (d.total / peak) * 92) + 'px',
                    }"
                  ></div>
                  <small>{{ d.day.slice(5).replace("-", "/") }}</small>
                </div>
              </div>
            </article>
          </div>
          <article
            class="work-next"
            v-if="openReports.length || stats.incomplete || stats.stale"
          >
            <b>继续工作</b>
            <button v-if="stats.stale" @click="go(1, 'stale')">
              {{ me.admin ? "全项目" : "我的" }}领取满 7 天未写
              {{ stats.stale }} <ArrowUpRight :size="14" />
            </button>
            <button
              v-if="openReports.length"
              @click="
                go(3);
                batchFilter = 'open';
              "
            >
              进行中报告 {{ openReports.length }} <ArrowUpRight :size="14" />
            </button>
            <button v-if="stats.incomplete" @click="go(1, 'incomplete')">
              待核对附件 {{ stats.incomplete }} <ArrowUpRight :size="14" />
            </button>
            <small>附件可选，仅提示明确缺失的材料</small>
          </article>
        </template>
        <article>
          <div class="bar">
            <h3>{{ page === 0 ? "最近登记" : "记录" }} · {{ pool.total }}</h3>
            <el-input
              v-model="q"
              :prefix-icon="Search"
              placeholder="按编号、标题、正文搜索"
              clearable
              @clear="load(false, true)"
              @keyup.enter="load(false, true)"
            />
            <el-select
              v-model="queue"
              clearable
              placeholder="全部队列"
              @change="load(false, true)"
              ><el-option
                v-for="(label, k) in queues"
                :key="k"
                :label="label"
                :value="k" /><el-option
                label="领取满 7 天未写"
                value="stale" /><el-option
                label="未安排常规写作"
                value="unscheduled" /><el-option
                label="通报逾期"
                value="overdue" /><el-option
                label="资料不完整"
                value="incomplete"
            /></el-select>
            <el-button @click="advanced = !advanced"
              ><SlidersHorizontal :size="15" />　筛选
              {{ Object.keys(activeFilters).length || "" }}</el-button
            >
            <el-checkbox v-model="arch" @change="load(false, true)"
              >含归档与合并</el-checkbox
            ><el-button
              @click="
                sort = sort === 'asc' ? 'desc' : 'asc';
                load(false, true);
              "
              >{{ sort === "asc" ? "最早" : "最新" }}</el-button
            >
            <el-button @click="showViews">我的视图</el-button>
          </div>
          <div class="bar filters" v-if="advanced">
            <el-select
              v-model="filter.period"
              placeholder="登记时间"
              clearable
              @change="filter.start = filter.end = undefined"
              ><el-option label="今天登记" value="today" /><el-option
                label="本周登记"
                value="week" /><el-option
                label="本月登记"
                value="month" /></el-select
            ><small v-if="filter.period">按 {{ project.timezone }} 统计</small>
            <el-select
              v-for="(label, k) in { created_by: '提交人', assignee: '领取人' }"
              clearable
              filterable
              allow-create
              default-first-option
              :placeholder="label"
              v-model="filter[k]"
              ><el-option
                v-for="(_, id) in project.members"
                :label="String(id)"
                :value="id"
            /></el-select>
            <el-input
              placeholder="实际发现者"
              v-model="filter.discovered_by"
            /><el-input
              placeholder="来源引用"
              v-model="filter.source_ref"
            /><el-input placeholder="标签，逗号分隔" v-model="filter.tags" />
            <el-select
              clearable
              v-model="filter.report_status"
              placeholder="常规报告状态"
              ><el-option v-for="(v, k) in states" :value="k" :label="v"
            /></el-select>
            <el-select
              clearable
              v-model="filter.report_id"
              placeholder="报告记录"
              ><el-option v-for="r in reports" :value="r.id" :label="r.name"
            /></el-select>
            <el-date-picker
              type="datetime"
              placeholder="开始（含）"
              value-format="YYYY-MM-DDTHH:mm:ssZ"
              v-model="filter.start"
              :disabled="!!filter.period"
            /><el-date-picker
              type="datetime"
              placeholder="结束（不含）"
              value-format="YYYY-MM-DDTHH:mm:ssZ"
              v-model="filter.end"
              :disabled="!!filter.period"
            />
            <el-checkbox v-model="filter.mine">我的库存</el-checkbox
            ><el-checkbox v-model="filter.unclaimed">无人认领</el-checkbox
            ><el-button type="primary" @click="load(false, true)"
              >应用</el-button
            ><el-button @click="go(1)">重置</el-button>
          </div>
          <div class="bar" v-if="ids.length">
            跨页已选 {{ ids.length }} 条
            <small v-if="ids.length > 100"
              >每次最多处理 100 条，请缩小选择范围</small
            >
            <small
              v-else-if="
                !manageable &&
                !selected.every((f) => unfinished(f) && !f.assignee)
              "
              >领取、归还和登记已写时，请分开选择待领取项与本人未写项</small
            >
            <el-button @click="checkEvidence()">证据检查</el-button
            ><el-button type="primary" @click="shareSelection()"
              >复制给 Agent</el-button
            >
            <el-button @click="load(false, true)">清空</el-button>
            <template v-if="canWrite">
              <el-button
                v-if="selected.every((f) => unfinished(f) && !f.assignee)"
                :disabled="ids.length > 100"
                type="primary"
                @click="bulk('claim_finding')"
                >领取</el-button
              >
              <el-button
                v-if="mineSelected"
                :disabled="ids.length > 100"
                type="primary"
                @click="startTask('written')"
                >登记已写</el-button
              >
              <el-button
                v-if="manageable"
                :disabled="ids.length > 100"
                @click="startTask('release')"
                >{{ mineSelected ? "归还" : "管理员回收" }}</el-button
              >
              <el-button
                v-if="manageable"
                :disabled="ids.length > 100"
                @click="startTask('assign')"
                >转交</el-button
              ><el-button @click="bulk('archive_finding')">归档</el-button
              ><el-button @click="bulk('restore_finding')">恢复</el-button
              ><el-button @click="download('export_findings', selection)"
                >下载原始资料</el-button
              >
              <details class="manual-plan">
                <summary>手动安排报告（可选）</summary>
                <div class="bar">
                  <el-select v-model="purpose"
                    ><el-option
                      v-for="(v, k) in {
                        regular: '常规',
                        urgent: '紧急通报',
                        summary: '汇总',
                        retest: '复测',
                      }"
                      :value="k"
                      :label="v" /></el-select
                  ><el-select
                    placeholder="加入已有批次"
                    @change="appendToReport"
                    ><el-option
                      v-for="r in openReports.filter(
                        (x) => x.count + selected.length <= 100,
                      )"
                      :label="r.name"
                      :value="r.id" /></el-select
                  ><el-button @click="batch">新建批次</el-button>
                </div>
              </details></template
            >
          </div>
          <el-table
            :key="cursor.length + ':' + pid + ':' + page"
            :data="pool.items"
            row-key="id"
            empty-text="当前没有记录"
          >
            <el-table-column width="48"
              ><template #header
                ><input
                  type="checkbox"
                  aria-label="选择本页"
                  :checked="
                    pool.items.length > 0 &&
                    pool.items.every((x) => ids.includes(x.id))
                  "
                  @change="
                    (e) =>
                      (selected = selected
                        .filter((x) => !pool.items.some((y) => x.id === y.id))
                        .concat(
                          (e.target as HTMLInputElement).checked
                            ? pool.items
                            : [],
                        ))
                  " /></template
              ><template #default="{ row }"
                ><input
                  type="checkbox"
                  :aria-label="row.number"
                  :checked="ids.includes(row.id)"
                  @change="
                    selected = ids.includes(row.id)
                      ? selected.filter((x) => x.id !== row.id)
                      : [...selected, row]
                  " /></template
            ></el-table-column>
            <el-table-column prop="number" label="编号" width="105" />
            <el-table-column label="标题" min-width="185"
              ><template #default="{ row }"
                ><el-button link type="primary" @click="open(row.id)">{{
                  row.title
                }}</el-button>
                {{
                  row.archived ? "已归档" : row.merged_into ? "已合并" : ""
                }}</template
              ></el-table-column
            >
            <el-table-column label="写作进度" width="110"
              ><template #default="{ row }"
                ><el-tag effect="light">{{
                  !filter.report_id && unfinished(row)
                    ? row.assignee
                      ? "已领取"
                      : "待领取"
                    : states[row.report_status]
                }}</el-tag></template
              ></el-table-column
            >
            <el-table-column label="领取人" width="128"
              ><template #default="{ row }">
                <el-button
                  v-if="canWrite && unfinished(row) && !row.assignee"
                  link
                  type="primary"
                  :disabled="!!ids.length"
                  @click="act('claim_finding', row)"
                  >领取</el-button
                >
                <span
                  v-else
                  :title="
                    row.claimed_at
                      ? new Date(row.claimed_at).toLocaleString()
                      : ''
                  "
                  >{{ row.assignee || "—" }}</span
                >
                <el-tag v-if="row.stale" size="small" type="warning"
                  >满 7 天</el-tag
                >
              </template></el-table-column
            >
            <el-table-column label="附件" width="108"
              ><template #default="{ row }"
                >{{ row.attachment_count }}
                <el-tag v-if="row.missing_count" type="warning" size="small"
                  >缺 {{ row.missing_count }}</el-tag
                ></template
              ></el-table-column
            ><el-table-column label="登记日期" width="125"
              ><template #default="{ row }">{{
                row.created_at.slice(0, 10)
              }}</template></el-table-column
            >
          </el-table>
          <div class="bar">
            <el-button :disabled="busy || !cursor.length" @click="load('prev')"
              >上一页</el-button
            >第 {{ cursor.length + 1 }} 页<el-button
              :disabled="busy || !pool.next_cursor"
              @click="load('next')"
              >下一页</el-button
            >
          </div>
        </article></template
      >
      <article v-else-if="page === 3">
        <el-empty
          v-if="!reports.length"
          description="从漏洞池领取，写完后由 Agent 自动登记，也可以勾选已领取的漏洞登记已写"
        />
        <div class="bar" v-if="reports.length">
          <el-input
            v-model="batchQuery"
            clearable
            :prefix-icon="Search"
            placeholder="报告名称或负责人"
          />
          <el-select v-model="batchFilter" aria-label="批次筛选">
            <el-option
              v-for="(label, key) in {
                all: '全部报告',
                open: '进行中',
                mine: '我负责的进行中',
                planned: '有未写条目',
                drafted: '有待交付条目',
                closed: '已结束',
              }"
              :label="label"
              :value="key"
            />
          </el-select>
          <small>共 {{ visibleReports.length }} 份</small>
          <div class="spacer" />
          <el-button @click="load()">刷新进度</el-button>
        </div>
        <el-empty
          v-if="reports.length && !visibleReports.length"
          description="没有匹配的报告"
        />
        <div class="bar batch-row" v-for="r in visibleReports" :key="r.id">
          <div class="batch-info">
            <b>{{ r.name }}</b><small
              >{{ purposes[r.purpose] }} · 第 {{ r.round }} 轮 · {{ r.owner }} ·
              {{ r.count }} 条
              {{
                r.created_at
                  ? " · " + new Date(r.created_at).toLocaleDateString()
                  : ""
              }}</small
            >
          </div>
          <div class="batch-counts">
            {{ progressText(r) }}
            <div
              v-if="r.count && !r.cancelled"
              class="batch-track"
              aria-hidden="true"
            >
              <i
                :style="{ width: (r.counts.delivered / r.count) * 100 + '%' }"
              /><i
                :style="{ width: (r.counts.drafted / r.count) * 100 + '%' }"
              />
            </div>
          </div>
          <el-button @click="showReport(r.id)">查看</el-button>
          <el-button v-if="!closed(r) && r.count" @click="checkEvidence(r)"
            >核对附件</el-button
          >
          <el-button
            :disabled="!r.count"
            @click="
              download('export_report', {
                report_id: r.id,
                expected_version: r.version,
              })
            "
            >下载批次资料</el-button
          >
        </div>
      </article>
      <Team
        v-else
        :key="pid"
        :users="users"
        :me="me"
        :project="project"
        :api="api"
        :control="control"
        :logout="logout"
        :settings="settings"
      />
    </main>
    <el-dialog
      append-to-body
      :model-value="!!evidence"
      @close="evidence = null"
      title="附件与引用检查（证据可选）"
      ><template v-if="evidence">
        <h3>
          {{ evidence.items.length }} 条记录 ·
          {{ evidence.ready ? "未发现附件问题" : "请核对材料" }}
        </h3>
        <div v-for="r in evidence.items">
          <b>{{ r.number }} · {{ r.title }} · v{{ r.version }}</b
          ><small v-if="r.current_version > r.version"
            >（库存 v{{ r.current_version }}，本次检查批次固定版本）</small
          >
          {{ r.ready ? "通过" : "" }}
          <p v-for="i in r.issues">
            {{ issueLabels[i.code] || i.code }} {{ i.path || i.id }}
          </p>
        </div></template
      ></el-dialog
    >
    <el-dialog v-model="viewDialog" title="我的视图" width="min(560px,92vw)">
      <p>
        保存当前筛选条件，仅你在这个项目中可见。打开视图时会重新查询最新记录。
      </p>
      <form class="bar" @submit.prevent="saveView">
        <el-input
          v-model="viewName"
          placeholder="视图名称"
          maxlength="64"
        /><el-button
          :disabled="!viewName.trim()"
          native-type="submit"
          type="primary"
          >{{ viewId ? "确认覆盖" : "保存视图" }}</el-button
        ><el-button v-if="viewId" @click="viewId = viewName = ''"
          >取消</el-button
        >
      </form>
      <div class="person" v-for="v in viewList" :key="v.id">
        <b>{{ v.name }}</b><el-button link type="primary" @click="useView(v)"
          >打开</el-button
        ><el-button
          link
          @click="
            viewId = v.id;
            viewName = v.name;
          "
          >用当前条件覆盖</el-button
        ><el-button link type="danger" @click="removeView(v)">删除</el-button>
      </div>
      <el-button
        link
        v-if="localStorage[viewKey]?.startsWith('?')"
        @click="location.search = localStorage[viewKey]"
        >恢复本机旧视图</el-button
      >
    </el-dialog>
    <el-dialog v-model="newProject" title="新建项目" width="min(420px,92vw)"
      ><form class="stack" @submit.prevent="createProject">
        <el-input placeholder="项目名称" v-model="projectName" /><el-button
          type="primary"
          native-type="submit"
          >创建项目</el-button
        >
      </form></el-dialog
    >
    <el-dialog :model-value="!!retest" title="追加复测" @close="retest = null"
      ><div class="stack" v-if="retest">
        <el-input placeholder="复测结论" v-model="retest.conclusion" /><el-input
          type="textarea"
          placeholder="备注"
          v-model="retest.notes"
        /><el-select
          multiple
          placeholder="关联附件证据"
          v-model="retest.evidence"
          ><el-option
            v-for="a in detail.attachments"
            :value="a.id"
            :label="a.path" /></el-select
        ><el-checkbox v-model="retest.retest_pending">仍需复测</el-checkbox
        ><el-button
          type="primary"
          @click="
            act('add_retest', detail, retest);
            retest = null;
          "
          >登记复测</el-button
        >
      </div></el-dialog
    >
    <el-dialog
      :model-value="!!handoff"
      append-to-body
      title="复制资料清单给个人 Agent"
      @close="handoff = ''"
    >
      <div class="stack">
        <p>
          清单只包含项目、编号、版本和取回参数。请粘贴到已安装 FindingHub Skill
          的报告工作区，说明要查看资料还是按你的模板写报告。也可交给已接入 MCP
          的 Agent。
        </p>
        <el-input
          type="textarea"
          :rows="10"
          readonly
          :model-value="handoff"
          aria-label="资料清单"
        /><small>复制不会上传正文、授予访问权限、认领漏洞或改变报告进度。</small
        ><el-button type="primary" @click="copySelection">复制清单</el-button>
      </div>
    </el-dialog>
    <el-drawer
      :model-value="!!detail"
      @close="detail = null"
      size="65%"
      :title="detail?.number + ' · ' + detail?.title"
    >
      <template v-if="detail"
        ><small>{{ detail.id }} · v{{ detail.version }}</small>
        <div class="bar" v-if="canWrite">
          <el-button @click="edit(detail)">编辑</el-button
          ><el-button
            v-if="unfinished(detail) && !detail.assignee"
            @click="act('claim_finding', detail)"
            >领取</el-button
          >
          <template
            v-if="
              unfinished(detail) &&
              detail.assignee &&
              (detail.assignee === me.user || me.admin)
            "
          >
            <el-button
              v-if="detail.assignee === me.user"
              @click="startTask('written', detail)"
              >登记已写</el-button
            >
            <el-button @click="startTask('release', detail)">{{
              detail.assignee === me.user ? "归还" : "管理员回收"
            }}</el-button>
            <el-button @click="startTask('assign', detail)">转交</el-button>
          </template>
          <el-button
            @click="
              retest = {
                conclusion: '',
                notes: '',
                evidence: [],
                retest_pending: false,
              }
            "
            >复测</el-button
          >
          <el-button v-if="detail.merged_into" @click="undoMerge"
            >撤销合并</el-button
          >
        </div>
        <details class="extras">
          <summary>通报记录（可选）</summary>
          <p>
            已通报时间 · {{ detail.notified_at || "未登记" }}　截止时间 ·
            {{ detail.deadline || "未设定" }}
          </p>
          <el-button
            v-if="canWrite && !detail.notified_at"
            @click="
              act('update_finding', detail, {
                notified_at: new Date().toISOString(),
              })
            "
            >登记已通报</el-button
          >
        </details>
        <div class="bar">
          <el-button @click="chooseCompare">对比其他记录</el-button
          ><el-button v-if="compare" @click="compare = null"
            >关闭对比</el-button
          >
          <el-button
            v-for="x in detail.pending_duplicates"
            @click="compareWith(x.target_id)"
            >查看疑似重复 · {{ x.reason }}</el-button
          >
        </div>
        <div v-if="comparing" class="extras">
          <div class="bar">
            <el-input
              v-model="compareQuery"
              clearable
              placeholder="输入编号或标题"
              @keyup.enter="searchCompare()"
            /><el-button @click="searchCompare()">查找</el-button
            ><el-button @click="comparing = false">取消</el-button>
          </div>
          <p v-if="checking">正在查找候选…</p>
          <p v-else-if="suggested">
            {{
              candidateTotal
                ? "找到 " +
                  candidateTotal +
                  " 条未关联候选，显示 " +
                  candidates.length +
                  " 条。请核对原文和证据。"
                : "没有未关联的候选。可按编号或关键词查找。"
            }}
            <el-button
              link
              @click="
                compareQuery = '';
                searchCompare();
              "
              >浏览全部</el-button
            >
          </p>
          <div class="compare-list">
            <p v-if="!suggested && !candidates.length">没有其他匹配的漏洞</p>
            <button
              type="button"
              v-for="x in candidates"
              @click="compareWith(x.id)"
            >
              {{ x.number }} · {{ x.title }}
              <small v-if="x.reasons">{{ x.reasons.join(" / ") }}</small>
            </button>
            <el-button v-if="compareCursor" @click="searchCompare(true)"
              >加载更多</el-button
            >
          </div>
        </div>
        <p v-if="pairDecision">
          当前判断 · {{ decisions[pairDecision.relation] }}　{{
            pairDecision.reason
          }}
        </p>
        <div class="pair">
          <div v-for="f in [detail, compare].filter(Boolean)" :key="f.id">
            <b v-if="compare">{{ f.number }} · {{ f.title }}</b
            ><small v-if="compare"
              >v{{ f.version }} · {{ f.discoveries.length }} 条来源 ·
              {{ f.attachments.length }} 个附件</small
            >
            <pre>{{ f.content || "无正文" }}</pre>
            <template v-if="compare">
              <details v-for="d in f.discoveries" class="evidence">
                <summary>
                  {{ d.source_ref || "未填来源" }} ·
                  {{ d.discovered_by || d.submitted_by }}
                </summary>
                <pre>{{ d.content || "无正文" }}</pre>
              </details>
              <button
                type="button"
                class="evidence"
                v-for="b in f.attachments"
                @click="viewFile(b)"
              >
                预览 · {{ b.path }}
              </button>
              <small v-if="f.missing.length"
                >缺失 {{ f.missing.join("、") }}</small
              >
            </template>
          </div>
        </div>
        <div
          v-if="
            compare &&
            canWrite &&
            !detail.archived &&
            !compare.archived &&
            !detail.merged_into &&
            !compare.merged_into
          "
          class="bar"
        >
          <el-button v-for="(v, k) in decisions" @click="link(k)">{{
            v
          }}</el-button>
          <el-button @click="link('merge_findings')"
            >合并至 {{ compare.number }}</el-button
          >
        </div>
        <p v-if="detail.missing.length">缺失 {{ detail.missing.join("、") }}</p>
        <el-dialog
          append-to-body
          :model-value="!!preview || !!previewText"
          title="附件预览"
          @close="closePreview"
          ><img v-if="preview" :src="preview" style="max-width: 100%" />
          <pre v-else>{{ previewText }}</pre>
        </el-dialog>
        <div class="bar" v-for="b in detail.attachments">
          <el-button @click="viewFile(b)">预览</el-button
          ><el-button
            @click="
              download('prepare_download', { attachment_id: b.id }, b.path)
            "
            >{{ b.path }} · {{ b.size }} B</el-button
          >
        </div>
        <History
          :key="detail.id"
          :finding="detail"
          :activity="activity"
          :lead="true"
          :write="canWrite"
          :states="states"
          :timezone="project.timezone"
          @open="open"
          @compare="compareWith"
          @restore="restoreRevision"
          @report="showReport"
          @source="(d) => act('add_discovery', detail, d)"
        /> </template
    ></el-drawer>
    <el-dialog
      :model-value="!!draft"
      :close-on-click-modal="!saving"
      :show-close="!saving"
      :close-on-press-escape="!saving"
      :title="draft?.id ? '编辑漏洞' : '登记漏洞'"
      @close="draft = null"
      ><template v-if="draft">
        <el-input placeholder="标题（可选）" v-model="draft.title" /><el-input
          type="textarea"
          :rows="9"
          placeholder="只提交已选片段"
          v-model="draft.content"
        /><el-input v-model="draft.tags" placeholder="标签，以逗号分隔" />
        <details class="extras">
          <summary>来源、通报与复测（可选）</summary>
          <div class="stack">
            <template v-if="!draft.id"
              ><el-input
                placeholder="来源引用，例如导出文件编号和条目位置"
                v-model="draft.source_ref" /><el-input
                placeholder="实际发现者"
                v-model="draft.discovered_by"
            /></template>
            <label
              >通报截止时间　<el-date-picker
                type="datetime"
                v-model="draft.deadline"
            /></label>
            <label
              >已通报时间　　<el-date-picker
                type="datetime"
                v-model="draft.notified_at"
            /></label>
            <small>仅记录通知时间，不会对外发送消息或更改写作进度。</small>
            <el-checkbox v-model="draft.retest_pending">待复测</el-checkbox>
          </div>
        </details>
        <div class="bar">
          <label class="picker"
            >添加文件<input
              type="file"
              multiple
              @change="pickFiles"
              :disabled="saving"
          /></label>
          <label class="picker"
            >选择插图目录<input
              type="file"
              webkitdirectory
              multiple
              @change="pickFiles"
              :disabled="saving" /></label
          ><small
            >证据可选。标题、正文、附件任选一项即可。可调整附件相对路径。</small
          >
        </div>
        <div v-for="(item, index) in files" class="bar">
          <el-input
            v-model="item.path"
            aria-label="附件相对路径"
            :disabled="saving || !!item.uploaded"
          /><small>{{ item.file.size }} B</small
          ><el-button :disabled="saving" @click="files.splice(index, 1)"
            >移除</el-button
          >
        </div>
        <el-button type="primary" :loading="saving" @click="save"
          >保存记录</el-button
        ></template
      ></el-dialog
    >
    <el-dialog
      :model-value="!!taskDialog"
      :title="taskTitles[taskDialog]"
      width="min(530px,94vw)"
      append-to-body
      :close-on-click-modal="false"
      :show-close="!submitting"
      :close-on-press-escape="!submitting"
      @close="taskDialog = ''"
    >
      <div class="stack" v-if="taskDialog">
        <small>共 {{ taskRows.length }} 条</small>
        <div style="max-height: 190px; overflow: auto">
          <div v-for="f in taskRows" :key="f.id">
            {{ f.number }} · {{ f.title }} · v{{ f.version }} · {{ f.assignee }}
          </div>
        </div>
        <template v-if="taskDialog === 'written'">
          <p>
            只登记已实际写入报告的条目，使用上列版本生成一份报告记录。未写计划中的对应条目将移出，不会登记交付。
          </p>
          <el-input
            v-model="taskName"
            placeholder="报告成品名称"
            maxlength="180"
          />
        </template>
        <template v-else>
          <el-select
            v-if="taskDialog === 'assign'"
            v-model="taskName"
            placeholder="选择接手人"
            filterable
          >
            <el-option
              v-for="id in Object.keys(project.members || {}).filter(
                (id) => !taskRows.some((f) => f.assignee === id),
              )"
              :value="id"
              :label="id"
            />
          </el-select>
          <p v-else>
            归还后其他成员可直接领取，对应未写项将移出常规计划，历史保留。
          </p>
          <el-input
            v-model="taskReason"
            :placeholder="
              taskDialog === 'assign'
                ? '转交理由'
                : '归还理由（回收他人时必填）'
            "
          />
        </template>
        <el-button type="primary" :loading="submitting" @click="submitTask"
          >确认{{ taskTitles[taskDialog] }}</el-button
        >
      </div>
    </el-dialog>
    <el-dialog
      :model-value="!!batchForm"
      @close="batchForm = null"
      title="新建报告批次"
    >
      <div v-if="batchForm" class="stack">
        <el-input v-model="batchForm.name" placeholder="批次名称" />
        <label
          >用途
          <el-select v-model="purpose"
            ><el-option
              v-for="(v, k) in purposes"
              :label="v"
              :value="k" /></el-select
        ></label>
        <label
          >写作负责人
          <el-select v-model="batchForm.owner"
            ><el-option
              v-for="(_, id) in project.members"
              :value="id"
              :label="String(id)" /></el-select
        ></label>
        <label v-if="purpose === 'regular'"
          >写作轮次 <el-input-number :min="1" v-model="batchForm.round"
        /></label>
        <small>已选 {{ ids.length }} 条，组批时锁定当前版本</small>
        <div v-for="x in selected">
          {{ x.number }} · {{ x.title }} · v{{ x.version }}
        </div>
        <el-button type="primary" @click="submitBatch">确认组批</el-button>
      </div></el-dialog
    >
    <el-dialog
      :model-value="!!report"
      :title="report?.name"
      @close="report = null"
      ><template v-if="report"
        ><div class="bar">
          <el-button @click="checkEvidence(report)">证据检查</el-button
          ><el-button
            type="primary"
            :disabled="!report.items.length"
            @click="shareSelection(report)"
            >复制给 Agent</el-button
          ><small
            >个人 Agent
            写完后登记已写，交给客户后直接登记已交付。部分交付时单独更新对应条目。</small
          >
        </div>
        <div
          class="bar"
          v-for="(i, j) in report.items"
          :draggable="editableReport"
          @dragstart="drag = Number(j)"
          @dragover.prevent
          @drop="reorder(Number(j))"
        >
          {{ i.number }} · {{ i.data.title }} · v{{ i.revision }}
          <el-tag v-if="i.current_version > i.revision" type="warning"
            >库存已到 v{{ i.current_version }}</el-tag
          >
          <el-button
            v-if="editableReport && i.status !== 'delivered'"
            link
            @click="
              updateReport('remove_report_items', {
                finding_ids: [i.finding_id],
              })
            "
            >移出</el-button
          >
          <el-select
            v-if="editableReport && i.status !== 'delivered'"
            :model-value="i.status"
            @change="(st) => itemStage(i, st)"
            ><el-option
              v-for="st in stages"
              :disabled="st === 'delivered' && i.status === 'planned'"
              :label="states[st]"
              :value="st" /></el-select
          ><span v-else>{{ states[i.status] }}</span>
          <el-button
            v-if="
              editableReport &&
              i.status !== 'delivered' &&
              i.current_version > i.revision
            "
            @click="refreshItem(i)"
            >刷新版本</el-button
          >
        </div>
        <div v-if="editableReport" class="bar">
          <el-button
            v-for="st in [...stages, 'cancelled']"
            :disabled="
              (st === 'delivered' && !batchReady) ||
              (st !== 'cancelled' && !report.items.length)
            "
            @click="transition(st)"
            >{{
              st === "cancelled" ? "取消批次" : "标记为" + states[st]
            }}</el-button
          >
        </div>
        <details class="extras">
          <summary>批次与交付历史</summary>
          <div v-for="h in report.history" class="person">
            {{ h.time.slice(0, 16).replace("T", " ") }} · {{ h.user }} ·
            {{
              ["release_finding", "record_written_report"].includes(h.action)
                ? (h.action === "release_finding" ? "归还 " : "转入报告 ") +
                  h.items.map((i) => i.number).join("、")
                : h.status === "reviewed"
                  ? "已审核（历史）"
                  : states[h.status] || h.action
            }}
            {{ h.reason }}
          </div>
        </details>
      </template></el-dialog
    >
  </div>
</template>
<style src="./workspace.css"></style>
