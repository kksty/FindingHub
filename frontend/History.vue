<script setup lang="ts">
import {
  GitBranch,
  Users,
  Link2,
  NotebookTabs,
  ClipboardCheck,
  Braces,
  Clock3,
} from "@lucide/vue";
import AssetLinks from "./AssetLinks.vue";
import { ref, computed, watch, shallowRef } from "vue";
const props = defineProps<{
  finding: any;
  loadActivity: (id: string) => Promise<any[]>;
  lead: boolean;
  write: boolean;
  states: Record<string, string>;
  timezone: string;
}>();
const emit = defineEmits(["restore", "source", "open", "compare", "report"]);
const selected = ref(props.finding.version);
const source = ref<any>();
const actions: Record<string, string> = {
  create_finding: "登记漏洞",
  update_finding: "编辑资料",
  restore_revision: "恢复修订",
  claim_finding: "领取",
  assign_finding: "转交",
  release_finding: "归还或回收",
  archive_finding: "归档",
  restore_finding: "恢复",
  get_finding: "查看详情",
  add_discovery: "补充来源",
  add_retest: "追加复测",
  link_findings: "关联记录",
  merge_findings: "合并",
  undo_merge: "撤销合并",
  record_written_report: "登记已写报告",
  batch_manage_findings: "批量协作",
  batch_update_findings: "批量编辑",
  batch_create_findings: "批量登记",
};
const relations: Record<string, string> = {
  recurrence: "复发",
  possible: "疑似重复",
  related: "相关",
  independent: "保持独立",
  merged: "已合并",
};

