<script setup lang="ts">
import Team from "./Team.vue";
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
  FolderKanban,
  SlidersHorizontal,
  ArrowRight,
  LockKeyhole,
  CheckCircle2,
} from "lucide-vue-next";
import { ref, onMounted, computed } from "vue";
import { ElMessage } from "element-plus";
import {
  Grid,
  Files,
  Connection,
  Document,
  Setting,
  Search,
  Plus,
  FolderOpened,
} from "@element-plus/icons-vue";
const pages = ["我的工作", "漏洞池", "重复审核", "报告批次", "设置"],
  icons = [LayoutDashboard, ShieldAlert, GitCompare, NotebookTabs, Settings2];
const badges: any = {
  unscheduled: Inbox,
  claimed: UserRound,
  review: ClipboardCheck,
  duplicate: GitCompare,
  due: AlarmClock,
  retest: RefreshCcw,
};
const roles: any = {
  reader: "只读成员",
  contributor: "贡献者",
  lead: "项目负责人",
};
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
  unscheduled: "未安排写作",
  claimed: "我认领的",
  review: "已写待审",
  duplicate: "疑似重复",
  due: "通报临期",
  retest: "待复测",
};
const states: Record<string, string> = {
  unscheduled: "未安排",
  planned: "已安排",
  drafted: "已写",
  reviewed: "已审核",
  delivered: "已交付",
  cancelled: "已取消",
};
const params = new URLSearchParams(window.location.search);
const val = (k: string) => params.get(k) || "";
const username = ref(""),
  password = ref(""),
  byToken = ref(false);
const token = ref(""),
  me = ref<any>(),
  projects = ref<any[]>([]),
  pid = ref(val("project")),
  page = ref(+val("page") || 0),
  q = ref(val("q")),
  queue = ref(val("queue")),
  arch = ref(val("arch") === "true"),
  sort = ref(val("sort") || "desc");
