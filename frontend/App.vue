<script setup lang="ts">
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
  icons = [Grid, Files, Connection, Document, Setting];
const queues = {
  unscheduled: "未安排",
  claimed: "我认领的",
  review: "待审核",
  duplicate: "疑似重复",
  due: "通报临期",
  retest: "待复测",
};
const states: Record<string, string> = {
  unscheduled: "未安排",
  planned: "已安排",
  drafted: "草稿",
  reviewed: "已审核",
  delivered: "已交付",
  cancelled: "已取消",
};
const params = new URLSearchParams(window.location.search);
const val = (k: string) => params.get(k) || "";
const username = ref("admin"),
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
        project: pid.value,
        page: String(page.value),
        queue: queue.value,
        q: q.value,
        arch: String(arch.value),
        sort: sort.value,
      }),
  );
  try {
    if (page.value === 4) tokens.value = (await api("control/tokens")).items;
    if (!pid.value) return;
    project.value = await api("get_project");
    stats.value = await api("get_statistics");
    reports.value = (await api("list_reports")).items;
    pool.value = await api("search_findings", {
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
  page.value = i;
  queue.value = k;
  q.value = "";
  arch.value = false;
  load();
}
async function createProject() {
  const name = prompt("项目名称");
  if (name) {
    pid.value = (await api("create_project", { name }, true)).id;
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
function edit(f?: any) {
  files.value = [];
  draft.value = {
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
  const rows = [...selected.value];
  if (
    !confirm(
      "逐条操作 " +
        rows.map((x) => x.number).join("、") +
        "？已成功的操作会保留。",
    )
  )
    return;
  for (const f of rows) await act(n, f);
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
async function download(n: string, args: any, name = "FindingHub.zip") {
  let r = await api(n, args, true);
  if (r.export_id) r = await api("get_export", { export_id: r.export_id });
  if (r.missing?.length) ElMessage.warning("缺少 " + r.missing.join("、"));
  const res = await fetch(r.url, { headers: auth() });
  if (!res.ok) throw Error("下载失败");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await res.blob());
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
async function batch() {
  const name = prompt("新批次名称");
  if (!name) return;
  await api(
    "create_report",
    { name, purpose: purpose.value, finding_ids: ids.value },
    true,
  );
  go(3);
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
  if (status === "delivered" && !confirm("确认已对外交付？")) return;
  if (status === "cancelled" && !confirm("确认取消批次？")) return;
  return updateReport("update_report_status", {
    status,
    confirm: true,
    reason: status === "planned" ? prompt("退回理由") : undefined,
  });
}
function reorder(to: number) {
  const order = report.value.items.map((i) => i.finding_id);
  order.splice(to, 0, ...order.splice(drag.value, 1));
  return updateReport("update_report_items", { order });
}
async function control(op: string, data: any) {
  const r = await api("control/" + op, data);
  if (r.token) secret.value = r.token;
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
    { report_id: id, expected_version: r.version, finding_ids: ids.value },
    true,
  );
  go(3);
}
async function chooseCompare() {
  const id = prompt("目标记录 ID", detail.value.relations[0]?.target_id);
  if (id) compare.value = await api("get_finding", { finding_id: id });
}
const localStorage = window.localStorage,
  location = window.location,
  prompt = window.prompt.bind(window);
</script>
<template>
  <div v-if="!me" class="login">
    <form @submit.prevent="signIn">
      <b class="brand"><i>F</i> FindingHub</b>
      <h2>登录协作台账</h2>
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
  <div v-else class="layout">
    <aside>
      <b class="brand"><i>F</i> FindingHub</b>
      <el-select v-model="pid" @change="go(0)" placeholder="选择项目"
        ><el-option
          v-for="p in projects"
          :key="p.id"
          :value="p.id"
          :label="p.name + (p.archived ? ' · 已归档' : '')"
      /></el-select>
      <button @click="createProject">＋ 新建项目</button>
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
      <footer>{{ me.name }} <button @click="logout">退出</button></footer>
    </aside>
    <main v-loading="busy">
      <header>
        <div>
          <small>FindingHub　/　{{ project.name || "工作空间" }}</small>
          <h1>{{ pages[page] }}</h1>
        </div>
        <el-button
          v-if="pid && page < 3"
          :icon="Plus"
          type="primary"
          @click="edit()"
          >新增记录</el-button
        >
      </header>
      <el-alert v-if="error" type="error" :title="error"
        ><el-button @click="load()">重试</el-button></el-alert
      >
      <el-empty v-else-if="!pid && page !== 4" description="还没有可用项目"
        ><el-button type="primary" @click="createProject"
          >新建项目</el-button
        ></el-empty
      >
      <template v-else-if="page < 3">
        <section v-if="page === 0">
          <button v-for="(label, k) in queues" :key="k" @click="go(1, k)">
            {{ label }}<strong>{{ stats[k] || 0 }}</strong>
          </button>
        </section>
        <article>
          <div class="bar">
            <h3>{{ page === 0 ? "最近记录" : "记录" }} · {{ pool.total }}</h3>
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
            <el-checkbox v-model="arch" @change="load()"
              >含归档与合并</el-checkbox
            ><el-button
              @click="
                sort = sort === 'asc' ? 'desc' : 'asc';
                load();
              "
              >{{ sort === "asc" ? "最早" : "最新" }}</el-button
            >
            <el-button @click="localStorage.view = location.search"
              >保存视图</el-button
            ><el-button @click="location.search = localStorage.view || ''"
              >恢复视图</el-button
            >
          </div>
          <div class="bar" v-if="ids.length">
            跨页已选 {{ ids.length }} 条
            <el-button @click="bulk('claim_finding')">认领</el-button
            ><el-button @click="bulk('archive_finding')">归档</el-button
            ><el-button @click="bulk('restore_finding')">恢复</el-button
            ><el-button
              @click="download('export_findings', { finding_ids: ids })"
              >下载</el-button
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
            ><el-button @click="batch">新建批次</el-button
            ><el-button @click="load()">清空</el-button>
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
          <b>{{ r.name }}</b>{{ r.purpose }} · {{ r.owner }} ·
          {{ r.count }} 条　{{
            r.cancelled ? "已取消" : r.states.map((k) => states[k]).join(" / ")
          }}<el-button @click="showReport(r.id)">查看</el-button
          ><el-button @click="download('export_report', { report_id: r.id })"
            >导出</el-button
          >
        </div>
      </article>
      <article v-else>
        <div v-if="pid">
          <h3>项目成员</h3>
          <div v-for="(role, user) in project.members">
            {{ user }} · {{ role }}
          </div>
          <div class="bar">
            <el-button
              v-for="(v, k) in {
                lead: '负责人',
                contributor: '贡献者',
                reader: '读者',
                remove: '移除',
              }"
              @click="
                control('member', {
                  project_id: pid,
                  user: prompt('用户 ID'),
                  role: k,
                })
              "
              >{{ v }}</el-button
            >
            <el-button
              @click="
                settings('update_project', {
                  timezone: prompt('时区', project.timezone),
                })
              "
              >{{ project.timezone }}</el-button
            >
            <el-button
              @click="
                settings(
                  project.archived ? 'restore_project' : 'archive_project',
                )
              "
              >{{ project.archived ? "恢复" : "归档项目" }}</el-button
            >
          </div>
        </div>
        <h3>访问管理</h3>
        单文件限制 {{ me.max_bytes / 1000000 }} MB
        <div class="bar">
          <el-button
            v-if="me.admin"
            @click="control('create_user', { user: prompt('新用户 ID') })"
            >新建用户</el-button
          ><el-button
            v-for="scope in ['read', 'write', 'web']"
            @click="control('issue', { scope })"
            >签发 {{ scope }}</el-button
          >
        </div>
        <div v-for="t in tokens" class="bar">
          {{ t.scope }} · {{ t.id }} · 到期 {{ t.expires.slice(0, 10)
          }}<el-button
            :disabled="!!t.revoked"
            @click="control('revoke', { id: t.id })"
            >{{ t.revoked ? "已撤销" : "撤销" }}</el-button
          >
        </div>
      </article>
    </main>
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
        <div class="bar">
          <el-button @click="edit(detail)">编辑</el-button
          ><el-button
            @click="
              act(detail.assignee ? 'release_finding' : 'claim_finding', detail)
            "
            >{{ detail.assignee ? "释放" : "认领" }}</el-button
          ><el-button
            @click="
              act('assign_finding', detail, {
                assignee: prompt('用户 ID'),
                reason: prompt('理由'),
              })
            "
            >改派</el-button
          >
          <el-button
            @click="act('add_retest', detail, { conclusion: prompt('结论') })"
            >复测</el-button
          ><el-button
            @click="
              act('update_finding', detail, {
                notified_at: new Date().toISOString(),
              })
            "
            >登记已通报</el-button
          >
          <el-button
            v-if="detail.merged_into"
            @click="act('undo_merge', detail, { reason: prompt('理由') })"
            >撤销合并</el-button
          >
        </div>
        <div class="pair">
          <pre>{{ detail.content }}</pre>
          <pre v-if="compare">{{ compare.title }}\n{{ compare.content }}</pre>
        </div>
        <div class="bar">
          <el-button @click="chooseCompare">对比其他记录</el-button
          ><template v-if="compare"
            ><el-button
              v-for="(v, k) in {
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
    <el-dialog :model-value="!!draft" title="记录资料" @close="draft = null"
      ><template v-if="draft">
        <el-input placeholder="标题（可选）" v-model="draft.title" /><el-input
          type="textarea"
          :rows="9"
          placeholder="只提交已选片段"
          v-model="draft.content"
        /><el-input v-model="draft.tags" placeholder="标签，以逗号分隔" />
        <p>
          通报截止时间
          <el-date-picker type="datetime" v-model="draft.deadline" />
        </p>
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
      :model-value="!!report"
      :title="report?.name"
      @close="report = null"
      ><template v-if="report">
        <div
          class="bar"
          v-for="(i, j) in report.items"
          draggable="true"
          @dragstart="drag = Number(j)"
          @dragover.prevent
          @drop="reorder(Number(j))"
        >
          {{ i.number }} · {{ i.data.title }} · v{{ i.revision }} ·
          {{ states[i.status]
          }}<el-button
            @click="
              updateReport('update_report_items', {
                items: [{ finding_id: i.finding_id, refresh: true }],
              })
            "
            >刷新版本</el-button
          >
        </div>
        <div class="bar">
          <el-button
            v-for="st in [
              'planned',
              'drafted',
              'reviewed',
              'delivered',
              'cancelled',
            ]"
            @click="transition(st)"
            >{{ states[st] }}</el-button
          >
        </div>
        <pre>{{ report.history }}</pre>
      </template></el-dialog
    >
  </div>
</template>
<style>
:root {
  --el-color-primary: #096e63;
  --el-color-primary-light-9: #e4f4f0;
  --el-border-radius-base: 7px;
  font:
    14px "Segoe UI",
    "Microsoft YaHei",
    sans-serif;
  color: #142d36;
  background: #f4f7f9;
}
* {
  box-sizing: border-box;
}
.layout {
  display: grid;
  grid-template-columns: 222px minmax(0, 1fr);
  min-height: 100vh;
}
aside {
  background: #112d36;
  color: #dce9eb;
  padding: 29px 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 21px;
  letter-spacing: -0.5px;
  margin-bottom: 18px;
}
i:not(.el-icon) {
  display: grid;
  place-items: center;
  background: #64e3bc;
  color: #112d36;
  border-radius: 9px;
  width: 34px;
  height: 34px;
  font: bold italic 24px Georgia;
}
button {
  cursor: pointer;
  color: inherit;
  background: none;
  border: 0;
  font: inherit;
}
nav button {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px;
  width: 100%;
  border-radius: 8px;
  margin: 6px 0;
}
nav button:hover,
.active {
  background: #20505a;
  color: #85f5d1;
}
footer {
  margin-top: auto;
  border-top: 1px solid #39515b;
  padding-top: 20px;
  display: flex;
  justify-content: space-between;
}
main {
  padding: 36px clamp(16px, 3vw, 60px);
  max-width: 1700px;
  width: 100%;
  margin: auto;
  margin-top: 0;
}
header,
.bar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
header {
  justify-content: space-between;
  margin-bottom: 22px;
}
h1 {
  font-size: 27px;
  margin: 10px 0;
}
small {
  color: #70828d;
}
section {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 14px;
  margin-bottom: 24px;
}
section button,
article,
form,
pre {
  background: white;
  border: 1px solid #e1e8ec;
  border-radius: 12px;
  padding: 20px;
  text-align: left;
}
section button {
  color: #596f7a;
}
section button:hover {
  border-color: #29ab91;
}
strong {
  display: block;
  font-size: 30px;
  color: #163542;
  margin-top: 12px;
}
section button:first-child strong {
  color: #07846f;
}
.bar {
  margin: 15px 0;
}
.bar .el-input {
  width: 220px;
}
.bar .el-select {
  width: 128px;
}
.bar .el-button + .el-button {
  margin: 0;
}
h3 {
  margin: 8px auto 8px 0;
}
.el-table {
  --el-table-header-bg-color: #f4f7f9;
  --el-table-header-text-color: #526771;
  --el-table-row-hover-bg-color: #f4fbf9;
}
.el-table td.el-table__cell {
  padding: 15px 0;
}
.login {
  display: grid;
  place-items: center;
  min-height: 100vh;
  background: #112d36;
}
form {
  width: min(94vw, 390px);
  padding: 36px;
}
form button,
.el-dialog .el-input,
.el-textarea {
  margin-top: 14px;
  margin-bottom: 12px;
}
form button {
  width: 100%;
}
pre,
code {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.75;
  background: #f6f9fa;
  flex: 1;
  min-width: 0;
}
.pair {
  display: flex;
  gap: 14px;
}
@media (max-width: 1100px) {
  section {
    grid-template-columns: repeat(3, 1fr);
  }
}
@media (max-width: 760px) {
  .layout {
    display: block;
  }
  aside {
    padding: 10px;
  }
  nav {
    display: flex;
    overflow: auto;
  }
  nav button {
    white-space: nowrap;
    padding: 7px;
    gap: 4px;
  }
  .brand {
    margin: 0;
  }
  section {
    grid-template-columns: repeat(2, 1fr);
  }
  article {
    padding: 10px;
  }
}
</style>
