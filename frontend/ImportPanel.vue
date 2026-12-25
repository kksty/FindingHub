<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount } from "vue";
import "element-plus/es/components/table/style/css";
import { ElTable, ElTableColumn, ElMessage } from "element-plus";
import { projectTime } from "./projectTime";
const props = defineProps<{ mode: string; api: Function; timezone: string }>();
defineEmits(["close"]);
const raw = ref(""),
  source = ref(""),
  rows = ref<any[]>([]),
  tasks = ref<any[]>([]),
  active = ref<any>(),
  fixes = ref(""),
  busy = ref(false),
  filters = ref<any>({}),
  error = ref("");
const scope = ref("all");
const visibleRows = computed(() =>
  rows.value.filter(
    (r) =>
      scope.value === "all" ||
      (scope.value === "missing" ? r.missing.length : r.status === scope.value),
  ),
);
let stopped = false;
onBeforeUnmount(() => (stopped = true));
const audit = props.mode === "操作记录";
async function run(fn: Function) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    await fn();
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
async function list() {
  tasks.value = (
    await props.api(audit ? "get_activity" : "list_imports", filters.value)
  ).items;
}
onMounted(() => run(list));
function items() {
  let data: any[];
  try {
    data = JSON.parse(raw.value);
  } catch {
    throw Error("无法解析 JSON，请检查引号、逗号及数组格式");
  }
  if (
    Array.isArray(data) &&
    data.some((r) => !r || typeof r !== "object" || Array.isArray(r))
  )
    throw Error("每行都应为包含标题、正文或附件的 JSON 对象");
  if (!Array.isArray(data) || !data.length || data.length > 500)
    throw Error("请提供 1 到 500 条记录的 JSON 数组");
  return data;
}
async function preview() {
  rows.value = (await props.api("preview_import", { items: items() })).items;
}
async function file(e: any) {
  const f = e.target.files[0];
  if (f) {
    source.value = f.name;
    rows.value = [];
    raw.value = "";
    await run(async () => {
      raw.value = await f.text();
    });
  }
}
async function detail(id: string) {
  active.value = await props.api("get_import", { import_id: id });
  fixes.value = JSON.stringify(
    active.value.items
      .filter((r) => r.status === "failed")
      .sort((a, b) => a.attempts - b.attempts)
      .slice(0, 20)
      .map((r) => ({ ...r.input, row: r.row })),
    null,
    2,
  );
}
async function resume(id: string, retry = false) {
  let more = true;
  while (more && !stopped) {
    const result = await props.api(
      retry ? "retry_import" : "resume_import",
      { import_id: id, ...(retry ? { items: JSON.parse(fixes.value) } : {}) },
      true,
    );
    more = !retry && result.pending > 0;
    await list();
  }
  if (!stopped) {
    await detail(id);
    ElMessage.success("任务进度已保存");
  }
}
async function create() {
  const data = items()
    .map((item, i) => ({ ...item, source_row: i + 1 }))
    .filter((_, i) => rows.value[i].include);
  if (!source.value.trim() || !data.length) throw Error("请填写来源并选择记录");
  const job = await props.api(
    "create_import",
    { source: source.value, items: data },
    true,
  );
  rows.value = [];
  raw.value = "";
  await list();
  await resume(job.id);
}
async function prepare() {
  scope.value = "all";
  await preview();
  for (const r of rows.value) r.include = r.status === "new";
}
const labels: any = {
  new: "新增",
  duplicate: "疑似重复",
  invalid: "无效",
  pending: "待继续",
  done: "完成",
  failed: "有失败",
};
</script>
<template>
  <el-drawer
    :model-value="true"
    size="min(920px,96vw)"
    :title="mode"
    @close="$emit('close')"
  >
    <el-alert v-if="error" type="error" :title="error" />
    <template v-if="audit">
      <div class="bar">
        <el-input v-model="filters.user" placeholder="账号" /><el-input
          v-model="filters.client"
          placeholder="客户端全名"
        /><el-input
          v-model="filters.operation"
          placeholder="操作名"
        /><el-button @click="run(list)">查询</el-button>
      </div>
      <p>最近 100 次操作 · {{ timezone }} · 客户端名称由请求方提供</p>
      <el-table :data="tasks"
        ><el-table-column label="时间" width="165"
          ><template #default="{ row }">{{
            projectTime(row.time, timezone)
          }}</template></el-table-column
        ><el-table-column prop="user" label="账号" /><el-table-column
          prop="client"
          label="客户端"
          show-overflow-tooltip /><el-table-column
          prop="action"
          label="操作"
          width="180" /><el-table-column
          prop="resource"
          label="对象"
          show-overflow-tooltip /><el-table-column prop="result" label="结果"
      /></el-table>
    </template>
    <div v-else class="stack">
      <p>
        选择 JSON 文件或粘贴数组，每次最多 500
        条。附件可选。疑似重复默认不选，无效行需修正后重新预览。关闭面板会在当前分段完成后暂停。
      </p>
      <input type="file" accept=".json" @change="file" :disabled="busy" />
      <el-input v-model="source" placeholder="导入来源，如文件名或工单号" />
      <el-input
        type="textarea"
        :rows="4"
        v-model="raw"
        :disabled="busy"
        @input="rows = []"
        placeholder='[{"title":"示例","content":"材料正文","source_ref":"工单编号"}]'
      />
      <div class="bar">
        <el-button :disabled="busy" @click="run(prepare)">预览入库</el-button
        ><el-button
          v-if="rows.length"
          :loading="busy"
          type="primary"
          @click="run(create)"
          >导入所选 {{ rows.filter((r) => r.include).length }} 条</el-button
        >
      </div>
      <template v-if="rows.length">
        <b
          >新增 {{ rows.filter((r) => r.status === "new").length }} · 疑似重复
          {{ rows.filter((r) => r.status === "duplicate").length }} · 缺少附件
          {{ rows.filter((r) => r.missing.length).length }}</b
        >
        <div class="bar">
          <el-select v-model="scope" aria-label="预览筛选"
            ><el-option
              v-for="(label, key) in {
                all: '所有行',
                new: '新增',
                duplicate: '疑似重复',
                missing: '缺少附件',
                invalid: '无效',
              }"
              :value="key"
              :label="label"
          /></el-select>
          <small
            >显示 {{ visibleRows.length }} /
            {{ rows.length }} 行，导入包含其他筛选下的勾选项</small
          >
        </div>
        <el-table :data="visibleRows" row-key="row" max-height="300"
          ><el-table-column label="选择" width="70"
            ><template #default="{ row }"
              ><el-checkbox
                :disabled="busy || row.status === 'invalid'"
                v-model="row.include" /></template></el-table-column
          ><el-table-column prop="row" label="行" width="60" /><el-table-column
            prop="title"
            label="标题"
          /><el-table-column label="判断"
            ><template #default="{ row }"
              >{{ labels[row.status] }} {{ row.duplicates.join("、") }}
              {{
                row.error === "empty_finding"
                  ? "请补充标题、正文或附件"
                  : row.error
              }}</template
            ></el-table-column
          ><el-table-column label="缺少附件"
            ><template #default="{ row }">{{
              row.missing.join("、")
            }}</template></el-table-column
          ></el-table
        >
      </template>
      <h3>导入任务</h3>
      <div v-for="t in tasks" class="job">
        <b>{{ t.source }}</b> · {{ t.user }} · {{ t.client }} ·
        {{ projectTime(t.updated, timezone) }}
        <el-progress :percentage="t.progress" />
        {{ labels[t.status] }} · 成功 {{ t.done }} / {{ t.total }} · 失败
        {{ t.failed }}
        <el-button link @click="run(() => detail(t.id))">查看明细</el-button>
        <el-button
          v-if="t.pending"
          :disabled="busy"
          @click="run(() => resume(t.id))"
          >继续导入</el-button
        >
      </div>
      <template v-if="active"
        ><h3>{{ active.source }} · 逐行结果</h3>
        <div style="max-height: 220px; overflow: auto">
          <div v-for="r in active.items">
            任务行 {{ r.row }} · 来源行 {{ r.source_row || r.row }} ·
            {{ r.input.client_ref || r.input.title }}
            {{ r.number || r.error || labels[r.status] }} · 尝试
            {{ r.attempts }} 次
          </div>
        </div>
        <template v-if="active.failed"
          ><p>保留 row 任务行号，仅重试下方列出的失败行，每次最多 20 条。</p>
          <el-input type="textarea" :rows="6" v-model="fixes" /><el-button
            :disabled="busy"
            @click="run(() => resume(active.id, true))"
            >重试失败行</el-button
          ></template
        >
      </template>
    </div>
  </el-drawer>
</template>
<style scoped>
.job {
  border-bottom: 1px solid var(--line);
  padding: var(--md) 0;
  overflow-wrap: anywhere;
}
.bar .el-input {
  max-width: 180px;
}
</style>
