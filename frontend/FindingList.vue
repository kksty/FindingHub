<script setup lang="ts">
import AssetLinks from "./AssetLinks.vue";
import { projectTime } from "./projectTime";
import { computed } from "vue";
import { Paperclip, Inbox, Folder } from "@lucide/vue";
const props = defineProps<{
  rows: any[];
  timezone: string;
  writable: boolean;
  reportMode: boolean;
  states: Record<string, string>;
  unfinished: (row: any) => boolean;
}>();
const selected = defineModel<any[]>({ required: true });
defineEmits(["open", "claim", "asset", "folder"]);
const picked = computed(() => new Set(selected.value.map((r) => r.id)));
const count = computed(
  () => props.rows.filter((r) => picked.value.has(r.id)).length,
);
function togglePage() {
  const page = new Set(props.rows.map((r) => r.id));
  const others = selected.value.filter((r) => !page.has(r.id));
  selected.value =
    count.value === props.rows.length ? others : others.concat(props.rows);
}
function status(row: any) {
  if (row.archived) return "已归档";
  if (row.merged_into) return "已合并";
  if (!props.reportMode && props.unfinished(row))
    return row.assignee ? "已领取" : "待领取";
  return props.states[row.report_status];
}
</script>
<template>
  <div class="records" v-if="rows.length">
    <div class="record headings">
      <input
        type="checkbox"
        aria-label="选择本页"
        :checked="count === rows.length"
        :indeterminate="count > 0 && count < rows.length"
        @change="togglePage"
      />
      <span>编号</span><span>漏洞标题</span><span>写作进度</span
      ><span>领取人</span><span>附件</span><span>登记日期</span>
    </div>
    <div
      v-for="row in rows"
      :key="row.id"
      v-memo="[
        row,
        picked.has(row.id),
        !!selected.length,
        writable,
        reportMode,
        timezone,
        states,
        unfinished,
      ]"
      class="record"
      :class="{ picked: picked.has(row.id) }"
    >
      <input
        type="checkbox"
        :aria-label="row.number"
        :checked="picked.has(row.id)"
        @change="
          selected = picked.has(row.id)
            ? selected.filter((x) => x.id !== row.id)
            : [...selected, row]
        "
      />
      <span class="serial truncate" :title="row.number">{{ row.number }}</span>
      <div class="subject-cell">
        <button
          class="subject"
          :title="row.title || '查看记录详情'"
          @click="$emit('open', row.id)"
        >
          {{ row.title || "查看记录详情" }}
        </button>
        <button
          v-if="row.folder"
          class="row-folder"
          :title="'查看文件夹 · ' + row.folder"
          @click="$emit('folder', row.folder)"
        >
          <Folder :size="13" /><span class="truncate">{{ row.folder }}</span>
        </button>
        <small
          v-if="row.note"
          class="transfer-summary truncate"
          :title="row.note"
          >备注 · {{ row.note }}</small
        >
        <AssetLinks
          :row="row"
          compact
          @select="(key, value) => $emit('asset', key, value)"
        />
        <small
          v-if="row.handoff && unfinished(row)"
          class="transfer-summary truncate"
          :title="row.handoff.reason"
        >
          {{ row.handoff.by }}
          {{ row.handoff.previous_assignee ? "转交" : "分配" }} ·
          {{ row.handoff.reason }}
        </small>
      </div>
      <span class="phase" :data-phase="status(row)">{{ status(row) }}</span>
      <span class="owner">
        <button
          v-if="
            writable && unfinished(row) && !row.assignee && !selected.length
          "
          @click="$emit('claim', row)"
        >
          领取
        </button>
        <span
          v-else
          :title="
            [row.assignee, projectTime(row.claimed_at, timezone)]
              .filter(Boolean)
              .join(' · ')
          "
          >{{ row.assignee || "未领取" }}</span
        >
        <em v-if="row.stale">已满 7 天</em>
      </span>
      <span class="attachments"
        ><Paperclip :size="14" />{{ row.attachment_count }}
        <em v-if="row.missing_count">缺 {{ row.missing_count }}</em></span
      >
      <time
        :datetime="row.created_at"
        :title="projectTime(row.created_at, timezone) + ' · ' + timezone"
        >{{ projectTime(row.created_at, timezone, true) }}</time
      >
    </div>
  </div>
  <div v-else class="no-results">
    <Inbox :size="28" />暂无记录，试试其他筛选条件或登记新漏洞
  </div>
