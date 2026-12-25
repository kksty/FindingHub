<script setup lang="ts">
import { computed } from "vue";
import { Temporal } from "@js-temporal/polyfill";
import { ElMessage } from "element-plus";
import { projectTime } from "./projectTime";

const props = defineProps<{
  zone: string;
  label: string;
  disabled?: boolean;
}>();
const instant = defineModel<string>();
const wallTime = computed(() =>
  projectTime(instant.value, props.zone).replace(" ", "T"),
);
function change(event: Event) {
  const field = event.target as HTMLInputElement;
  if (!field.value && !field.validity.badInput) {
    instant.value = undefined;
    return;
  }
  try {
    // Native datetime-local supplies a calendar value without a browser offset.
    const local = Temporal.PlainDateTime.from(field.value);
    instant.value = local
      .toZonedDateTime(props.zone, { disambiguation: "reject" })
      .toInstant()
      .toString();
  } catch {
    field.value = wallTime.value;
    ElMessage.error("时间无效或遇到夏令时切换，已恢复原值，请重新选择");
  }
}
</script>
<template>
  <label class="project-time"
    >{{ label }}
    <input
      type="datetime-local"
      step="1"
      :aria-label="label"
      :disabled="disabled || !zone"
      :value="wallTime"
      @change="change"
    />
  </label>
</template>
<style scoped>
.project-time {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sm);
  align-items: center;
  max-width: 100%;
  color: var(--body);
  font-size: var(--label);
}
input {
  min-width: 0;
  max-width: 100%;
  font: inherit;
  color: inherit;
  padding: 6px 9px;
  border: 1px solid var(--edge);
  border-radius: var(--radius);
  background: var(--surface);
}
input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
input:disabled {
  background: var(--subtle);
  opacity: 0.65;
}
</style>
