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
  incoming: "转交给我的未写项",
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
      <el-button
        class="delivery-link"
        @click="$emit('reports')"
        :title="
          writable ? '打开报告记录，选择对应报告后确认交付' : '查看报告记录'
        "
      >
        {{ writable ? "前往交付" : "报告记录" }} <ArrowUpRight :size="16" />
      </el-button>
    </div>
    <div v-if="expanded" class="walkthrough">
      <ol>
        <li>
          <b>登记漏洞</b
          >点「登记漏洞」，填标题、正文或添加附件，至少提供一项。已有记录可直接领取。
        </li>
        <li>
          <b>领取并撰写</b
          >在「待领取」勾选记录，领取后可自行下载资料，或点「领取并生成 Agent
          清单」。别人交给你的工作在「转交给我的未写项」中，点开详情可查看交接说明。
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
        <small>已安排表示加入了报告计划，仍可按领取人判断谁负责撰写。</small>
      </div>
    </div>
    <div class="stages">
      <button
        v-for="s in stages"
        :key="s.key"
        :class="s.key"
        :title="s.help"
        :aria-pressed="!filtered && queue === s.key"
        @click="$emit('stage', s.key)"
      >
        <span
          ><component :is="s.icon" :size="18" />{{ s.name
          }}<b>{{ failed ? "—" : (stats[s.key] ?? "…") }}</b></span
        >
        <small v-if="expanded">{{ s.help }}</small>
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
    <small v-else-if="expanded"
      >选择进度或快捷筛选会重置当前条件。疑似重复和待复测不影响写作进度。</small
    >
  </article>
</template>
<style scoped>
.guide {
  margin-bottom: var(--lg);
  container-type: inline-size;
}
.guide-title,
.shortcuts,
.stages span {
  display: flex;
  align-items: center;
  gap: var(--md);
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
  gap: var(--md);
  margin: var(--md) 0;
  padding-bottom: var(--md);
  border-bottom: 1px solid var(--line);
}
.stages button {
  display: block;
  text-align: left;
  padding: var(--sm) var(--lg);
  background: transparent;
  border-radius: var(--radius);
  border: 1px solid transparent;
  color: var(--ink);
}
.stages span {
  font-weight: 500;
  gap: var(--sm);
}
.stages b {
  margin-left: auto;
  font-size: var(--display);
  line-height: 1.3;
  font-variant-numeric: tabular-nums;
}
.stages button:hover,
.shortcuts button:hover {
  background: var(--soft);
  color: var(--accent);
  border-color: var(--accent-line);
}
.stages button {
  position: relative;
}
.stages button:not(:first-child)::before {
  content: "";
  position: absolute;
  left: -7px;
  top: 20%;
  height: 60%;
  width: 1px;
  background: var(--line);
}
.stages svg {
  color: var(--accent);
}
.available svg {
  color: var(--warn);
}
.review svg {
  color: #6544b9;
}
.delivered svg {
  color: var(--success);
}
.stages button[aria-pressed="true"] svg {
  color: inherit;
}

.stages button[aria-pressed="true"] {
  color: var(--accent);
  background: var(--tint);
  border-color: var(--accent);
}
.shortcuts {
  gap: var(--xs);
}
.shortcuts button {
  font-size: var(--label);
  padding: var(--xs) var(--md);
  background: transparent;
  border-radius: var(--radius);
  color: var(--muted);
}
.shortcuts button[aria-pressed="true"] {
  color: var(--accent);
  font-weight: 600;
  background: var(--tint);
}
.guide > small {
  font-size: var(--caption);
}
.walkthrough {
  background: var(--subtle);
  padding: var(--lg);
  border-radius: var(--radius);
  margin-top: var(--md);
}
ol {
  margin: 0 0 var(--lg);
  padding-left: 20px;
  display: grid;
  gap: var(--sm);
  color: var(--body);
  font-size: var(--label);
}
li::marker {
  color: var(--accent);
  font-weight: 700;
}
li b {
  margin-right: var(--sm);
  color: var(--ink);
}
.walkthrough button {
  color: var(--accent);
  background: var(--surface);
  border: 1px solid var(--line);
}
@container (max-width:880px) {
  .stages button:nth-child(odd)::before {
    display: none;
  }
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
    gap: var(--sm);
    margin: var(--md) 0;
  }
  .stages button {
    padding: var(--sm);
  }
  .stages span {
    font-size: var(--label);
    gap: var(--xs);
  }
  .stages span svg {
    display: none;
  }
  .stages b {
    font-size: 18px;
  }
  .stages small {
    font-size: var(--caption);
  }
}
@container (max-width:380px) {
  .guide-title {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .guide-title small {
    order: 0;
    grid-row: 2;
    font-size: var(--caption);
  }
  .learn {
    font-size: var(--label);
    gap: var(--xs);
  }
  .shortcuts button {
    padding: var(--xs) var(--sm);
  }
}
</style>