</template>
<style scoped>
.transfer-summary {
  display: block;
  color: var(--accent);
  margin-top: var(--xs);
}
.row-folder {
  max-width: 100%;
  gap: var(--xs);
  color: var(--muted);
  font-size: var(--caption);
  padding: 0;
  margin-top: var(--xs);
}
.row-folder:hover {
  color: var(--accent);
}

.record {
  display: grid;
  grid-template-columns:
    20px 88px minmax(140px, 1fr) 88px minmax(96px, 0.32fr)
    80px 96px;
  gap: var(--md);
  align-items: center;
  padding: 14px var(--lg);
  border-bottom: 1px solid var(--line);
  font-size: var(--label);
  color: var(--body);
  overflow-wrap: anywhere;
}
.headings {
  background: var(--subtle);
  color: var(--body);
  font-size: var(--label);
  font-weight: 600;
  border-radius: var(--radius) var(--radius) 0 0;
}
.record:not(.headings):hover {
  background: var(--soft);
}
.record.picked,
.record.picked:hover {
  background: var(--tint);
  box-shadow: inset 2px 0 var(--accent);
}
input {
  width: 16px;
  height: 16px;
  cursor: pointer;
  margin: 0;
}
.serial,
time,
.attachments {
  font-variant-numeric: tabular-nums;
  color: var(--muted);
}
.subject-cell {
  min-width: 0;
}
.subject {
  font-weight: 600;
  color: var(--ink);
  font-size: 16px;
  line-height: 1.55;
  text-align: left;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  max-width: 100%;
  overflow-wrap: anywhere;
  padding: 0;
}
.subject:hover,
.owner button {
  color: var(--accent);
  text-decoration: underline;
  text-underline-offset: 4px;
}
.phase,
.attachments,
.no-results {
  display: flex;
  align-items: center;
  gap: var(--xs);
}
.phase {
  font-size: var(--label);
  white-space: nowrap;
  background: var(--subtle);
  padding: var(--xs) var(--sm);
  border-radius: var(--radius);
  width: fit-content;
}
.phase:before {
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}
[data-phase="待领取"] {
  color: var(--warn);
  background: var(--warn-bg);
}
[data-phase="已领取"],
[data-phase="已安排"] {
  color: var(--accent);
  background: var(--tint);
}
[data-phase="已写"] {
  color: #6544b9;
  background: #f1edff;
}
[data-phase="已交付"] {
  color: var(--success);
  background: var(--success-bg);
}
em {
  font-size: var(--caption);
  color: var(--warn);
  font-style: normal;
}
.no-results {
  justify-content: center;
  padding: 48px 0;
  color: var(--muted);
  flex-direction: column;
}
.owner {
  min-width: 0;
}
.owner span {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.serial {
  font-family: var(--mono);
  font-size: var(--caption);
}
.no-results {
  text-align: center;
}
.records {
  container-type: inline-size;
}
@container (max-width:780px) {
  .record {
    grid-template-columns: 16px minmax(0, 1fr) auto auto;
    gap: var(--sm) var(--md);
    padding: var(--md) var(--sm);
  }
  .headings span {
    display: none;
  }
  .headings:after {
    content: "选择本页";
    grid-column: 2/-1;
  }
  .subject-cell {
    grid-column: 2/-1;
    grid-row: 2;
  }
  .phase {
    grid-row: 1;
    grid-column: 3/-1;
    justify-self: end;
  }
  .owner {
    grid-column: 2;
  }
  time,
  .attachments,
  .owner {
    font-size: var(--caption);
  }
}
@container (max-width:312px) {
  .record {
    grid-template-columns: 16px minmax(0, 1fr) auto;
  }
  time {
    grid-column: 2/-1;
  }
}
</style>
