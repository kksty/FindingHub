<script setup lang="ts">
import {
  Inbox,
  PenLine,
  ClipboardCheck,
  CheckCircle2,
  BookOpen,
  ChevronDown,
  ArrowUpRight,
} from "@lucide/vue";

defineProps<{
  stats: Record<string, number>;
  queue: string;
  failed: boolean;
  filtered: boolean;
  writable: boolean;
}>();
defineEmits(["stage", "create", "reports", "retry"]);
const expanded = defineModel<boolean>({ required: true });
const stages = [
  {
    key: "available",
    name: "待领取",
    icon: Inbox,
    help: "尚无人负责，点击领取即可接手",
  },
  {
    key: "writing",
    name: "已领取",
    icon: PenLine,
    help: "已有人接手，尚未登记成稿",
  },
  {
    key: "review",
    name: "已写待交付",
    icon: ClipboardCheck,
    help: "报告已写完，等待交付给客户",
  },
  {
    key: "delivered",
    name: "已交付",
    icon: CheckCircle2,
    help: "已确认交付，可查看报告记录",
  },
];
const reminders = {
  claimed: "我领取的未写项",
  duplicate: "疑似重复",
  retest: "待复测",
  incomplete: "缺少附件",
  due: "通报临期",
  overdue: "通报逾期",
};
</script>
<template>
  <article class="guide">
    <div class="guide-title">
      <h3>常规报告进度</h3>
      <small>全项目 · 不含归档和合并记录</small>
      <button
        class="learn"
        @click="expanded = !expanded"
        :aria-expanded="expanded"
      >
        <BookOpen :size="16" />新手指南<ChevronDown :size="15" />
      </button>
    </div>
    <div v-if="expanded" class="walkthrough">
      <ol>
        <li>
          <b>登记漏洞</b
          >点「登记漏洞」，填标题、正文或添加附件，至少提供一项。已有记录可直接领取。
        </li>
        <li>
          <b>领取并撰写</b
          >在「待领取」里点击标题查看资料，点「领取」后由你负责。可下载资料包自行撰写，或从「更多操作」复制清单给已连接的
          AI 助手。
        </li>
        <li>
          <b>登记已写</b
          >点「我领取的未写项」，勾选写进同一份报告的记录，点「登记报告已写完」，填写报告名称。
        </li>
        <li>
          <b>确认交付</b
          >实际发给客户后，再到「报告记录」打开对应报告，标记已交付。平台不会自动发给客户。
        </li>
      </ol>
      <div class="shortcuts">
        <button v-if="writable" @click="$emit('create')">
          登记一条漏洞 <ArrowUpRight :size="15" />
        </button>
        <button @click="$emit('reports')">
          前往报告记录 <ArrowUpRight :size="15" />
        </button>
        <small>已安排表示加入了报告计划，仍可按领取人判断谁负责撰写。</small>
      </div>
    </div>
    <div class="stages">
      <button
        v-for="s in stages"
        :key="s.key"
        :class="s.key"
        :aria-pressed="!filtered && queue === s.key"
        @click="$emit('stage', s.key)"
      >
        <span
          ><component :is="s.icon" :size="18" />{{ s.name
          }}<b>{{ failed ? "—" : (stats[s.key] ?? "…") }}</b></span
        >
        <small>{{ s.help }}</small>
      </button>
    </div>
    <div class="shortcuts">
      <button :aria-pressed="!queue && !filtered" @click="$emit('stage', '')">
        全部 {{ failed ? "—" : (stats.unique ?? "…") }}
      </button>
      <button
        v-for="(name, key) in reminders"
        :key="key"
        :aria-pressed="!filtered && queue === key"
        @click="$emit('stage', key)"
      >
        {{ name }} {{ failed ? "—" : (stats[key] ?? "…") }}
      </button>
    </div>
    <small v-if="failed"
      >数量暂时无法加载 <button @click="$emit('retry')">重试</button></small
    >
    <small v-else
      >点击上方任一项可重置筛选并查看记录。快捷筛选可重叠，疑似重复和待复测不影响写作进度。</small
    >
  </article>
</template>
<style scoped>
.guide {
  margin-bottom: 18px;
  container-type: inline-size;
}
.guide-title,
.shortcuts,
.stages span {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.guide-title h3 {
  margin: 0;
}
.learn {
  margin-left: auto;
  color: var(--accent);
  font-weight: 600;
}
.learn[aria-expanded="true"] svg:last-child {
  transform: rotate(180deg);
}
.stages {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin: 16px 0;
}
.stages button {
  display: block;
  text-align: left;
  padding: 13px 15px;
  background: var(--tint);
  border-radius: 11px;
  border: 1px solid transparent;
  color: var(--ink);
}
.available {
  --tint: #fff8e9;
  --ink: #895608;
}
.writing {
  --tint: #eff3ff;
  --ink: #3459b6;
}
.review {
  --tint: #f5f1ff;
  --ink: #6a40b4;
}
.delivered {
  --tint: #eaf9f3;
  --ink: #08745b;
}
.stages span {
  font-weight: 650;
  gap: 7px;
  margin-bottom: 4px;
}
.stages b {
  margin-left: auto;
  font-size: 23px;
  line-height: 1.3;
  font-variant-numeric: tabular-nums;
}
.stages button:hover,
.stages button[aria-pressed="true"] {
  border-color: currentColor;
  box-shadow: 0 0 0 1px currentColor;
}
.shortcuts {
  gap: 7px;
  margin-bottom: 8px;
}
.shortcuts button {
  font-size: 13px;
  padding: 5px 11px;
  background: #f4f6fa;
  border-radius: 7px;
  color: #42536c;
}
.shortcuts button:hover,
.shortcuts button[aria-pressed="true"] {
  color: #fff;
  background: var(--accent);
}
.guide > small {
  font-size: 12px;
}
.walkthrough {
  background: #f7f9fd;
  padding: 14px 18px;
  border-radius: 10px;
  margin-top: 13px;
}
ol {
  margin: 0 0 14px;
  padding-left: 20px;
  display: grid;
  gap: 9px;
  color: #465976;
  font-size: 13px;
}
li::marker {
  color: var(--accent);
  font-weight: 700;
}
li b {
  margin-right: 9px;
  color: #233755;
}
.walkthrough button {
  color: var(--accent);
  background: white;
  border: 1px solid #dae1f3;
}
@container (max-width:920px) {
  .stages {
    grid-template-columns: repeat(2, 1fr);
  }
}
@container (max-width:540px) {
  .guide-title small {
    order: 3;
    width: 100%;
  }
  .stages {
    gap: 7px;
    margin: 10px 0;
  }
  .stages button {
    padding: 10px;
  }
  .stages span {
    font-size: 13px;
    gap: 4px;
  }
  .stages span svg {
    display: none;
  }
  .stages b {
    font-size: 18px;
  }
  .stages small {
    font-size: 12px;
  }
}
</style>
