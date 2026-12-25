<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from "vue";
import { ElMessage } from "element-plus";
import {
  DatabaseBackup,
  CalendarClock,
  Activity,
  Save,
  Play,
} from "@lucide/vue";
const props = defineProps<{ api: Function }>();
const status = ref<any>(),
  form = ref<any>(),
  busy = ref(false),
  failure = ref("");
let timer: number;
const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const stamp = (t: number) => new Date(t * 1000).toLocaleString();
async function refresh() {
  try {
    const r = await props.api("control/backup_status");
    status.value = r;
    if (!form.value)
      form.value = {
        enabled: r.enabled,
        days: r.days,
        keep_count: r.keep_count,
        folder: r.folder,
      };
    failure.value = "";
  } catch (e: any) {
    failure.value = e.message;
  }
}
onMounted(() => {
  refresh();
  timer = window.setInterval(refresh, 10000);
});
onBeforeUnmount(() => clearInterval(timer));
async function save(manual = false) {
  busy.value = true;
  try {
    await props.api(
      manual ? "control/backup_now" : "control/backup_settings",
      manual ? {} : form.value,
      true,
    );
    ElMessage.success(manual ? "已提交备份请求" : "已保存备份计划");
    await refresh();
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <el-alert v-if="failure" type="error" :title="failure" />
  <div class="stack" v-if="form">
    <section class="scope">
      <h3><DatabaseBackup />全平台备份</h3>
      <small>备份时间按本机时区 {{ localZone }} 显示</small>
      <p>
        所有项目（含已归档项目）共用一份计划。每次保存平台数据库和附件，包括账号、权限、漏洞、报告和操作记录。
      </p>
      <small
        >不包含登录令牌、临时导出包和服务器 .env
        配置。请单独保管部署配置。</small
      >
    </section>
    <div class="backup-grid">
      <section class="stack">
        <h3><CalendarClock />备份计划</h3>
        <el-checkbox v-model="form.enabled">启用定期备份</el-checkbox>
        <div class="intervals">
          <label
            >备份间隔（天）
            <el-input-number
              aria-label="备份间隔（天）"
              v-model="form.days"
              :min="1"
              :max="3650"
              :precision="0"
            /> </label
          ><label
            >保留数量（份）
            <el-input-number
              aria-label="保留数量（份）"
              v-model="form.keep_count"
              :min="1"
              :max="100"
              :precision="0"
            />
          </label>
        </div>
        <label>备份目录（相对于备份根目录）</label>
        <el-input
          v-model="form.folder"
          maxlength="64"
          placeholder="英文字母、数字、短横线或下划线"
        />
        <small
          >默认根目录为服务器部署目录下的
          backup。更换目录后旧目录不清理。手动备份也参与轮换，升级前备份单独保存。</small
        >
        <div class="bar">
          <el-button type="primary" :icon="Save" :loading="busy" @click="save()"
            >保存计划</el-button
          ><el-button
            :disabled="busy || status.requested || status.state === 'running'"
            :icon="Play"
            @click="save(true)"
            >按已保存设置立即备份</el-button
          >
        </div>
      </section>
      <section class="stack">
        <h3><Activity />运行状态</h3>
        <div>
          <el-tag :type="status.enabled ? 'success' : 'info'">{{
            status.enabled
              ? "每 " + status.days + " 天自动备份"
              : "自动备份已关闭"
          }}</el-tag>　保留最近 {{ status.keep_count }} 份
        </div>
        <small>当前备份子目录 · {{ status.folder }}</small>
        <el-alert
          v-if="status.state === 'failed'"
          type="error"
          title="备份失败，5 分钟后重试。请检查备份服务日志、磁盘空间和目录权限。"
        />
        <p v-if="status.state === 'running'">正在备份</p>
        <p
          v-else-if="
            !status.heartbeat || Date.now() / 1000 - status.heartbeat > 90
          "
        >
          等待备份服务响应
        </p>
        <p v-else-if="status.requested">已排队</p>
        <p>
          上次成功　{{
            status.last_success ? stamp(status.last_success) : "尚无成功记录"
          }}
        </p>
        <code v-if="status.filename">{{ status.filename }}</code>
        <p>
          下次计划　{{
            status.next_run === null
              ? "已关闭"
              : status.next_run > Date.now() / 1000
                ? stamp(status.next_run)
                : "等待执行"
          }}
        </p>
      </section>
    </div>
  </div>
</template>
<style scoped>
h3 {
  display: flex;
  align-items: center;
  gap: var(--sm);
}
h3 svg {
  color: var(--accent);
  width: 19px;
  height: 19px;
}
.intervals {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: var(--md);
}
.intervals label {
  display: grid;
  gap: var(--sm);
  min-width: 0;
}
.backup-grid .bar {
  margin: 0;
  gap: var(--sm);
}
.backup-grid section:last-child {
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  align-self: start;
}
.backup-grid p,
.scope p {
  font-size: var(--text);
}
.scope {
  background: var(--subtle);
  border-radius: var(--radius);
  padding: 20px 20px;
  color: var(--body);
}
.scope p {
  margin: var(--sm) 0;
  line-height: 1.7;
}
.backup-grid {
  display: grid;
  grid-template-columns: 1.35fr 1fr;
  gap: var(--xl);
}
.backup-grid section {
  min-width: 0;
  align-content: start;
  overflow-wrap: anywhere;
}
.backup-grid p {
  margin: 0;
}
.backup-grid .el-input-number {
  width: 100%;
}
@container (max-width: 740px) {
  .backup-grid {
    grid-template-columns: 1fr;
  }
}
</style>
