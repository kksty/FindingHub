<script setup lang="ts">
import { computed } from "vue";
import { Paperclip, Inbox } from "@lucide/vue";
const props = defineProps<{
  rows: any[];
  writable: boolean;
  reportMode: boolean;
  states: Record<string, string>;
  unfinished: (row: any) => boolean;
}>();
const selected = defineModel<any[]>({ required: true });
defineEmits(["open", "claim"]);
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
      <span class="serial">{{ row.number }}</span>
      <button class="subject" @click="$emit('open', row.id)">
        {{ row.title || "查看记录详情" }}
      </button>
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
            row.claimed_at ? new Date(row.claimed_at).toLocaleString() : ''
          "
          >{{ row.assignee || "未领取" }}</span
        >
        <em v-if="row.stale">已满 7 天</em>
      </span>
      <span class="attachments"
        ><Paperclip :size="14" />{{ row.attachment_count }}
        <em v-if="row.missing_count">缺 {{ row.missing_count }}</em></span
      >
      <time>{{ row.created_at.slice(0, 10) }}</time>
    </div>
  </div>
  <div v-else class="no-results">
    <Inbox :size="28" />暂无记录，试试其他筛选条件或登记新漏洞
  </div>
</template>
<style scoped>
.record {
  display: grid;
  grid-template-columns: 22px 85px minmax(120px, 1fr) 92px minmax(
      92px,
      0.38fr
    ) 78px 90px;
  gap: 12px;
  align-items: center;
  padding: 13px 14px;
  border-bottom: 1px solid var(--line);
  font-size: 13px;
  color: #475570;
  overflow-wrap: anywhere;
}
.headings {
  background: #f4f7fb;
  color: #52647d;
  font-weight: 600;
  border-radius: 9px 9px 0 0;
}
.record:not(.headings):hover {
  background: #f6f8ff;
}
.record.picked,
.record.picked:hover {
  background: #f0f3ff;
  box-shadow: inset 3px 0 var(--accent);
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
  color: #61718b;
}
.subject {
  font-weight: 600;
  color: #213451;
  font-size: 14px;
  text-align: left;
  justify-content: start;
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
  gap: 5px;
}
.phase {
  font-size: 12px;
  background: #f1f4f8;
  padding: 3px 9px;
  border-radius: 6px;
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
  color: #936009;
  background: #fff5db;
}
[data-phase="已领取"],
[data-phase="已安排"] {
  color: #454ac6;
  background: #ebeefe;
}
[data-phase="已写"],
[data-phase="已交付"] {
  color: #08735e;
  background: #dff7ee;
}
em {
  font-size: 12px;
  color: #ac4a0e;
  font-style: normal;
}
.no-results {
  justify-content: center;
  padding: 45px 0;
  color: #667790;
  flex-direction: column;
}
.records {
  container-type: inline-size;
}
@container (max-width:760px) {
  .record {
    grid-template-columns: 20px 1fr auto auto;
    gap: 7px 10px;
    padding: 13px 7px;
  }
  .headings span {
    display: none;
  }
  .headings:after {
    content: "选择本页";
    grid-column: 2/-1;
  }
  .subject {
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
    font-size: 12px;
  }
}
</style>
