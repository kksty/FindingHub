<script setup lang="ts">
import { useId } from "vue";
import { Folder } from "@lucide/vue";
defineProps<{ folders: { folder: string; count: number }[] }>();
const path = defineModel<string>({ required: true });
const list = useId();
</script>
<template>
  <div class="folder-input">
    <label :for="list + '-input'">文件夹</label>
    <el-input
      :id="list + '-input'"
      v-model="path"
      :list="list"
      :prefix-icon="Folder"
      clearable
      maxlength="256"
      placeholder="选择或输入路径，例如 单位 / 系统"
    />
    <datalist :id="list">
      <option v-for="item in folders" :key="item.folder" :value="item.folder" />
    </datalist>
    <small>用 / 分层，保存时自动创建。留空为未分类。</small>
  </div>
</template>
<style scoped>
.folder-input {
  display: grid;
  gap: var(--xs);
  margin: var(--md) 0;
}
.folder-input label {
  font-weight: 600;
  color: var(--ink);
}
.folder-input small {
  font-size: var(--caption);
}
</style>