const active = ref<string[]>([]);
const activity = shallowRef<any[]>();
const loading = ref(false);
const failed = ref(false);
async function timeline() {
  if (loading.value || activity.value) return;
  loading.value = true;
  failed.value = false;
  try {
    activity.value = await props.loadActivity(props.finding.id);
  } catch {
    failed.value = true;
  } finally {
    loading.value = false;
  }
}
watch(
  () => active.value.includes("activity"),
  (show) => {
    if (show) void timeline();
  },
);
const dateFormat = computed(
  () =>
    new Intl.DateTimeFormat("zh-CN", {
      dateStyle: "short",
      timeStyle: "medium",
      hour12: false,
      timeZone: props.timezone,
    }),
);
function stamp(value: string) {
  return value ? dateFormat.value.format(new Date(value)) : "";
}
</script>
<template>
  <el-collapse v-model="active" class="history-sections">
    <el-collapse-item name="versions">
      <template #title
        ><span class="history-title"
          ><GitBranch :size="16" />修订历史<small>{{
            finding.revisions.length
          }}</small></span
        ></template
      ><template v-if="active.includes('versions')">
        <el-select v-model="selected" aria-label="查看修订版本"
          ><el-option
            v-for="x in [...finding.revisions].reverse()"
            :key="x.version"
            :value="x.version"
            :label="
              'v' +
              x.version +
              ' · ' +
              (actions[x.action] || x.action) +
              ' · ' +
              x.user +
              ' · ' +
              stamp(x.time)
            "
        /></el-select>
        <template v-for="x in finding.revisions"
          ><div v-if="selected === x.version">
            <div class="bar">
              <b>{{ x.title }}</b><small
                >附件 {{ x.attachment_ids.length }} 个</small
              ><el-button
                v-if="lead && write && selected !== finding.version"
                @click="emit('restore', selected)"
                >恢复为新版本</el-button
              >
            </div>
            <p v-if="x.folder">文件夹 · {{ x.folder }}</p>
            <AssetLinks :row="x" readonly />
            <pre>{{ x.content || "仅附件" }}</pre>
            <p v-if="x.reason">理由 · {{ x.reason }}</p>
          </div></template
        >
      </template></el-collapse-item
    >
    <el-collapse-item name="sources">
      <template #title
        ><span class="history-title"
          ><Users :size="16" />原始贡献<small>{{
            finding.discoveries.length
          }}</small></span
        ></template
      ><template v-if="active.includes('sources')">
        <el-button
          v-if="write"
          @click="source = { content: '', source_ref: '', discovered_by: '' }"
          >补充来源</el-button
        >
        <div class="stack" v-if="source">
          <el-input
            v-model="source.source_ref"
            placeholder="来源引用"
          /><el-input
            v-model="source.discovered_by"
            placeholder="实际发现者"
          /><el-input
            type="textarea"
            v-model="source.content"
            placeholder="仅粘贴获准保存的原始片段"
          />
          <div>
            <el-button
              type="primary"
              :disabled="!source.content.trim()"
              @click="emit('source', source)"
              >保存贡献</el-button
            ><el-button @click="source = null">取消</el-button>
          </div>
        </div>
        <div v-for="d in finding.discoveries" :key="d.id">
          <div class="bar">
            <small v-if="d.import_id"
              >{{ d.source }} · 第 {{ d.row }} 行 · {{ d.client_ref }} ·
              {{ d.import_id }}</small
            >
            <b>{{ d.source_ref || d.source || "未填写来源" }}</b>发现者
            {{ d.discovered_by || "未填写" }} · {{ d.submitted_by }} 提交
            <small>{{ stamp(d.time) }}</small>
          </div>
          <pre>{{ d.content || "仅附件" }}</pre>
        </div>
      </template></el-collapse-item
    >
    <el-collapse-item name="related">
      <template #title
        ><span class="history-title"
          ><Link2 :size="16" />关联与合并来源<small>{{
            finding.current_relations.length +
            finding.merged_sources.length +
            Number(!!finding.merged_into)
          }}</small></span
        ></template
      ><template v-if="active.includes('related')">
        <p
          v-if="
            !finding.current_relations.length &&
            !finding.merged_sources.length &&
            !finding.merged_into
          "
        >
          暂无关联
        </p>
        <el-button
          v-if="finding.merged_into"
          @click="emit('open', finding.merged_into)"
          >查看合并后的主记录</el-button
        >
        <div v-for="r in finding.current_relations" class="person">
          <b>{{ relations[r.relation] }}</b>{{ r.reason }}
          <el-button @click="emit('compare', r.peer_id)">并排查看</el-button>
        </div>
        <div v-for="s in finding.merged_sources" class="person">
          <b>{{ s.number }}</b>{{ s.discoveries.length }} 条原始贡献 ·
          {{ s.attachment_ids.length }} 份附件
          <el-button @click="emit('open', s.id)">查看原记录</el-button>
        </div>
      </template></el-collapse-item
    >
    <el-collapse-item name="reports">
      <template #title
        ><span class="history-title"
          ><NotebookTabs :size="16" />报告记录<small>{{
            finding.report_history.length
          }}</small></span
        ></template
      ><template v-if="active.includes('reports')">
        <p v-if="!finding.report_history.length">尚无报告记录</p>
        <div v-for="r in finding.report_history" class="person">
          <b>{{ r.name }}</b>v{{ r.revision }} · {{ r.owner }} ·
          {{
            r.cancelled && r.status !== "delivered"
              ? "已取消"
              : states[r.status]
          }}
          {{ stamp(r.delivered_at)
          }}<el-button @click="emit('report', r.id)">查看报告</el-button>
        </div>
      </template></el-collapse-item
    >
    <el-collapse-item name="retests">
      <template #title
        ><span class="history-title"
          ><ClipboardCheck :size="16" />复测记录<small>{{
            finding.retests.length
          }}</small></span
        ></template
      ><template v-if="active.includes('retests')">
        <p v-if="!finding.retests.length">暂无复测</p>
        <div v-for="r in finding.retests">
          <div class="bar">
            <b>{{ r.conclusion }}</b>{{ r.user }} · {{ stamp(r.time) }} ·
            {{ r.evidence?.length || 0 }} 份证据
          </div>
          <pre v-if="r.notes">{{ r.notes }}</pre>
        </div>
      </template></el-collapse-item
    >
    <el-collapse-item name="metadata">
      <template #title
        ><span class="history-title"
          ><Braces :size="16" />元数据<small>{{
            Object.keys(finding.metadata || {}).length
          }}</small></span
        ></template
      ><template v-if="active.includes('metadata')">
        <pre v-if="Object.keys(finding.metadata || {}).length">{{
          finding.metadata
        }}</pre>
        <p v-else>暂无元数据</p>
      </template></el-collapse-item
    >
    <el-collapse-item name="activity">
      <template #title
        ><span class="history-title"
          ><Clock3 :size="16" />操作时间线<small>{{
            activity?.length
          }}</small></span
        ></template
      ><template v-if="active.includes('activity')">
        <p v-if="loading">正在加载操作记录…</p>
        <el-button v-else-if="failed" @click="timeline"
          >加载失败，重试</el-button
        >
        <p v-else-if="!activity?.length">暂无操作记录</p>
        <div class="person" v-for="x in activity" :key="x.id">
          <small>{{ stamp(x.time) }}</small><b>{{
            actions[x.action] || x.action
          }}</b
          >{{ x.user }} · {{ x.client }} ·
          {{ x.result === "ok" ? "成功" : x.result }}
        </div></template
      ></el-collapse-item
    >
  </el-collapse>
</template>

<style scoped>
.history-sections {
  margin-top: var(--lg);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  --el-collapse-header-height: 48px;
  --el-collapse-border-color: var(--line);
}
.history-sections :deep(.el-collapse-item__header) {
  padding: 0 var(--lg);
  border-radius: var(--radius);
  line-height: 1.5;
  border-bottom: 0;
}
.history-sections :deep(.el-collapse-item + .el-collapse-item) {
  border-top: 1px solid var(--line);
}
.history-sections :deep(.el-collapse-item__wrap) {
  border: 0;
}
.history-sections :deep(.el-collapse-item__header:hover),
.history-sections :deep(.el-collapse-item__header.is-active) {
  background: var(--soft);
  color: var(--accent);
}
.history-sections :deep(.el-collapse-item__content) {
  padding: var(--lg);
  overflow-wrap: anywhere;
}
.history-title {
  display: flex;
  align-items: center;
  gap: var(--md);
  font-size: var(--text);
  font-weight: 600;
}
.history-title svg {
  color: var(--muted);
}
.history-title small {
  margin-left: auto;
  margin-right: var(--sm);
  background: var(--subtle);
  font-size: var(--caption);
  border-radius: var(--small-radius);
  padding: 0 var(--sm);
  line-height: 24px;
}
.history-sections pre {
  margin: var(--sm) 0 0;
}
.history-sections .person:last-child {
  border: 0;
  padding-bottom: 0;
}
</style>
