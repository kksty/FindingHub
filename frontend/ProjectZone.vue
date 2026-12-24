<script setup lang="ts">
import { computed } from "vue";
const zone = defineModel<string>();
const zones = computed(() =>
  Array.from(
    new Set(
      [
        "Asia/Shanghai",
        "UTC",
        zone.value,
        ...((Intl as any).supportedValuesOf?.("timeZone") ?? [
          "Asia/Hong_Kong",
          "Asia/Tokyo",
          "Asia/Singapore",
          "Europe/London",
          "America/New_York",
        ]),
      ].filter(Boolean),
    ),
  ),
);
</script>
<template>
  <el-select v-model="zone" filterable aria-label="项目时区">
    <el-option
      v-for="z in zones"
      :key="z"
      :value="z"
      :label="
        z === 'Asia/Shanghai' ? '中国标准时间 · Asia/Shanghai (UTC+8)' : z
      "
    />
  </el-select>
</template>
