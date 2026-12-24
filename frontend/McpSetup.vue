<script setup lang="ts">
import { computed, ref, onBeforeUnmount } from "vue";
import { Cable, FileCog, Download, Copy, Terminal } from "@lucide/vue";
const props = defineProps<{ me: any }>();
const client = ref("DSH"),
  password = ref(""),
  busy = ref(false),
  message = ref(""),
  error = ref("");
const endpoint = location.origin + "/mcp";
const filename = computed(() =>
  client.value === "DSH"
    ? "cordis.patch.yml"
    : client.value === "Codex"
      ? "config.toml"
      : "findinghub.mcp.json",
);
const canCopy = !!navigator.clipboard?.writeText;
const canSave = typeof (window as any).showSaveFilePicker === "function";
const ready = ref(false);
let config = "",
  disposed = false;
function reset() {
  config = "";
  ready.value = false;
  message.value = "";
  error.value = "";
}
onBeforeUnmount(() => {
  disposed = true;
  reset();
  password.value = "";
});
function format(auth: string) {
  const headers = { "X-Client": client.value, Authorization: auth };
  const url = JSON.stringify(endpoint);
  if (client.value === "DSH")
    return [
      "- insert:",
      "    - id: mcp-findinghub",
      "      name: '@deepseek-ai/dsh-mcp-client'",
      "      config:",
      "        serverName: findinghub",
      "        transport: streamable-http",
      "        url: " + url,
      "        headers:",
      "          X-Client: DSH",
      "          Authorization: " + JSON.stringify(auth),
      "",
    ].join("\n");
  if (client.value === "Codex")
    return (
      "[mcp_servers.findinghub]\nurl = " +
      url +
      '\nhttp_headers = { "X-Client" = "Codex", "Authorization" = ' +
      JSON.stringify(auth) +
      " }\n"
    );
  return (
    JSON.stringify(
      { mcpServers: { findinghub: { type: "http", url: endpoint, headers } } },
      null,
      2,
    ) + "\n"
  );
}
async function generate() {
  reset();
  if (!password.value || busy.value) return;
  busy.value = true;
  const user = props.me.user;
  try {
    const bytes = new TextEncoder().encode(user + ":" + password.value);
    password.value = "";
    const auth = "Basic " + btoa(String.fromCharCode(...bytes));
    const res = await fetch("/api/v1/findings/get_context", {
      method: "POST",
      redirect: "error",
      credentials: "omit",
      headers: {
        "Content-Type": "application/json",
        "X-Client": "web-mcp-setup",
        Authorization: auth,
      },
      body: "{}",
    });
    if (res.status === 429) {
      error.value = "验证过于频繁，请稍后再试";
      return;
    }
    if (!res.ok || (await res.json()).user !== user) {
      error.value = "账号验证失败，请检查平台密码";
      return;
    }
    if (disposed) return;
    config = format(auth);
    ready.value = true;
    message.value = "账号验证通过，配置已生成。请选择保存方式。";
  } catch {
    error.value = "连接失败，请检查平台服务。";
  } finally {
    busy.value = false;
  }
}
function download() {
  const a = document.createElement("a");
  const url = URL.createObjectURL(
    new Blob([config], { type: "text/plain;charset=utf-8" }),
  );
  a.href = url;
  a.download =
    client.value === "DSH"
      ? "findinghub.cordis.yml"
      : client.value === "Codex"
        ? "findinghub.toml"
        : filename.value;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
async function save() {
  error.value = "";
  busy.value = true;
  try {
    const handle = await (window as any).showSaveFilePicker({
      suggestedName: filename.value,
    });
    if (disposed) return;
    const original = await handle.getFile();
    if (original.size > 1024 * 1024) {
      error.value = "已停止保存，请选择客户端配置文件。";
      return;
    }
    const old = await original.text();
    const start = "# FindingHub MCP begin",
      end = "# FindingHub MCP end";
    const block = start + "\n" + config + end + "\n";
    let output = client.value === "Claude Code" ? config : block;
    if (old.trim()) {
      const from = old.indexOf(start),
        to = old.indexOf(end);
      if (
        handle.name !== filename.value ||
        client.value === "Claude Code" ||
        from < 0 ||
        to < from ||
        from !== old.lastIndexOf(start) ||
        to !== old.lastIndexOf(end)
      ) {
        error.value =
          "文件已有其他配置，已保留原内容。请复制配置，手动合并，或保存为新文件。";
        return;
      }
      if (!confirm("更新该文件中的 FindingHub 连接？")) return;
      output =
        old.slice(0, from) + block.trimEnd() + old.slice(to + end.length);
    }
    if (disposed) return;
    const writer = await handle.createWritable();
    await writer.write(output);
    await writer.close();
    message.value =
      "已保存 " +
      handle.name +
      "。放在客户端指定位置后重启客户端，在新会话中验证连接。";
  } catch (e: any) {
    if (e.name !== "AbortError") error.value = "保存失败，请改用下载或复制。";
  } finally {
    busy.value = false;
  }
}
async function copy() {
  try {
    await navigator.clipboard.writeText(config);
    message.value = "已复制含凭据的配置，请只粘贴到自己的本地配置文件。";
    error.value = "";
  } catch {
    error.value = "浏览器未允许复制，请保存文件。";
  }
}
</script>
<template>
  <div class="setup stack">
    <h3><Cable />通过 MCP 连接个人 Agent</h3>
    <el-alert
      type="warning"
      :closable="false"
      title="全局 MCP 会在其他工作区显示工具。仅在报告项目使用 Hub 时请选项目级 Skill。"
    />
    <p>
      当前账号 <b>{{ me.user }}</b>　·　<code>{{ endpoint }}</code>
    </p>
    <div class="bar">
      <el-select
        v-model="client"
        aria-label="MCP 客户端"
        @change="reset"
        :disabled="busy"
        ><el-option
          v-for="c in ['DSH', 'Codex', 'Claude Code']"
          :key="c"
          :label="c"
          :value="c"
      /></el-select>
      <el-input
        type="password"
        v-model="password"
        placeholder="再次输入平台密码"
        autocomplete="off"
        :disabled="busy"
        @input="reset"
        @keyup.enter="generate"
      />
      <el-button
        type="primary"
        :loading="busy"
        :disabled="!password"
        :icon="FileCog"
        @click="generate"
        >一键生成 MCP 配置</el-button
      >
    </div>
    <el-alert
      type="warning"
      :closable="false"
      title="配置含可还原的账号密码。仅保存在自己的设备上，勿发到聊天、共享目录或代码仓库。建议使用普通账号。"
    />
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <el-alert
      v-if="message"
      type="success"
      :title="message"
      :closable="false"
    />
    <div v-if="ready" class="bar">
      <el-button v-if="canSave" type="primary" :disabled="busy" @click="save"
        >保存到客户端目录</el-button
      >
      <el-button @click="download" :icon="Download" :disabled="busy"
        >下载配置文件</el-button
      >
      <el-button v-if="canCopy" @click="copy" :icon="Copy" :disabled="busy"
        >复制配置</el-button
      >
      <el-button link @click="reset" :disabled="busy">清除本页配置</el-button>
    </div>
    <h3><Terminal />{{ client }} · 首次配置</h3>
    <template v-if="client === 'DSH'">
      <p>
        在运行 DSH 的电脑上，<span v-if="canSave"
          >可直接保存到客户端目录，也可</span
        >下载配置文件并改名为 <code>cordis.patch.yml</code>，放到
        <code>%USERPROFILE%\.dsh</code>（macOS / Linux 为
        <code>~/.dsh</code>）。自定义了 DSH_HOME 时使用该目录。
      </p>
      <p>
        已有其他配置时，把新内容合并进原 YAML 列表，避免重复添加
        findinghub。只想临时试用，可在下载目录运行
        <code>dsh web --patch ./findinghub.cordis.yml</code>。
      </p>
    </template>
    <p v-else-if="client === 'Codex'">
      将配置合并到 <code>~/.codex/config.toml</code>，已有 findinghub
      时替换对应配置节，保留其他设置。
    </p>
    <p v-else>
      下载后放到个人私有目录。启动时使用
      <code>claude --mcp-config ./findinghub.mcp.json</code>，或将其中的
      findinghub 合并到已有 MCP 配置。
    </p>
    <p>
      保存后重启客户端。首次可问「检查 FindingHub
      连接，告诉我当前账号和默认项目」。客户端持续加载配置时，新会话不用重复接入提示词。修改密码后请重新生成。
    </p>
    <small
      >端点来自当前网页地址。若客户端运行在其他机器上，请用该机器能访问的地址打开平台。</small
    >
  </div>
</template>
<style scoped>
.setup {
  grid-template-columns: minmax(0, 1fr);
  max-width: 920px;
}
.setup h3 {
  display: flex;
  gap: var(--sm);
  align-items: center;
}
.setup h3:not(:first-child) {
  border-top: 1px solid var(--line);
  margin-top: var(--sm);
  padding-top: var(--xl);
}
.setup h3 svg {
  width: 18px;
  height: 18px;
  color: var(--accent);
}
.setup .bar .el-input {
  flex: 1 1 180px;
}
@container (max-width:550px) {
  .setup .bar > * {
    flex: 1 1 100% !important;
  }
}
.setup p {
  font-size: var(--text);
  color: var(--body);
  margin: 0;
  line-height: 1.8;
  overflow-wrap: anywhere;
}
.setup .bar {
  margin: 0;
}
.setup code {
  background: var(--subtle);
  color: var(--body);
  padding: 2px var(--xs);
  border-radius: var(--small-radius);
  overflow-wrap: anywhere;
}
</style>
