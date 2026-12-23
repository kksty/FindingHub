<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from "vue";
import { ElMessage } from "element-plus";
const props = defineProps<{ api: Function }>();
const status = ref<any>(),
  form = ref<any>(),
  busy = ref(false),
  failure = ref("");
let timer: number;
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
    <h3>数据库与附件备份</h3>
    <el-checkbox v-model="form.enabled">启用定期备份</el-checkbox>
    <div class="bar">
      每
      <el-input-number
        v-model="form.days"
        :min="1"
        :max="3650"
        :precision="0"
      />
      天一次，保留最近
      <el-input-number
        v-model="form.keep_count"
        :min="1"
        :max="100"
        :precision="0"
      />
      份
    </div>
    <label>备份目录（相对于备份根目录）</label>
    <el-input
      v-model="form.folder"
      maxlength="64"
      placeholder="英文字母、数字、短横线或下划线"
    />
    <small
      >默认根目录为项目下的
      backup。更换目录后旧目录不清理。手动备份也参与轮换，升级前备份单独保存。</small
    >
    <div class="bar">
      <el-button type="primary" :loading="busy" @click="save()"
        >保存计划</el-button
      ><el-button
        :disabled="busy || status.requested || status.state === 'running'"
        @click="save(true)"
        >按已保存设置立即备份</el-button
      >
    </div>
    <h3>运行状态</h3>
    <el-alert
      v-if="status.state === 'failed'"
      type="error"
      title="备份失败，5 分钟后重试。请检查备份服务日志、磁盘空间和目录权限。"
    />
    <p v-if="status.state === 'running'">正在备份</p>
    <p
      v-else-if="!status.heartbeat || Date.now() / 1000 - status.heartbeat > 90"
    >
      等待备份服务响应
    </p>
    <p v-else-if="status.requested">已排队</p>
    <p>
      上次成功　{{
        status.last_success ? stamp(status.last_success) : "尚无成功记录"
      }}
    </p>
    <code>{{ status.filename }}</code>
    <p>
      下次计划　{{
        status.next_run === null
          ? "已关闭"
          : status.next_run > Date.now() / 1000
            ? stamp(status.next_run)
            : "等待执行"
      }}
    </p>
  </div>
</template>
