<script setup lang="ts">
import ProjectZone from "./ProjectZone.vue";
import { projectTime } from "./projectTime";
import { defineAsyncComponent, shallowRef, nextTick } from "vue";
import AssetLinks from "./AssetLinks.vue";
import { assetFields, type AssetQuery } from "./assets";
import FolderInput from "./FolderInput.vue";
import FindingList from "./FindingList.vue";
import PoolGuide from "./PoolGuide.vue";
import {
  Folder,
  FolderInput as MoveFolder,
  FolderOpen,
  MoreHorizontal,
  CheckCheck,
  ClipboardList,
  Download,
  Archive,
  RotateCcw,
  X,
  FilePlus2,
  ListChecks,
  History as HistoryIcon,
  Upload,
} from "@lucide/vue";
const History = defineAsyncComponent(() => import("./History.vue"));
const ProjectDateTime = defineAsyncComponent(
  () => import("./ProjectDateTime.vue"),
);
const Team = defineAsyncComponent(() => import("./Team.vue"));
import {
  Layers,
  LockKeyhole,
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
  ArrowLeft,
  ChevronRight,
  Bot,
  UsersRound,
  DatabaseBackup,
  CircleUserRound,
  Settings,
  Search,
  Plus,
  Star,
  ArrowUpNarrowWide,
  ArrowDownWideNarrow,
  Bookmark,
  Files,
  PencilLine,
  UserPlus,
  ChartColumn,
  ListTodo,
} from "@lucide/vue";
import { ref, onMounted, computed, watch } from "vue";
import { ElMessage } from "element-plus";
const pages = [
    "我的工作",
    "漏洞池",
    "疑似重复",
    "报告记录",
    "平台设置",
    "项目设置",
  ],
  icons = [LayoutDashboard, ShieldAlert, GitCompare, NotebookTabs];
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
const platformTab = ref("agent");
const settingsTabs = computed(() => [
  {
    id: "agent",
    title: "Agent 接入",
    icon: Bot,
    hint: "选择适合工作区的接入方式，配置个人助手。",
  },
  ...(me.value?.admin
    ? [
        {
          id: "accounts",
          title: "用户管理",
          icon: UsersRound,
          hint: "管理平台账号和管理员权限。在项目设置中分配项目访问权限。",
        },
        {
          id: "backup",
          title: "自动备份",
          icon: DatabaseBackup,
          hint: "设置全平台的备份计划，查看最近一次运行结果。",
        },
      ]
    : []),
  {
    id: "access",
    title: "我的账号",
    icon: CircleUserRound,
    hint: "查看当前身份、登录方式和文件上传限制。",
  },
]);
const activeSetting = computed(
  () =>
    settingsTabs.value.find((x) => x.id === platformTab.value) ??
    settingsTabs.value[0],
);
function switchSetting(id: string) {
  platformTab.value = id;
  window.scrollTo(0, 0);
}
function navigateSettings(e: KeyboardEvent) {
  const tabs = settingsTabs.value,
    i = tabs.indexOf(activeSetting.value);
  const index = {
    ArrowRight: i + 1,
    ArrowDown: i + 1,
    ArrowLeft: i - 1,
    ArrowUp: i - 1,
    Home: 0,
    End: tabs.length - 1,
  }[e.key];
  if (index === undefined) return;
  e.preventDefault();
  const id = tabs[(index + tabs.length) % tabs.length].id;
  switchSetting(id);
  document.getElementById("setting-" + id)?.focus();
}
function openPlatform(tab: string) {
  switchSetting(tab);
  if (page.value !== 4) go(4);
}
const users = ref<any[]>([]),
  compact = ref(false),
  advanced = ref(false),
  newProject = ref(false),
  projectName = ref(""),
  projectZone = ref("Asia/Shanghai"),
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
  folder: params.get("folder") ?? undefined,
  asset: val("asset"),
  linked_ip: val("linked_ip"),
  linked_host: val("linked_host"),
  linked_company: val("linked_company"),
  port: val("port"),
  all_terms: val("all_terms"),
  any_terms: val("any_terms"),
  exclude_terms: val("exclude_terms"),
  full_text: val("full_text") === "true",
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
  Object.fromEntries(
    Object.entries(filter.value).filter(
      ([key, v]) => v || (key === "folder" && v === ""),
    ),
  ),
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
  ...Object.fromEntries(
    ["all_terms", "any_terms", "exclude_terms"].map((k) => [
      k,
      filter.value[k] ? parseTags(filter.value[k]) : undefined,
    ]),
  ),
  port: filter.value.port ? Number(filter.value.port) : undefined,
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
  for (const key of ["all_terms", "any_terms", "exclude_terms"])
    if (rest[key]) filter.value[key] = rest[key].join(",");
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
  pool = shallowRef<any>({ items: [] }),
  selected = shallowRef<any[]>([]),
  project = ref<any>({}),
  reports = shallowRef<any[]>([]),
  busy = ref(false),
  listBusy = ref(false),
  error = ref(""),
  detail = shallowRef<any>(),
  compare = ref<any>(),
  report = ref<any>(),
  draft = ref<any>(),
  files = ref<{ file: File; path: string; uploaded?: string }[]>([]),
  saving = ref(false),
  listPage = ref(1),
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
async function api(
  n: string,
  a: any = {},
  write = false,
  signal?: AbortSignal,
) {
  const control = n.startsWith("control/");
  const body = {
    ...(!control &&
    ![
      "get_context",
      "list_projects",
      "create_project",
      "search_all_findings",
    ].includes(n)
      ? { project_id: pid.value }
      : {}),
    ...a,
    ...(write ? { idempotency_key: a.idempotency_key ?? requestKey() } : {}),
  };
  const res = await fetch("/api/v1/" + (control ? n : group(n) + "/" + n), {
    signal,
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
          note_conflict: "备注已被修改，请复制本次输入，刷新后再编辑",
          version_conflict: "版本已变化，请刷新后重试",
          view_exists: "视图名称已存在，可选择覆盖已有视图",
          conflicting_range: "相对时间和具体日期不能同时使用",
          invalid_folder:
            "请检查文件夹路径，各级名称不能为空，路径最长 256 个字符",
          invalid_asset_ips:
            "关联 IP 请填写单个 IPv4 或 IPv6 地址，每类最多 32 项",
          invalid_asset_hosts:
            "主机请填短名或域名，不含协议、端口和路径，每类最多 32 项",
          invalid_asset_companies:
            "公司名称须为 1 到 160 个字符，每类最多 32 项",
          invalid_asset: "请输入完整 IP、CIDR、域名或 *.example.com",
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
  const [context, list] = await Promise.all([
    api("get_context"),
    api("list_projects"),
  ]);
  me.value = context;
  projects.value = list.items;
  if (!projects.value.some((p) => p.id === pid.value))
    pid.value =
      projects.value.find((p) => p.id === me.value.default_project_id)?.id ||
      projects.value[0]?.id ||
      "";
  await load();
}
let loadId = 0;
let listRequest: AbortController | undefined;
const listTop = ref<HTMLElement>();
const guideOpen = ref(false);
const selectionTop = ref<HTMLElement>();
const showSelection = ref(false);
const moreActions = ref(false);
const onPage = computed(() => {
  const keys = new Set(pool.value.items.map((r) => r.id));
  return selected.value.filter((r) => keys.has(r.id)).length;
});
function clearSelection() {
  selected.value = [];
  moreActions.value = showSelection.value = false;
}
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
let statsRequest = 0;
const statsError = ref(false);
async function refreshPoolStats() {
  const id = ++statsRequest,
    projectId = pid.value;
  statsError.value = false;
  try {
    const result = await api("get_statistics");
    if (id === statsRequest && pid.value === projectId && page.value === 1)
      stats.value = result;
  } catch {
    if (id === statsRequest && pid.value === projectId) statsError.value = true;
  }
}
const folders = shallowRef<{ folder: string; count: number }[]>([]);
let folderArchiveMode: boolean | undefined;
const folderError = ref(false);
const namedFolders = computed(() =>
  folders.value.filter((item) => item.folder),
);
const folderValue = computed(() =>
  filter.value.folder === undefined ? "/" : filter.value.folder || "//",
);
const moveRows = shallowRef<any[]>([]);
const destination = ref("");
const moving = ref(false);
let folderRequest = 0;
async function loadFolders() {
  folderArchiveMode = arch.value;
  const request = ++folderRequest,
    projectId = pid.value;
  folderError.value = false;
  try {
    const result = await api("list_folders", { include_archived: arch.value });
    if (request === folderRequest && projectId === pid.value)
      folders.value = result.items;
  } catch {
    if (request === folderRequest && projectId === pid.value)
      folderError.value = true;
  }
}
function selectFolder(path: string) {
  if (selected.value.length && !confirm("切换文件夹会清除当前勾选，继续吗？"))
    return;
  if (path === "/") delete filter.value.folder;
  else filter.value.folder = path === "//" ? "" : path;
  load(false, true);
}
const noteRows = shallowRef<any[]>([]),
  noteText = ref(""),
  savingNote = ref(false);
function editNotes(rows: any[]) {
  noteRows.value = rows;
  noteText.value = rows.length === 1 ? rows[0].note || "" : "";
}
async function saveNotes() {
  const rows = noteRows.value,
    projectId = pid.value,
    text = noteText.value.trim();
  if (savingNote.value || !rows.length || (rows.length > 1 && !text)) return;
  const items = rows.map((row) => ({
    finding_id: row.id,
    expected_version: row.version,
    expected_note_version: row.note_version ?? 0,
    note: rows.length > 1 && row.note ? row.note + "\n" + text : text,
  }));
  if (items.some((item) => item.note.length > 2000))
    return ElMessage.warning("追加后有备注超过 2000 字，请缩短内容");
  savingNote.value = true;
  try {
    const result = await api("batch_set_finding_notes", { items }, true);
    if (projectId !== pid.value) return;
    const changes = new Map<string, any>(
      result.items.map((item: any) => [item.id, item]),
    );
    function update(row: any) {
      const change = changes.get(row.id);
      if (!change || row.note_version > change.note_version) return row;
      const { note, note_version, note_by, note_at } = change;
      return { ...row, note, note_version, note_by, note_at };
    }
    pool.value = { ...pool.value, items: pool.value.items.map(update) };
    selected.value = selected.value.map(update);
    if (detail.value) detail.value = update(detail.value);
    noteRows.value = [];
    ElMessage.success(text ? "备注已保存" : "备注已清空");
  } finally {
    savingNote.value = false;
  }
}
function startMove(rows: any[]) {
  destination.value = rows.length === 1 ? rows[0].folder || "" : "";
  moveRows.value = [...rows];
}
async function moveFindings() {
  if (moving.value || !moveRows.value.length) return;
  const folder = destination.value
    .split("/")
    .map((part) => part.trim())
    .join("/");
  const items = moveRows.value
    .filter((row) => (row.folder || "") !== folder)
    .map((row) => ({
      finding_id: row.id,
      expected_version: row.version,
      folder,
    }));
  if (!items.length) return ElMessage.info("所选记录已在这个位置");
  moving.value = true;
  try {
    await api("batch_update_findings", { items }, true);
    moveRows.value = [];
    detail.value = null;
    ElMessage.success(
      "已将 " +
        items.length +
        " 条记录移至" +
        (folder ? "「" + folder + "」" : "未分类"),
    );
    await load();
  } finally {
    moving.value = false;
  }
}
function filterAsset(key: AssetQuery, value: string) {
  if (
    selected.value.length &&
    !confirm("按关联资产筛选会清除当前勾选，继续吗？")
  )
    return;
  if (value) {
    detail.value = null;
    const entering = page.value !== 1;
    resetPage(1);
    if (entering) void refreshPoolStats();
    filter.value = { [key]: value };
  } else delete filter.value[key];
  load(false, true).then(() =>
    listTop.value?.scrollIntoView({ block: "start" }),
  );
}
const assetChoices = computed(() =>
  Object.fromEntries(
    assetFields.map(({ field }) => [
      field,
      Array.from(
        new Set<string>(pool.value.items.flatMap((row) => row[field] || [])),
      ),
    ]),
  ),
);
function showStage(stage: string) {
  if (selected.value.length && !confirm("切换状态会清除当前勾选，继续吗？"))
    return;
  filter.value = {};
  advanced.value = false;
  q.value = "";
  arch.value = false;
  queue.value = stage;
  load(false, true).then(() => {
    if (window.matchMedia("(max-width: 780px)").matches)
      listTop.value?.scrollIntoView({ block: "start" });
  });
}
const searchRequest = computed(() =>
  JSON.stringify({ project_id: pid.value, ...searchArgs.value }),
);
const lastSearch = ref("");
const pageSizes = [10, 20, 50, 100];
const sizeKey = "findinghub.listPageSize";
const savedSize = Number(window.localStorage.getItem(sizeKey));
const pageSize = ref(pageSizes.includes(savedSize) ? savedSize : 20);
const pageCount = computed(() =>
  Math.ceil((pool.value.total ?? 0) / pageSize.value),
);
function resizeList(event: Event) {
  const select = event.target as HTMLSelectElement;
  const size = Number(select.value);
  select.value = String(pageSize.value);
  void load(1, true, size);
}
async function load(
  requestedPage: number | false = false,
  searchOnly = false,
  size = pageSize.value,
) {
  if (requestedPage && busy.value) return;
  listRequest?.abort();
  const controller = new AbortController();
  listRequest = controller;
  const id = ++loadId;
  const query = searchRequest.value;
  const paging = requestedPage && query === lastSearch.value;
  const target = paging ? requestedPage : 1;
  if (!paging) {
    lastSearch.value = "";
    listPage.value = 1;
    clearSelection();
  }
  listBusy.value = !!requestedPage || searchOnly;
  busy.value = true;
  error.value = "";
  history.replaceState(
    {},
    "",
    "?" +
      new URLSearchParams({
        ...(activeFilters.value as Record<string, string>),
        ...(page.value === 4 ? {} : { project: pid.value }),
        page: String(page.value),
        queue: queue.value,
        q: q.value,
        arch: String(arch.value),
        sort: sort.value,
      }),
  );
  try {
    const currentPage = page.value;
    const full = !searchOnly && !requestedPage;
    if (
      currentPage < 3 &&
      pid.value &&
      (full || folderArchiveMode !== arch.value)
    )
      void loadFolders();
    if (currentPage === 1 && pid.value && full) void refreshPoolStats();
    if (currentPage === 0 && me.value.admin && full) void backupHealth(id);
    const [accounts, info, summary, batches, results] = await Promise.all([
      currentPage >= 4 && me.value.admin ? api("control/users") : null,
      pid.value && full && currentPage !== 4 ? api("get_project") : null,
      pid.value && full && currentPage === 0 ? api("get_statistics") : null,
      pid.value && full && currentPage < 4 ? api("list_reports") : null,
      pid.value && currentPage < 3
        ? api(
            "search_findings",
            {
              ...searchArgs.value,
              page_number: target,
              limit: size,
            },
            false,
            controller.signal,
          )
        : null,
    ]);
    if (id !== loadId) return;
    if (accounts) users.value = accounts.items;
    if (info) project.value = info;
    if (summary) stats.value = summary;
    if (batches) reports.value = batches.items;
    if (results) {
      lastSearch.value = query;
      pool.value = results;
      if (size !== pageSize.value) {
        pageSize.value = size;
        window.localStorage.setItem(sizeKey, String(size));
      }
      listPage.value = Math.min(target, pageCount.value || 1);
      if (paging) {
        await nextTick();
        listTop.value?.scrollIntoView({ block: "start" });
      }
    }
  } catch (e: any) {
    if (id !== loadId) return;
    if (searchOnly || requestedPage) {
      if (!paging) pool.value = { items: [] };
      ElMessage.error(e.message);
    } else error.value = e.message;
  } finally {
    if (id === loadId) busy.value = false;
  }
}
const cross = ref<any>(),
  crossBusy = ref(false);
async function across(next = false) {
  if (crossBusy.value) return;
  if (!next && filter.value.report_id)
    return ElMessage.warning("请先清除当前项目的报告记录筛选");
  const origin = loadId;
  const query = next ? cross.value.query : { ...searchArgs.value };
  crossBusy.value = true;
  try {
    const result = await api("search_all_findings", {
      ...query,
      cursor: next ? cross.value.next_cursor : undefined,
    });
    if (origin !== loadId || (next && !cross.value)) return;
    cross.value = {
      ...result,
      query,
      items: next ? [...cross.value.items, ...result.items] : result.items,
    };
  } catch (e: any) {
    if (origin === loadId) ElMessage.error(e.message);
  } finally {
    crossBusy.value = false;
  }
}
async function visitMatch(item: any) {
  if (selected.value.length && !confirm("打开记录将清除当前勾选，继续吗？"))
    return;
  cross.value = undefined;
  pid.value = item.project_id;
  resetProject();
  const pending = go(1);
  const request = loadId;
  await pending;
  if (request === loadId && pid.value === item.project_id && !error.value)
    await open(item.id);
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
function resetProject() {
  ++detailRequest;
  folderArchiveMode = undefined;
  ++folderRequest;
  folders.value = [];
  folderError.value = false;
  moveRows.value = [];
  project.value = {};
  stats.value = {};
  reports.value = [];
  pool.value = { items: [] };
}
function changeProject() {
  resetProject();
  go(0);
}
function resetPage(i: number, k = "", guide = false) {
  guideOpen.value = guide;
  batchQuery.value = "";
  batchFilter.value = "all";
  filter.value = {};
  advanced.value = false;
  page.value = i;
  queue.value = k;
  q.value = "";
  arch.value = false;
}
function go(i: number, k = "", guide = false) {
  resetPage(i, k, guide);
  return load();
}
async function createProject() {
  const name = projectName.value.trim();
  if (name) {
    pid.value = (
      await api("create_project", { name, timezone: projectZone.value }, true)
    ).id;
    newProject.value = false;
    projectName.value = "";
    projectZone.value = "Asia/Shanghai";
    resetProject();
    resetPage(0);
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
function shareSelection(batch?: any, rows = selected.value) {
  const items = batch
    ? batch.items.map((i) => ({
        number: i.number,
        finding_id: i.finding_id,
        revision: i.revision,
      }))
    : rows.map((i) => ({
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
    : {
        project_id: pid.value,
        finding_ids: rows.map((i) => i.id),
        expected_versions: Object.fromEntries(
          rows.map((i) => [i.id, i.version]),
        ),
      };
  handoff.value = JSON.stringify(
    {
      source: "FindingHub",
      preflight: {
        tool: "check_evidence",
        arguments: {
          project_id: pid.value,
          ...(batch
            ? { report_id: batch.id }
            : { finding_ids: rows.map((i) => i.id) }),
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
    retest_pending:
      f?.retest_pending ?? (f?.tags.includes("待复测") && !f.retests?.length),
    folder: f ? f.folder || "" : filter.value.folder || "",
    title: f?.title || "",
    content: f?.content || "",
    tags: f?.tags.join(",") || "",
    ...Object.fromEntries(
      assetFields.map(({ field }) => [field, [...(f?.[field] || [])]]),
    ),
    deadline: f?.deadline,
    id: f?.id,
    version: f?.version,
    attachments: f?.attachments || [],
    removed: new Set<string>(),
  };
}
const retained = computed(() =>
  (draft.value?.attachments || []).filter(
    (b: { id: string }) => !draft.value.removed.has(b.id),
  ),
);
function toggleAttachment(id: string) {
  const removed = draft.value.removed;
  if (!removed.has(id)) removed.add(id);
  else if (retained.value.length + files.value.length >= 500)
    ElMessage.warning("每条漏洞最多 500 个文件，请先移除其他文件");
  else removed.delete(id);
}
function pickFiles(e: Event) {
  const input = e.target as HTMLInputElement;
  const additions = Array.from(input.files || []).map((file) => ({
    file,
    path: file.webkitRelativePath || file.name,
  }));
  if (additions.some((x) => x.file.size > me.value.max_bytes))
    ElMessage.error("文件超过单文件限制");
  else if (files.value.length + additions.length + retained.value.length > 500)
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
    attachment_ids = retained.value.map((b: { id: string }) => b.id);
  const paths = [
    ...retained.value.map((b: { path: string }) => b.path),
    ...files.value.map((f) => f.path),
  ].map((path) => path.normalize().toLowerCase());
  const names = new Set(paths);
  if (names.size !== paths.length)
    throw Error("存在同名附件，请移除旧附件或调整相对路径");
  for (const path of paths) {
    for (let i = path.indexOf("/"); i >= 0; i = path.indexOf("/", i + 1))
      if (names.has(path.slice(0, i)))
        throw Error("文件名与目录名冲突，请调整附件相对路径");
  }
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
  const payload = {
    finding_id: d.id,
    expected_version: d.version,
    note: d.id ? undefined : d.note?.trim() || undefined,
    notified_at: d.notified_at || undefined,
    clear_deadline: d.id && !d.deadline ? true : undefined,
    clear_notified_at: d.id && !d.notified_at ? true : undefined,
    source_ref: d.source_ref || undefined,
    discovered_by: d.discovered_by || undefined,
    retest_pending: d.retest_pending,
    folder: d.folder || (d.id && detail.value?.folder ? "" : undefined),
    title: d.title,
    content: d.content,
    tags: parseTags(d.tags),
    ...Object.fromEntries(assetFields.map(({ field }) => [field, d[field]])),
    attachment_ids,
    deadline: d.deadline || undefined,
  };
  // A response can be lost after commit. Only reuse the key for an identical draft.
  const signature = JSON.stringify(payload);
  if (d.lastPayload !== signature) {
    d.lastPayload = signature;
    d.saveKey = requestKey();
  }
  const saved = await api(
    d.id ? "update_finding" : "create_finding",
    { ...payload, idempotency_key: d.saveKey },
    true,
  );
  if (saved.missing?.length)
    ElMessage.warning("已保存，仍缺少 " + saved.missing.join("、"));
  else ElMessage.success("已保存 " + saved.number);
  draft.value = detail.value = null;
  await load();
}
let detailRequest = 0;
async function open(id: string) {
  const token = ++detailRequest,
    projectId = pid.value;
  const record = await api("get_finding", { finding_id: id });
  if (token !== detailRequest || projectId !== pid.value) return;
  detail.value = record;
  compare.value = null;
  comparing.value = false;
  candidates.value = [];
}
async function loadActivity(id: string) {
  return (await api("get_activity", { finding_id: id })).items;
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
const savingRetest = ref(false);
async function submitRetest() {
  if (savingRetest.value || !retest.value?.conclusion.trim()) return;
  savingRetest.value = true;
  try {
    await act("add_retest", detail.value, retest.value);
    retest.value = null;
  } finally {
    savingRetest.value = false;
  }
}
function unfinished(f: any) {
  return (
    !f.archived &&
    !f.merged_into &&
    ["unscheduled", "planned"].includes(f.writing_status)
  );
}
const canClaim = computed(() =>
  selected.value.every((f) => unfinished(f) && !f.assignee),
);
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
const taskTitle = computed(() =>
  taskDialog.value === "assign" && taskRows.value.every((row) => !row.assignee)
    ? "分配给成员"
    : taskTitles[taskDialog.value],
);
const recipients = computed(() => {
  const excluded = new Set(taskRows.value.map((row) => row.assignee));
  const workload = statsError.value ? null : stats.value.workload;
  const members: string[] =
    project.value.active_members ?? Object.keys(project.value.members || {});
  return members
    .filter((id) => !excluded.has(id))
    .map((id) => ({
      id,
      count: workload ? (Object.hasOwn(workload, id) ? workload[id] : 0) : null,
    }))
    .sort((a, b) => a.count - b.count || a.id.localeCompare(b.id));
});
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
          : "已安排 " + name + " 负责 " + rows.length + " 条记录",
    );
    await load();
  } finally {
    submitting.value = false;
  }
}
const bulkBusy = ref(false);
async function bulk(n: string, prepareAgent = false) {
  if (bulkBusy.value) return;
  const rows = selected.value,
    projectId = pid.value;
  bulkBusy.value = true;
  try {
    const data = {
      action: n.split("_")[0],
      items: rows.map((f) => ({
        finding_id: f.id,
        expected_version: f.version,
      })),
    };
    await api("batch_manage_findings", { ...data, dry_run: true }, true);
    if (pid.value !== projectId || rows !== selected.value) return;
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
          rows.map((f) => f.number).join("、") +
          (prepareAgent ? "。领取后生成资料清单，不会自动发送。" : ""),
      )
    ) {
      const result = await api("batch_manage_findings", data, true);
      if (pid.value !== projectId) return;
      if (prepareAgent) shareSelection(undefined, result.items);
      ElMessage.success(
        (n === "claim_finding"
          ? "已领取"
          : n === "archive_finding"
            ? "已归档"
            : "已恢复") +
          " " +
          data.items.length +
          " 条记录",
      );
      await load();
    }
  } finally {
    bulkBusy.value = false;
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
let previewRequest = 0;
watch(detail, closePreview);
async function viewFile(b: any) {
  closePreview();
  const request = previewRequest;
  const r = await api("prepare_download", { attachment_id: b.id }, true);
  if (request !== previewRequest) return;
  const res = await fetch(r.url, { headers: auth() });
  if (!res.ok) throw Error("下载失败");
  const blob = await res.blob();
  if (request !== previewRequest) return;
  if (/\.(png|jpe?g|webp|gif)$/i.test(b.path))
    preview.value = URL.createObjectURL(blob);
  else {
    const text = await blob.slice(0, 65536).text();
    if (request === previewRequest) previewText.value = text || "空文件";
  }
}
function closePreview() {
  ++previewRequest;
  if (preview.value) URL.revokeObjectURL(preview.value);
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
  if (
    confirm(
      "将恢复所选版本的标题、正文、附件、文件夹、关联资产、标签、通报与复测标记等资料，并创建新修订。确认恢复？",
    )
  )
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
      <div class="orbit" aria-hidden="true">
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
  <div
    v-else
    class="layout"
    :class="{ compact: compact && page !== 4, 'platform-layout': page === 4 }"
  >
    <aside>
      <b class="brand"
        ><i><Layers /></i> FindingHub</b
      >
      <button v-if="page === 4" class="return-project" @click="go(0)">
        <ArrowLeft :size="16" />返回工作空间
      </button>
      <template v-else>
        <el-select v-model="pid" @change="changeProject" placeholder="选择项目"
          ><el-option
            v-for="p in projects"
            :key="p.id"
            :value="p.id"
            :label="p.name + (p.archived ? ' · 已归档' : '')"
        /></el-select>
        <div class="project-actions">
          <button class="addProject" @click="newProject = true">
            <Plus :size="15" />新建项目
          </button>
          <button v-if="pid" :class="{ active: page === 5 }" @click="go(5)">
            <Settings2 :size="14" />项目设置
          </button>
        </div>
        <small>工作空间</small></template
      >
      <nav v-if="page !== 4" aria-label="项目工作空间">
        <button
          v-for="(p, i) in pages.slice(0, 4)"
          :key="p"
          :class="{ active: i === page }"
          @click="go(i, i === 2 ? 'duplicate' : '')"
        >
          <el-icon><component :is="icons[i]" /></el-icon>{{ p }}
        </button>
      </nav>
      <nav v-if="page !== 4" class="platform-nav" aria-label="平台">
        <button @click="openPlatform('agent')">
          <el-icon><Settings /></el-icon>平台设置
        </button>
      </nav>
      <template v-else>
        <small>平台设置</small>
        <nav
          class="settings-nav"
          role="tablist"
          aria-label="平台设置"
          @keydown="navigateSettings"
        >
          <button
            v-for="item in settingsTabs"
            :key="item.id"
            :id="'setting-' + item.id"
            role="tab"
            :aria-selected="item.id === activeSetting.id"
            aria-controls="settings-panel"
            :tabindex="item.id === activeSetting.id ? 0 : -1"
            :class="{ active: item.id === activeSetting.id }"
            @click="switchSetting(item.id)"
          >
            <component :is="item.icon" :size="19" />{{ item.title }}
          </button>
        </nav>
      </template>
      <footer>
        <span class="avatar">{{ me.name[0].toUpperCase() }}</span><button
          @click="openPlatform('access')"
        >
          <span class="truncate" :title="me.name">{{ me.name }}</span><small>{{
            me.admin ? "平台管理员" : "团队成员"
          }}</small></button
        ><button aria-label="退出" title="退出" @click="logout">
          <LogOut :size="17" />
        </button>
      </footer>
    </aside>
    <main v-loading="busy && !listBusy">
      <div class="top">
        <button
          v-if="page !== 4"
          :aria-label="compact ? '展开侧栏' : '收起侧栏'"
          @click="compact = !compact"
        >
          <PanelLeft :size="18" /></button
        ><Settings v-else :size="18" />
        <b class="truncate" :title="page === 4 ? '平台设置' : project.name">{{
          page === 4 ? "平台设置" : project.name || "工作空间"
        }}</b>
        <ChevronRight :size="15" />{{
          page === 4 ? activeSetting.title : pages[page]
        }}
        <div class="spacer" />
        <button class="mobile-exit" aria-label="退出登录" @click="logout">
          <LogOut :size="17" />退出
        </button>
        <button @click="openPlatform('access')" class="account">
          <span class="avatar">{{ me.name[0].toUpperCase() }}</span><span
            class="truncate"
            :title="me.name"
            >{{ me.name }}</span
          ><ChevronDown :size="14" />
        </button>
      </div>
      <header>
        <div>
          <h1>{{ page === 4 ? activeSetting.title : pages[page] }}</h1>
          <small v-if="page === 4">{{ activeSetting.hint }}</small>
          <small v-else-if="pid"
            >{{ me.admin ? "管理员" : "项目成员" }}　·　{{
              Object.keys(project.members || {}).length
            }}
            位成员　·　{{ project.timezone }}</small
          >
        </div>
        <div class="bar" v-if="pid && page !== 4">
          <el-button
            v-if="page === 5 && !project.archived"
            :icon="Star"
            :disabled="me.default_project_id === pid"
            @click="settingsDefault"
            >{{
              me.default_project_id === pid ? "已设为默认项目" : "设为默认项目"
            }}</el-button
          >
          <el-button @click="panel = '操作记录'"
            ><HistoryIcon :size="15" />操作记录</el-button
          >
          <el-button v-if="page < 4 && canWrite" @click="panel = '批量导入'"
            ><Upload :size="15" />批量导入</el-button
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
        :timezone="project.timezone"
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
      <el-empty
        v-else-if="!pid && page !== 4"
        description="先新建项目来存放漏洞和报告。如果要加入已有项目，请联系项目管理员。"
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
            ><el-button link @click="openPlatform('backup')"
              >查看平台备份</el-button
            ></el-alert
          >
          <div class="work-next getting-started">
            <b>第一次使用？</b>
            <span>登记漏洞 → 领取撰写 → 登记已写 → 确认交付</span>
            <button @click="go(1, '', true)">
              到漏洞池查看每一步 <ArrowUpRight :size="15" />
            </button>
          </div>
          <div class="overview">
            <article>
              <div class="line">
                <h3><ListTodo :size="19" />工作队列</h3>
                <button @click="inventory">我提交或发现的待领取项</button
                ><button v-if="stats.overdue" @click="go(1, 'overdue')">
                  通报逾期 {{ stats.overdue }}
                </button>
                <button @click="go(1)">
                  全部漏洞 <ArrowUpRight :size="14" />
                </button>
              </div>
              <section>
                <button
                  v-for="(label, k) in queues"
                  :key="k"
                  :data-queue="k"
                  @click="go(1, k)"
                >
                  <i><component :is="badges[k]" :size="19" /></i>
                  <div>
                    {{ label }}<strong>{{ stats[k] || 0 }}</strong>
                  </div>
                </button>
              </section>
            </article>
            <article>
              <div class="line">
                <h3><ChartColumn :size="19" />漏洞登记趋势</h3>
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
        <article v-if="page === 2" class="duplicate-help">
          <h3>如何查重？</h3>
          <p>
            这里列出已标记为「疑似重复」的记录。要查找新候选，请在漏洞池打开一条记录，点「对比其他记录」。平台按正文、来源、标题、标签以及资产、接口、参数、漏洞类型和根因推荐候选，不会自动合并。
          </p>
          <small
            >可以直接告诉
            Agent「帮我查重当前项目，列出候选编号、相同点和差异，先别修改。」</small
          >
          <el-button link type="primary" @click="go(1)">去漏洞池</el-button>
        </article>
        <PoolGuide
          v-model="guideOpen"
          v-if="page === 1"
          :stats="stats"
          :failed="statsError"
          :queue="queue || ''"
          :writable="canWrite"
          :filtered="!!q || arch || !!Object.keys(activeFilters).length"
          @stage="showStage"
          @retry="refreshPoolStats"
          @create="edit()"
          @reports="go(3)"
        />
        <article class="pool" ref="listTop">
          <div class="pool-title">
            <h3>
              {{ page === 0 ? "最近登记" : "漏洞列表" }}
              <span>{{ pool.total ?? 0 }}</span>
            </h3>
            <small
              v-if="
                !namedFolders.length &&
                filter.folder === undefined &&
                !folderError
              "
              >点击标题查看详情，勾选记录可跨页批量处理</small
            >
            <div v-else class="folder-browser">
              <el-button v-if="folderError" link @click="loadFolders"
                >目录加载失败，重试</el-button
              >
              <el-select
                :model-value="folderValue"
                aria-label="按文件夹筛选"
                filterable
                @change="selectFolder"
                :title="filter.folder ?? '全部文件夹'"
              >
                <template #prefix><FolderOpen :size="16" /></template>
                <el-option label="全部文件夹" value="/" />
                <el-option label="未分类" value="//"
                  ><span>未分类</span
                  ><small class="folder-total">{{
                    folders.find((x) => !x.folder)?.count
                  }}</small></el-option
                >
                <el-option
                  v-if="
                    filter.folder &&
                    !namedFolders.some((x) => x.folder === filter.folder)
                  "
                  :label="filter.folder"
                  :value="filter.folder"
                />
                <el-option
                  v-for="item in namedFolders"
                  :key="item.folder"
                  :label="item.folder"
                  :value="item.folder"
                >
                  <div class="folder-choice" :title="item.folder">
                    <Folder :size="14" /><span class="truncate">{{
                      item.folder
                    }}</span
                    ><small>{{ item.count }}</small>
                  </div>
                </el-option>
              </el-select>
            </div>
          </div>
          <div
            class="asset-filter"
            v-if="assetFields.some((a) => filter[a.query])"
          >
            <template v-for="a in assetFields" :key="a.field">
              <button
                v-if="filter[a.query]"
                @click="filterAsset(a.query, '')"
                :title="'移除此条件 · ' + filter[a.query]"
              >
                <span class="truncate"
                  >关联{{ a.label }} · {{ filter[a.query] }}</span
                ><X :size="14" />
              </button>
            </template>
          </div>
          <div class="bar search-tools">
            <el-input
              v-model="q"
              :prefix-icon="Search"
              placeholder="搜索编号、标题或正文"
              clearable
              @clear="load(false, true)"
              @keyup.enter="load(false, true)"
              ><template #suffix
                ><button type="button" @click="load(false, true)">
                  搜索
                </button></template
              ></el-input
            >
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
                label="转交给我的未写项"
                value="incoming" /><el-option
                label="已领取 · 全部成员"
                value="writing" /><el-option
                label="已交付"
                value="delivered" /><el-option
                label="领取满 7 天未写"
                value="stale" /><el-option
                label="未安排常规写作"
                value="unscheduled" /><el-option
                label="通报逾期"
                value="overdue" /><el-option
                label="资料不完整"
                value="incomplete"
            /></el-select>
            <el-button :aria-expanded="advanced" @click="advanced = !advanced"
              ><SlidersHorizontal :size="15" />筛选
              {{ Object.keys(activeFilters).length || "" }}</el-button
            >
            <el-checkbox v-model="arch" @change="load(false, true)"
              >含归档与合并</el-checkbox
            ><el-button
              :icon="sort === 'asc' ? ArrowUpNarrowWide : ArrowDownWideNarrow"
              @click="
                sort = sort === 'asc' ? 'desc' : 'asc';
                load(false, true);
              "
              >{{ sort === "asc" ? "最早" : "最新" }}</el-button
            >
            <el-button :icon="Files" :loading="crossBusy" @click="across()"
              >跨项目搜索</el-button
            >
            <el-button :icon="Bookmark" @click="showViews">我的视图</el-button>
          </div>
          <section v-if="advanced" class="extended-search">
            <div class="bar">
              <b>资产与全文</b>
              <el-checkbox v-model="filter.full_text">扩展全文搜索</el-checkbox>
            </div>
            <small
              >资产或组合条件会自动搜索自定义字段、标签、来源、原始贡献和附件路径。关键词用逗号分隔。</small
            >
            <div class="asset-fields">
              <label v-for="a in assetFields" :key="a.query"
                >关联{{ a.label }}（精确）
                <el-input
                  v-model.trim="filter[a.query]"
                  clearable
                  :placeholder="a.example"
                  @keyup.enter="load(false, true)"
                />
              </label>
            </div>
            <div class="query-fields">
              <label
                >IP、网段或域名<el-input
                  v-model.trim="filter.asset"
                  clearable
                  placeholder="精确 IP、CIDR 或 *.example.com"
              /></label>
              <label
                >端口<el-input
                  v-model.trim="filter.port"
                  type="number"
                  min="1"
                  max="65535"
                  placeholder="1–65535"
              /></label>
              <label
                >全部包含<el-input
                  v-model="filter.all_terms"
                  clearable
                  placeholder="词一，词二"
              /></label>
              <label
                >任一包含<el-input
                  v-model="filter.any_terms"
                  clearable
                  placeholder="词一，词二"
              /></label>
              <label
                >排除<el-input
                  v-model="filter.exclude_terms"
                  clearable
                  placeholder="不包含这些词"
              /></label>
            </div>
            <div class="bar">
              <el-button type="primary" @click="load(false, true)"
                >搜索本项目</el-button
              >
              <el-button :loading="crossBusy" @click="across()"
                >搜索全部可见项目</el-button
              >
            </div>
          </section>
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
            ><small>按 {{ project.timezone }} 筛选登记时间</small>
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
            <ProjectDateTime
              :zone="project.timezone"
              label="开始（含）"
              v-model="filter.start"
              :disabled="!!filter.period"
            /><ProjectDateTime
              :zone="project.timezone"
              label="结束（不含）"
              v-model="filter.end"
              :disabled="!!filter.period"
            />
            <el-checkbox v-model="filter.mine"
              >我提交或发现的未安排项</el-checkbox
            ><el-checkbox v-model="filter.unclaimed">无人认领</el-checkbox
            ><el-button type="primary" @click="load(false, true)"
              >应用</el-button
            ><el-button @click="go(1)">重置</el-button>
          </div>
          <div
            v-loading="busy && listBusy"
            :aria-busy="busy"
            :inert="busy || bulkBusy"
            class="result-area"
          >
            <div class="selection-panel" ref="selectionTop" v-if="ids.length">
              <div class="selection-head">
                <div class="selection-count" aria-live="polite">
                  <ListChecks :size="19" />已选 {{ ids.length }} 条
                </div>
                <small
                  >本页 {{ onPage }} 条<span v-if="onPage < ids.length"
                    >，其他页 {{ ids.length - onPage }} 条</span
                  >
                  · 操作将应用到全部已选记录</small
                >
                <button
                  @click="showSelection = !showSelection"
                  :aria-expanded="showSelection"
                >
                  {{ showSelection ? "收起清单" : "查看已选" }}
                </button>
                <button @click="clearSelection">
                  <X :size="15" />清除选择
                </button>
              </div>
              <div v-if="showSelection" class="selection-items">
                <button
                  v-for="f in selected"
                  :key="f.id"
                  @click="selected = selected.filter((x) => x.id !== f.id)"
                  :aria-label="'取消选择 ' + f.number"
                >
                  {{ f.number }} · {{ f.title }} <X :size="14" />
                </button>
              </div>
              <div class="selection-actions">
                <el-button
                  v-if="canWrite && canClaim"
                  type="primary"
                  :disabled="ids.length > 100"
                  @click="bulk('claim_finding')"
                  ><CheckCheck />领取并负责撰写</el-button
                >
                <el-button
                  v-if="canWrite && canClaim"
                  :disabled="ids.length > 100"
                  :loading="bulkBusy"
                  @click="bulk('claim_finding', true)"
                >
                  <ClipboardList />领取并生成 Agent 清单
                </el-button>
                <el-button
                  v-if="mineSelected"
                  :disabled="ids.length > 100"
                  @click="shareSelection()"
                >
                  <ClipboardList />预览资料清单
                </el-button>
                <el-button
                  v-if="canWrite && mineSelected"
                  type="primary"
                  :disabled="ids.length > 100"
                  @click="startTask('written')"
                  ><CheckCheck />登记报告已写完</el-button
                >
                <el-button
                  v-if="canWrite && (manageable || (me.admin && canClaim))"
                  :disabled="ids.length > 100"
                  @click="startTask('assign')"
                  >{{ canClaim ? "分配给成员" : "转交给成员" }}</el-button
                >
                <el-button
                  v-if="canWrite && manageable"
                  :disabled="ids.length > 100"
                  @click="startTask('release')"
                  >{{
                    mineSelected ? "归还到漏洞池" : "回收至漏洞池"
                  }}</el-button
                >
                <el-button
                  v-if="canWrite"
                  :disabled="ids.length > 100"
                  @click="editNotes(selected)"
                  >{{ ids.length > 1 ? "批量追加备注" : "编辑备注" }}</el-button
                >
                <el-button
                  v-if="canWrite"
                  :disabled="ids.length > 100"
                  @click="startMove(selected)"
                  ><MoveFolder />移动到文件夹</el-button
                >
                <el-button :disabled="ids.length > 500" @click="checkEvidence()"
                  ><ListChecks />检查附件与引用</el-button
                >
                <el-button
                  :loading="exportProgress !== undefined"
                  :disabled="ids.length > 100"
                  @click="download('export_findings', selection)"
                  ><Download />下载资料包</el-button
                >
                <button
                  class="expand-actions"
                  :aria-expanded="moreActions"
                  @click="moreActions = !moreActions"
                >
                  {{ moreActions ? "收起更多操作" : "更多操作" }}
                  <ChevronDown :size="16" />
                </button>
              </div>
              <p v-if="ids.length > 100">
                批量变更、安排报告、生成清单和下载每次最多 100 条，附件检查最多
                500 条。可在「查看已选」中移除记录。
              </p>
              <p v-else-if="!canWrite">当前项目已归档，仍可查看和下载资料。</p>
              <p v-else-if="canClaim">
                领取后，你将成为撰写人。写完后可在「我领取的未写项」中登记报告。
              </p>
              <p v-else-if="mineSelected">
                登记已写会记录报告名称和所含漏洞，实际交付后再标记为已交付。
              </p>
              <p v-else-if="!manageable">
                只有待领取的记录可以一起领取。要登记已写，请只选择自己领取的未写项。
              </p>
              <div class="extra-actions" v-if="moreActions">
                <div v-if="!mineSelected">
                  <ClipboardList />
                  <div>
                    <b>交给 AI 助手（Agent）</b>
                    <p>
                      预览并复制资料清单，粘贴给已连接平台的助手。不会自动发送正文或附件。
                    </p>
                  </div>
                  <el-button
                    :disabled="ids.length > 100"
                    @click="shareSelection()"
                    >预览资料清单</el-button
                  >
                </div>
                <template v-if="canWrite">
                  <div>
                    <FilePlus2 />
                    <div>
                      <b>安排报告批次</b>
                      <p>
                        把多条漏洞放进同一份报告，锁定当前版本并跟踪写作进度。
                      </p>
                    </div>
                    <div class="plan">
                      <el-select
                        v-if="
                          openReports.some(
                            (r) => r.count + selected.length <= 100,
                          )
                        "
                        placeholder="加入已有批次"
                        @change="appendToReport"
                      >
                        <el-option
                          v-for="r in openReports.filter(
                            (x) => x.count + selected.length <= 100,
                          )"
                          :key="r.id"
                          :label="r.name"
                          :value="r.id"
                        />
                      </el-select>
                      <el-button :disabled="ids.length > 100" @click="batch"
                        >新建批次</el-button
                      >
                    </div>
                  </div>
                  <div v-if="selected.every((f) => !f.archived)">
                    <Archive />
                    <div>
                      <b>归档记录</b>
                      <p>
                        从默认列表隐藏，保留历史。勾选「含归档与合并」可找回。
                      </p>
                    </div>
                    <el-button
                      :disabled="ids.length > 100"
                      @click="bulk('archive_finding')"
                      >归档所选</el-button
                    >
                  </div>
                  <div v-else-if="selected.every((f) => f.archived)">
                    <RotateCcw />
                    <div>
                      <b>恢复记录</b>
                      <p>取消归档，已合并的记录仍保持合并状态。</p>
                    </div>
                    <el-button
                      :disabled="ids.length > 100"
                      @click="bulk('restore_finding')"
                      >恢复所选</el-button
                    >
                  </div>
                  <p v-else>
                    请分开选择已归档和未归档的记录，再执行恢复或归档。
                  </p>
                </template>
              </div>
            </div>
            <FindingList
              v-model="selected"
              :timezone="project.timezone"
              :rows="pool.items"
              :writable="canWrite"
              :states="states"
              :report-mode="!!filter.report_id"
              :unfinished="unfinished"
              @open="open"
              @folder="selectFolder"
              @asset="filterAsset"
              @claim="act('claim_finding', $event)"
            />
            <div class="bar pager">
              <button
                v-if="ids.length"
                class="back-to-actions"
                @click="selectionTop?.scrollIntoView({ block: 'start' })"
              >
                <ListChecks :size="16" />处理已选 {{ ids.length }} 条
              </button>
              <span class="page-summary" aria-live="polite">
                共 {{ pool.total ?? 0 }} 条<template v-if="pageCount">
                  · 第 {{ listPage }} / {{ pageCount }} 页</template
                >
              </span>
              <select
                aria-label="每页显示条数"
                :value="pageSize"
                :disabled="busy"
                @change="resizeList"
              >
                <option v-for="size in pageSizes" :key="size" :value="size">
                  每页 {{ size }} 条
                </option>
              </select>
              <el-button
                :disabled="busy || listPage <= 1"
                @click="load(listPage - 1)"
                >上一页</el-button
              >
              <el-pagination
                v-if="pageCount > 1"
                layout="pager"
                :pager-count="5"
                :current-page="listPage"
                :page-size="pageSize"
                :total="pool.total"
                :disabled="busy"
                @update:current-page="load($event)"
              />
              <el-button
                :disabled="busy || listPage >= pageCount"
                @click="load(listPage + 1)"
                >下一页</el-button
              >
            </div>
          </div>
        </article></template
      >
      <article v-else-if="page === 3">
        <el-empty
          v-if="!reports.length"
          description="还没有报告。请先到漏洞池领取记录，写完后勾选自己领取的记录，点击「登记报告已写完」。"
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
                  ? " · " + projectTime(r.created_at, project.timezone, true)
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
          <el-button
            :class="{
              'delivery-link': canWrite && !closed(r) && r.counts.drafted > 0,
            }"
            @click="showReport(r.id)"
            >{{
              canWrite && !closed(r) && r.counts.drafted ? "查看与交付" : "查看"
            }}</el-button
          >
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
        :key="page === 4 ? 'platform' : pid"
        :platform="page === 4"
        :platform-tab="activeSetting.id"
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
      :model-value="!!cross"
      title="跨项目搜索"
      width="780px"
      @close="cross = undefined"
    >
      <template v-if="cross">
        <p>
          共 {{ cross.total }} 条 ·
          按项目分组，包含可访问的归档项目。点击记录切换到对应项目。
        </p>
        <el-empty v-if="!cross.total" description="没有符合全部条件的记录" />
        <button
          v-for="item in cross.items"
          :key="item.project_id + item.id"
          class="global-result"
          @click="visitMatch(item)"
        >
          <small
            >{{ item.project_name }}
            {{ item.project_archived ? "· 已归档" : "" }} ·
            {{ item.number }}</small
          >
          <div>
            <b>{{ item.title }}</b><AssetLinks :row="item" compact readonly />
          </div>
          <small>{{ states[item.report_status] || item.report_status }}</small>
        </button>
        <el-button
          v-if="cross.next_cursor"
          :loading="crossBusy"
          @click="across(true)"
          >加载更多</el-button
        >
      </template>
    </el-dialog>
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
    <el-dialog
      :model-value="!!noteRows.length"
      append-to-body
      :title="
        noteRows.length > 1
          ? '批量追加备注 · ' + noteRows.length + ' 条'
          : '团队备注 · ' + noteRows[0]?.number
      "
      width="min(480px,92vw)"
      :before-close="
        () => {
          if (!savingNote) noteRows = [];
        }
      "
    >
      <p>
        项目成员和 Agent 可见。{{
          noteRows.length > 1
            ? "另起一行追加，保留原备注。"
            : "清空内容并保存即可删除备注。"
        }}
      </p>
      <el-input
        type="textarea"
        v-model="noteText"
        placeholder="例如：12 月同一 IP 已出报告，明年 1 月再考虑"
        :rows="5"
        maxlength="2000"
        show-word-limit
        :disabled="savingNote"
      />
      <template #footer
        ><el-button :disabled="savingNote" @click="noteRows = []"
          >取消</el-button
        ><el-button
          type="primary"
          :loading="savingNote"
          :disabled="noteRows.length > 1 && !noteText.trim()"
          @click="saveNotes"
          >保存备注</el-button
        ></template
      >
    </el-dialog>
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
        <el-input placeholder="项目名称" v-model="projectName" /><label
          >项目时区</label
        ><ProjectZone v-model="projectZone" /><el-button
          type="primary"
          native-type="submit"
          >创建项目</el-button
        >
      </form></el-dialog
    >
    <el-dialog
      :model-value="!!moveRows.length"
      title="移动到文件夹"
      width="min(480px,92vw)"
      :close-on-click-modal="!moving"
      :close-on-press-escape="!moving"
      :show-close="!moving"
      @close="moveRows = []"
    >
      <p>已选 {{ moveRows.length }} 条记录。移动后保留原有标签和关联资产。</p>
      <FolderInput v-model="destination" :folders="namedFolders" />
      <template #footer
        ><el-button :disabled="moving" @click="moveRows = []">取消</el-button
        ><el-button :loading="moving" type="primary" @click="moveFindings">{{
          destination.trim() ? "确认移动" : "移至未分类"
        }}</el-button></template
      >
    </el-dialog>
    <el-dialog
      :model-value="!!retest"
      title="追加复测"
      @close="retest = null"
      :show-close="!savingRetest"
      :close-on-click-modal="false"
      :close-on-press-escape="!savingRetest"
      ><div class="stack" v-if="retest && detail" :inert="savingRetest">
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
          :disabled="!retest.conclusion.trim()"
          :loading="savingRetest"
          @click="submitRetest"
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
      class="finding-detail"
      size="65%"
      :title="detail?.title"
    >
      <template v-if="detail"
        ><div class="detail-meta">
          <code>{{ detail.number }}</code>
          <b>v{{ detail.version }}</b
          ><span>{{ detail.assignee || "未领取" }}</span
          ><span>{{ states[detail.writing_status] }}</span
          ><small class="truncate" :title="detail.id">{{ detail.id }}</small>
        </div>
        <section v-if="detail.note || canWrite" class="handoff-note">
          <b>团队备注</b>
          <small v-if="detail.note"
            >{{ detail.note_by }} ·
            {{ projectTime(detail.note_at, project.timezone) }} ·
            {{ project.timezone }}</small
          >
          <el-button
            v-if="canWrite"
            text
            type="primary"
            @click="editNotes([detail])"
            >{{ detail.note ? "编辑备注" : "添加备注" }}</el-button
          >
          <p v-if="detail.note">{{ detail.note }}</p>
        </section>
        <section
          v-if="detail.handoff && unfinished(detail)"
          class="handoff-note"
        >
          <b
            >{{ detail.handoff.by }}
            {{ detail.handoff.previous_assignee ? "转交给" : "分配给" }}
            {{ detail.assignee }}</b
          >
          <small
            v-if="
              detail.handoff.previous_assignee &&
              detail.handoff.previous_assignee !== detail.handoff.by
            "
            >原负责人 {{ detail.handoff.previous_assignee }}</small
          >
          <small>{{
            projectTime(detail.handoff.time, project.timezone)
          }}</small>
          <p>{{ detail.handoff.reason }}</p>
        </section>
        <div v-if="detail.folder" class="detail-folder">
          <Folder :size="15" />{{ detail.folder }}
        </div>
        <AssetLinks :row="detail" @select="filterAsset" />
        <div class="bar detail-actions">
          <template v-if="canWrite">
            <el-button :icon="PencilLine" @click="edit(detail)">编辑</el-button
            ><el-button
              v-if="unfinished(detail) && !detail.assignee"
              type="primary"
              :icon="CheckCheck"
              @click="act('claim_finding', detail)"
              >领取</el-button
            >
            <el-button
              v-if="me.admin && unfinished(detail) && !detail.assignee"
              :icon="UserPlus"
              @click="startTask('assign', detail)"
              >分配给成员</el-button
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
                :icon="ClipboardList"
                @click="shareSelection(undefined, [detail])"
                >生成 Agent 清单</el-button
              >
              <el-button
                v-if="detail.assignee === me.user"
                type="primary"
                :icon="CheckCheck"
                @click="startTask('written', detail)"
                >登记已写</el-button
              >
              <el-button @click="startTask('release', detail)">{{
                detail.assignee === me.user ? "归还" : "管理员回收"
              }}</el-button>
              <el-button @click="startTask('assign', detail)">转交</el-button>
            </template>
            <el-button v-if="detail.merged_into" @click="undoMerge"
              >撤销合并</el-button
            >
          </template>
          <el-button :icon="GitCompare" @click="chooseCompare"
            >对比其他记录</el-button
          ><el-button v-if="compare" @click="compare = null"
            >关闭对比</el-button
          >
          <el-button
            v-for="x in detail.pending_duplicates"
            @click="compareWith(x.target_id)"
            >查看疑似重复 · {{ x.reason }}</el-button
          >
          <el-dropdown v-if="canWrite" trigger="click">
            <el-button><MoreHorizontal :size="16" />更多操作</el-button>
            <template #dropdown
              ><el-dropdown-menu>
                <el-dropdown-item @click="startMove([detail])"
                  ><MoveFolder :size="15" />移动到文件夹</el-dropdown-item
                >
                <el-dropdown-item
                  @click="
                    retest = {
                      conclusion: '',
                      notes: '',
                      evidence: [],
                      retest_pending: false,
                    }
                  "
                  ><ClipboardCheck :size="15" />复测</el-dropdown-item
                >
              </el-dropdown-menu></template
            >
          </el-dropdown>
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
            <AssetLinks
              v-if="compare && f.id !== detail.id"
              :row="f"
              readonly
            />
            <h3 class="body-label">漏洞详情</h3>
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
        <details class="extras">
          <summary>通报记录（可选）</summary>
          <p>
            已通报时间 ·
            {{
              projectTime(detail.notified_at, project.timezone) || "未登记"
            }}　截止时间 ·
            {{ projectTime(detail.deadline, project.timezone) || "未设定" }}（{{
              project.timezone
            }}）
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
        <History
          :key="detail.id"
          :finding="detail"
          :load-activity="loadActivity"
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
      ><div
        v-if="draft"
        class="finding-editor"
        :inert="saving"
        :aria-busy="saving"
      >
        <el-input placeholder="标题（可选）" v-model="draft.title" /><el-input
          type="textarea"
          :rows="9"
          placeholder="只提交已选片段"
          v-model="draft.content"
        /><el-input
          v-if="!draft.id"
          v-model="draft.note"
          type="textarea"
          :rows="2"
          maxlength="2000"
          placeholder="团队备注（可选，成员和 Agent 可见）"
        /><el-input v-model="draft.tags" placeholder="标签，以逗号分隔" />
        <details
          class="extras folder-extra"
          :open="!!(draft.id ? detail?.folder : filter.folder)"
        >
          <summary>
            文件夹（可选）<span
              v-if="draft.folder"
              class="truncate"
              :title="draft.folder"
              >{{ draft.folder }}</span
            >
          </summary>
          <FolderInput v-model="draft.folder" :folders="namedFolders" />
        </details>
        <div class="asset-editor">
          <b>关联资产</b>
          <small>可选，可多选。选择本页已有值，或输入后按回车添加。</small>
          <div class="asset-fields">
            <label v-for="a in assetFields" :key="a.field"
              >{{ a.label }}
              <el-select
                v-model="draft[a.field]"
                multiple
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                :multiple-limit="32"
                :aria-label="'关联' + a.label"
                :placeholder="a.example"
              >
                <el-option
                  v-for="v in assetChoices[a.field]"
                  :key="v"
                  :label="v"
                  :value="v"
                />
              </el-select>
            </label>
          </div>
        </div>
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
            <small>通报时间按 {{ project.timezone }} 填写</small>
            <ProjectDateTime
              :zone="project.timezone"
              label="通报截止时间"
              v-model="draft.deadline"
            />
            <ProjectDateTime
              :zone="project.timezone"
              label="已通报时间"
              v-model="draft.notified_at"
            />
            <small>仅记录通知时间，不会对外发送消息或更改写作进度。</small>
            <el-checkbox v-model="draft.retest_pending">待复测</el-checkbox>
          </div>
        </details>
        <section v-if="draft.attachments.length" class="existing-files">
          <b>已有附件 · 保留 {{ retained.length }} 个</b>
          <small
            >移除仅在保存后生效，历史版本仍保留原文件。替换时请先移除，再添加同路径文件。</small
          >
          <div v-for="b in draft.attachments" :key="b.id" class="bar">
            <span class="truncate" :title="b.path">
              <s v-if="draft.removed.has(b.id)">{{ b.path }}</s>
              <template v-else>{{ b.path }}</template>
            </span>
            <small>{{ b.size }} B</small>
            <el-button @click="toggleAttachment(b.id)" :disabled="saving">
              {{ draft.removed.has(b.id) ? "撤销移除" : "移除已有附件" }}
            </el-button>
          </div>
        </section>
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
        >
      </div></el-dialog
    >
    <el-dialog
      :model-value="!!taskDialog"
      :title="taskTitle"
      width="min(530px,94vw)"
      append-to-body
      :close-on-click-modal="false"
      :show-close="!submitting"
      :close-on-press-escape="!submitting"
      @close="taskDialog = ''"
    >
      <div class="stack" v-if="taskDialog" :inert="submitting">
        <small>共 {{ taskRows.length }} 条</small>
        <div style="max-height: 190px; overflow: auto">
          <div v-for="f in taskRows" :key="f.id">
            {{ f.number }} · {{ f.title }} · v{{ f.version }} ·
            {{ f.assignee || "未领取" }}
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
            aria-label="选择接手人"
            filterable
          >
            <el-option
              v-for="person in recipients"
              :key="person.id"
              :value="person.id"
              :label="
                person.count == null
                  ? person.id
                  : person.id + ' · 未写 ' + person.count + ' 条'
              "
            />
          </el-select>
          <small v-if="taskDialog === 'assign'">{{
            recipients.length
              ? "接手人可在「转交给我的未写项」中查看以下交接说明。"
              : "没有其他可选成员，请先在项目设置中添加成员。"
          }}</small>
          <p v-else>
            归还后其他成员可直接领取，对应未写项将移出常规计划，历史保留。
          </p>
          <el-input
            v-model="taskReason"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 5 }"
            :placeholder="
              taskDialog === 'assign'
                ? '转交理由、当前进度和下一步（必填）'
                : '归还理由（回收他人时必填）'
            "
          />
        </template>
        <el-button
          type="primary"
          :loading="submitting"
          :disabled="
            taskDialog === 'assign' && (!taskName || !taskReason.trim())
          "
          @click="submitTask"
          >确认{{ taskTitle }}</el-button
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
          <el-button @click="checkEvidence(report)">检查附件与引用</el-button
          ><el-button
            type="primary"
            :disabled="!report.items.length"
            @click="shareSelection(report)"
            >预览 AI 助手资料清单</el-button
          ><small
            >全部条目写完后可整批标记为已交付。部分交付请在对应条目中选择「已交付」。这里只登记状态，不会发送报告。</small
          >
        </div>
        <div
          class="bar report-item"
          v-for="(i, j) in report.items"
          :draggable="editableReport"
          @dragstart="drag = Number(j)"
          @dragover.prevent
          @drop="reorder(Number(j))"
        >
          <span class="report-name"
            >{{ i.number }} · {{ i.data.title }} · v{{ i.revision }}</span
          >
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
            :type="st === 'delivered' ? 'primary' : 'default'"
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
            {{ projectTime(h.time, project.timezone) }} · {{ h.user }} ·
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
