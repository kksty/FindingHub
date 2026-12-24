<script setup lang="ts">
import { computed } from "vue";
import { linkedAssets, type AssetQuery } from "./assets";
const props = defineProps<{
  row: any;
  compact?: boolean;
  readonly?: boolean;
}>();
defineEmits<{ select: [key: AssetQuery, value: string] }>();
const links = computed(() => linkedAssets(props.row, props.compact));
const visible = computed(() =>
  props.compact ? links.value.slice(0, 3) : links.value,
);
</script>
<template>
  <div v-if="links.length" class="asset-links" :class="{ brief: compact }">
    <template v-for="link in visible" :key="link.query + link.value">
      <span v-if="readonly">{{ link.label }} · {{ link.value }}</span>
      <button
        v-else
        type="button"
        :title="'查看同项目关联此' + link.label + '的记录 · ' + link.value"
        @click="$emit('select', link.query, link.value)"
      >
        <small>{{ link.label }}</small><span class="truncate">{{
          link.value
        }}</span>
      </button>
    </template>
    <small
      v-if="links.length > visible.length"
      :title="
        links
          .slice(3)
          .map((x) => x.value)
          .join('、')
      "
      >+{{ links.length - visible.length }}</small
    >
  </div>
</template>
<style scoped>
.asset-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--xs) var(--sm);
  margin-top: var(--xs);
  color: var(--muted);
  font-size: var(--caption);
  overflow-wrap: anywhere;
}
.asset-links button {
  max-width: 100%;
  padding: var(--xs) var(--sm);
  gap: var(--xs);
  color: var(--accent);
  border-radius: var(--small-radius);
  background: var(--soft);
}
.asset-links small {
  font-size: inherit;
}
.asset-links button:hover {
  background: var(--tint);
  text-decoration: underline;
}
.brief button {
  padding: 0;
  background: transparent;
  max-width: min(100%, 200px);
}
</style>