const filter = ref<any>({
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
  Object.fromEntries(Object.entries(filter.value).filter(([k, v]) => v)),
);
const viewKey = computed(() => "hub-view:" + me.value?.user + ":" + pid.value);
const lead = computed(() => project.value.members?.[me.value?.user] === "lead");
const canWrite = computed(
  () =>
    project.value.members?.[me.value?.user] !== "reader" &&
    !project.value.archived,
);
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
  tokens = ref<any[]>([]),
  busy = ref(false),
  error = ref(""),
  detail = ref<any>(),
  compare = ref<any>(),
  activity = ref<any[]>([]),
  report = ref<any>(),
  secret = ref(""),
  draft = ref<any>(),
  files = ref<File[]>([]),
  cursor = ref<string[]>([]),
  purpose = ref("regular"),
  drag = ref(0);
const auth = () => ({
  Authorization: "Bearer " + token.value,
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
async function api(n: string, a: any = {}, write = false) {
  const control = n.startsWith("control/");
  const body = {
    ...(!control &&
    !["get_context", "list_projects", "create_project"].includes(n)
      ? { project_id: pid.value }
      : {}),
    ...a,
    ...(write ? { idempotency_key: crypto.randomUUID() } : {}),
  };
  const res = await fetch("/api/v1/" + (control ? n : group(n) + "/" + n), {
    method: "POST",
    headers: { ...auth(), "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(
      (
        {
          unauthorized: "凭证无效或已过期",
          forbidden: "权限不足",
          version_conflict: "版本已变化，请刷新后重试",
          scheduled: "记录已安排",
          invalid: "请检查输入内容",
        } as any
      )[data.code] || data.code,
    );
  return data;
}
async function signIn() {
  if (!byToken.value) {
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
    token.value = (await res.json()).token;
    password.value = "";
  }
  await login();
}
async function login() {
  me.value = await api("get_context");
  sessionStorage.hub = token.value;
  projects.value = (await api("list_projects")).items;
  if (!projects.value.some((p) => p.id === pid.value))
    pid.value = projects.value[0]?.id || "";
  await load();
}
async function load(next = false) {
  if (!next) {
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
    if (page.value === 4 && me.value.admin)
      users.value = (await api("control/users")).items;
    if (page.value === 4) tokens.value = (await api("control/tokens")).items;
    if (!pid.value) return;
    project.value = await api("get_project");
    stats.value = await api("get_statistics");
    reports.value = (await api("list_reports")).items;
    pool.value = await api("search_findings", {
      ...activeFilters.value,
      tags: filter.value.tags
        ? filter.value.tags.split(/[,，]/).filter(Boolean)
        : undefined,
      keyword: q.value,
      queue: queue.value || undefined,
      sort: sort.value,
      include_archived: arch.value,
      cursor: cursor.value.at(-1),
    });
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
function go(i: number, k = "") {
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
  if (sessionStorage.hub) {
    token.value = sessionStorage.hub;
    return login();
  }
});
const ids = computed(() => selected.value.map((x) => x.id));
const handoff = ref("");
const selection = computed(() => ({
  finding_ids: ids.value,
  expected_versions: Object.fromEntries(
    selected.value.map((x) => [x.id, x.version]),
  ),
}));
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
async function save() {
  const d = draft.value,
    attachment_ids = [...d.attachment_ids];
  for (const file of files.value) {
    const sha256 = Array.from(
      new Uint8Array(
        await crypto.subtle.digest("SHA-256", await file.arrayBuffer()),
      ),
    )
      .map((x) => x.toString(16).padStart(2, "0"))
      .join("");
    const up = await api(
      "prepare_upload",
      { path: file.name, size: file.size, media_type: file.type, sha256 },
      true,
    );
    if (!(await fetch(up.url, { method: "PUT", body: file })).ok)
      throw Error("文件传输失败");
    await api("complete_upload", { attachment_id: up.attachment_id }, true);
    attachment_ids.push(up.attachment_id);
  }
  await api(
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
      tags: d.tags.split(/[,，]/).filter(Boolean),
      attachment_ids,
      deadline: d.deadline ? new Date(d.deadline).toISOString() : undefined,
    },
    true,
  );
  draft.value = detail.value = null;
  await load();
}
async function open(id: string) {
  detail.value = await api("get_finding", { finding_id: id });
  compare.value = null;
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
      "确认批量操作这 " +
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
    reason = prompt("处理理由");
  if (!reason) return;
  const args = {
    finding_id: f.id,
    expected_version: f.version,
    target_id,
    reason,
  };
  if (n === "merge_findings") {
    const r = await api(n, { ...args, dry_run: true }, true);
    if (
      confirm(
        "合并后保留 " +
          r.contributions +
          " 条贡献和 " +
          r.attachments.length +
          " 份附件，确认？",
      )
    )
      await act(n, f, { target_id, reason, confirm: true });
  } else await act("link_findings", f, { target_id, reason, relation: n });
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
    (lead.value || report.value.owner === me.value.user) &&
    (!report.value.items.length ||
      report.value.items.some((i) => i.status !== "delivered")),
);
function itemStage(i: any, status: string) {
  if (
    status === "delivered" &&
    !confirm("确认此项已在平台外交付？这里只登记状态。")
  )
    return;
  const stages = ["planned", "drafted", "reviewed", "delivered"];
  const reason =
    stages.indexOf(status) < stages.indexOf(i.status)
      ? prompt("退回理由")
      : undefined;
  if (reason === null) return;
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
  report.value = await api("get_report", { report_id: r.id });
  await load();
}
function transition(status: string) {
  if (
    status === "delivered" &&
    !confirm("确认已在平台外交付？这里只登记状态，不会发送报告。")
  )
    return;
  if (status === "cancelled" && !confirm("确认取消批次？")) return;
  return updateReport("update_report_status", {
    status,
    confirm: true,
    reason:
      status !== "cancelled" &&
      report.value.items.some(
        (i) =>
          ["planned", "drafted", "reviewed"].indexOf(status) <
          ["planned", "drafted", "reviewed"].indexOf(i.status),
      )
        ? prompt("退回理由")
        : undefined,
  });
}
function reorder(to: number) {
  const order = report.value.items.map((i) => i.finding_id);
  order.splice(to, 0, ...order.splice(drag.value, 1));
  return updateReport("update_report_items", { order });
}
async function control(op: string, data: any) {
  const r = await api("control/" + op, data, true);
  if (r.token) secret.value = r.token;
  if (op === "change_password") return;
  await load();
}
async function settings(n: string, a: any = {}) {
  await api(n, { expected_version: project.value.version, ...a }, true);
  await login();
}
async function logout() {
  if (token.value.startsWith("session."))
    await api("control/logout").catch(() => {});
  sessionStorage.removeItem("hub");
  location.href = "/";
}
async function showReport(id: string) {
  report.value = await api("get_report", { report_id: id });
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
async function chooseCompare() {
  const id = prompt("目标记录 ID", detail.value.relations[0]?.target_id);
  if (id) compare.value = await api("get_finding", { finding_id: id });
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
        <template v-if="!byToken"
          ><el-input
            v-model="username"
            placeholder="账号"
            autocomplete="username" /><el-input
            v-model="password"
            type="password"
            placeholder="平台密码"
            autocomplete="current-password"
            show-password
        /></template>
        <el-input
          v-else
          type="password"
          v-model="token"
          placeholder="Web 访问令牌"
          show-password
        /><el-button type="primary" native-type="submit">登录</el-button
        ><el-button
          link
          native-type="button"
          @click="
            byToken = !byToken;
            token = '';
          "
          >{{ byToken ? "使用账号密码" : "使用 Web 令牌" }}</el-button
        >
      </form>
    </div>
  </div>
  <div v-else class="layout" :class="{ compact }">
    <aside>
      <b class="brand"
        ><i><Layers /></i> FindingHub</b
      >
      <el-select v-model="pid" @change="go(0)" placeholder="选择项目"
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
            >{{ roles[project.members?.[me.user]] }}　·　{{
              Object.keys(project.members || {}).length
            }}
            位成员　·　{{ project.timezone }}</small
          >
        </div>
        <el-button
          v-if="pid && page < 3 && canWrite"
          :icon="Plus"
          type="primary"
          @click="edit()"
          >登记漏洞</el-button
        >
      </header>
      <div v-if="exportProgress !== undefined">
        正在打包漏洞资料<el-progress :percentage="exportProgress" />
      </div>
      <el-alert v-if="error" type="error" :title="error"
        ><el-button @click="load()">重试</el-button></el-alert
      >
      <el-empty v-else-if="!pid && page !== 4" description="还没有可用项目"
        ><el-button type="primary" @click="newProject = true"
          >新建项目</el-button
        ></el-empty
      >
      <template v-else-if="page < 3">
        <template v-if="page === 0">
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
        </template>
        <article>
          <div class="bar">
            <h3>{{ page === 0 ? "最近登记" : "记录" }} · {{ pool.total }}</h3>
            <el-input
              v-model="q"
              :prefix-icon="Search"
              placeholder="按编号、标题、正文搜索"
              clearable
              @clear="load()"
              @keyup.enter="load()"
            />
            <el-select
              v-model="queue"
              clearable
              placeholder="全部队列"
              @change="load()"
              ><el-option
                v-for="(label, k) in queues"
                :key="k"
                :label="label"
                :value="k" /><el-option label="已逾期" value="overdue"
            /></el-select>
            <el-button @click="advanced = !advanced"
              ><SlidersHorizontal :size="15" />　筛选
              {{ Object.keys(activeFilters).length || "" }}</el-button
            >
            <el-checkbox v-model="arch" @change="load()"
              >含归档与合并</el-checkbox
            ><el-button
              @click="
                sort = sort === 'asc' ? 'desc' : 'asc';
                load();
              "
              >{{ sort === "asc" ? "最早" : "最新" }}</el-button
            >
            <el-button
              @click="
                localStorage[viewKey] = location.search;
                ElMessage.success('已保存当前视图');
              "
              >保存视图</el-button
            ><el-button
              @click="
                location.search = localStorage[viewKey] || location.search
              "
              >恢复视图</el-button
            >
          </div>
          <div class="bar filters" v-if="advanced">
            <el-select
              v-for="(label, k) in { created_by: '提交人', assignee: '认领人' }"
              clearable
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
              placeholder="排期状态"
              ><el-option v-for="(v, k) in states" :value="k" :label="v"
            /></el-select>
            <el-select
              clearable
              v-model="filter.report_id"
              placeholder="报告批次"
              ><el-option v-for="r in reports" :value="r.id" :label="r.name"
            /></el-select>
            <el-date-picker
              type="datetime"
              placeholder="开始（含）"
              value-format="YYYY-MM-DDTHH:mm:ssZ"
              v-model="filter.start"
            /><el-date-picker
              type="datetime"
              placeholder="结束（不含）"
              value-format="YYYY-MM-DDTHH:mm:ssZ"
              v-model="filter.end"
            />
            <el-checkbox v-model="filter.mine">我的库存</el-checkbox
            ><el-checkbox v-model="filter.unclaimed">无人认领</el-checkbox
            ><el-button type="primary" @click="load()">应用</el-button
            ><el-button @click="go(1)">重置</el-button>
          </div>
          <div class="bar" v-if="ids.length">
            跨页已选 {{ ids.length }} 条
            <el-button type="primary" @click="shareSelection()"
              >复制给 Agent</el-button
            >
            <el-button @click="load()">清空</el-button>
            <template v-if="canWrite">
              <el-button @click="bulk('claim_finding')">认领</el-button
              ><el-button @click="bulk('archive_finding')">归档</el-button
              ><el-button @click="bulk('restore_finding')">恢复</el-button
              ><el-button @click="download('export_findings', selection)"
                >下载原始资料</el-button
              >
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
              ><el-select placeholder="加入已有批次" @change="appendToReport"
                ><el-option
                  v-for="r in reports.filter((x) => !x.cancelled)"
                  :label="r.name"
                  :value="r.id" /></el-select
              ><el-button @click="batch">新建批次</el-button></template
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
            <el-table-column label="排期"
              ><template #default="{ row }"
                ><el-tag effect="light">{{
                  states[row.report_status]
                }}</el-tag></template
              ></el-table-column
            >
            <el-table-column label="认领人"
              ><template #default="{ row }">{{
                row.assignee || "未认领"
              }}</template></el-table-column
            >
            <el-table-column
              label="附件"
              prop="attachment_count"
              width="68"
            /><el-table-column label="登记日期" width="125"
              ><template #default="{ row }">{{
                row.created_at.slice(0, 10)
              }}</template></el-table-column
            >
          </el-table>
          <div class="bar">
            <el-button
              :disabled="!cursor.length"
              @click="
                cursor.pop();
                load(true);
              "
              >上一页</el-button
            >第 {{ cursor.length + 1 }} 页<el-button
              :disabled="!pool.next_cursor"
              @click="
                cursor.push(pool.next_cursor);
                load(true);
              "
              >下一页</el-button
            >
          </div>
        </article></template
      >
      <article v-else-if="page === 3">
        <el-empty
          v-if="!reports.length"
          description="在漏洞池选择记录后创建批次"
        />
        <div class="bar" v-for="r in reports">
          <b>{{ r.name }}</b>{{ purposes[r.purpose] }} · {{ r.owner }} ·
          {{ r.count }} 条　{{
            r.cancelled ? "已取消" : r.states.map((k) => states[k]).join(" / ")
          }}<el-button @click="showReport(r.id)">查看</el-button
          ><el-button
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
        :tokens="tokens"
        :control="control"
        :logout="logout"
        :settings="settings"
      />
    </main>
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
          清单只包含项目、编号、版本和取回参数。复制后粘贴到已连接 FindingHub 的
          Agent，另行说明要查看资料还是调用你的 Skill 写报告。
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
    <el-dialog
      :model-value="!!secret"
      title="令牌仅展示一次"
      @close="secret = ''"
      ><code>{{ secret }}</code></el-dialog
    >
    <el-drawer
      :model-value="!!detail"
      @close="detail = null"
      size="65%"
      :title="detail?.number + ' · ' + detail?.title"
    >
      <template v-if="detail"
        ><small>{{ detail.id }} · v{{ detail.version }}</small>
        <div class="bar" v-if="canWrite">
          <el-button
            v-if="lead || (detail.assignee || detail.created_by) === me.user"
            @click="edit(detail)"
            >编辑</el-button
          ><el-button
            @click="
              act(detail.assignee ? 'release_finding' : 'claim_finding', detail)
            "
            >{{ detail.assignee ? "释放" : "认领" }}</el-button
          ><el-button
            v-if="lead"
            @click="
              act('assign_finding', detail, {
                assignee: prompt('用户 ID'),
                reason: prompt('理由'),
              })
            "
            >改派</el-button
          >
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
          <el-button
            v-if="lead && detail.merged_into"
            @click="act('undo_merge', detail, { reason: prompt('理由') })"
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
            v-if="
              canWrite &&
              !detail.notified_at &&
              (lead || (detail.assignee || detail.created_by) === me.user)
            "
            @click="
              act('update_finding', detail, {
                notified_at: new Date().toISOString(),
              })
            "
            >登记已通报</el-button
          >
        </details>
        <div class="pair">
          <pre>{{ detail.content }}</pre>
          <pre v-if="compare">{{ compare.title }}\n{{ compare.content }}</pre>
        </div>
        <div class="bar">
          <el-button v-if="canWrite" @click="chooseCompare"
            >对比其他记录</el-button
          ><template v-if="compare"
            ><el-button
              v-for="(v, k) in {
                recurrence: '复发',
                possible: '疑似重复',
                related: '相关',
                independent: '保持独立',
                merge_findings: '合并至右侧',
              }"
              @click="link(k)"
              >{{ v }}</el-button
            ></template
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
        <el-collapse
          ><el-collapse-item title="修订历史"
            ><div v-for="x in detail.revisions">
              v{{ x.version }} · {{ x.user }}　<el-button
                @click="
                  act('restore_revision', detail, { revision: x.version })
                "
                >恢复</el-button
              >
              <pre>{{ x.content }}</pre>
            </div></el-collapse-item
          >
          <el-collapse-item
            v-for="(v, k) in {
              discoveries: '原始贡献',
              merged_sources: '合并来源',
              relations: '关联',
              reports: '报告',
              retests: '复测',
              metadata: '元数据',
              activity: '操作记录',
            }"
            :title="v"
          >
            <pre>{{ k === "activity" ? activity : detail[k] }}</pre>
          </el-collapse-item></el-collapse
        >
      </template></el-drawer
    >
    <el-dialog
      :model-value="!!draft"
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
        <input
          type="file"
          multiple
          @change="
            (e) =>
              (files = Array.from((e.target as HTMLInputElement).files || []))
          "
        /><el-button type="primary" @click="save">保存记录</el-button></template
      ></el-dialog
    >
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
          <el-select :disabled="!lead" v-model="batchForm.owner"
            ><el-option
              v-for="(role, id) in project.members"
              :value="id"
              :label="String(id)"
              :disabled="role === 'reader'" /></el-select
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
          <el-button
            type="primary"
            :disabled="!report.items.length"
            @click="shareSelection(report)"
            >复制给 Agent</el-button
          ><small>个人 Agent 生成报告后可登记已写。实际交给客户后再登记已交付。</small>
        </div>
        <div
          class="bar"
          v-for="(i, j) in report.items"
          :draggable="editableReport"
          @dragstart="drag = Number(j)"
          @dragover.prevent
          @drop="reorder(Number(j))"
        >
          {{ i.number }} · {{ i.data.title }} · v{{ i.revision }} ·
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
              v-for="st in ['planned', 'drafted', 'reviewed', 'delivered']"
              :disabled="st === 'delivered' && !lead"
              :label="states[st]"
              :value="st" /></el-select
          ><span v-else>{{ states[i.status] }}</span>
          <el-button
            v-if="editableReport && ['planned', 'drafted'].includes(i.status)"
            @click="
              updateReport('update_report_items', {
                items: [{ finding_id: i.finding_id, refresh: true }],
              })
            "
            >刷新版本</el-button
          >
        </div>
        <div v-if="editableReport" class="bar">
          <el-button
            :disabled="st === 'delivered' && !lead"
            v-for="st in [
              'planned',
              'drafted',
              'reviewed',
              'delivered',
              'cancelled',
            ]"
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
            {{ states[h.status] || h.action }} {{ h.reason }}
          </div>
        </details>
      </template></el-dialog
    >
  </div>
</template>
<style src="./workspace.css"></style>
