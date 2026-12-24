<script setup lang="ts">
import { ref } from "vue";
defineProps<{ me: any }>();
const busy = ref(false),
  error = ref(""),
  done = ref(false);
const local =
  window.isSecureContext &&
  (location.protocol === "https:" ||
    ["127.0.0.1", "localhost", "[::1]"].includes(location.hostname));
async function download() {
  busy.value = true;
  error.value = "";
  done.value = false;
  try {
    const r = await fetch("/api/v1/skill/download", {
      method: "POST",
      headers: { "X-Client": "web" },
      redirect: "error",
    });
    if (!r.ok || !r.headers.get("content-type")?.includes("application/zip"))
      throw Error();
    const link = document.createElement("a");
    const url = URL.createObjectURL(await r.blob());
    link.href = url;
    link.download = "findinghub-skill.zip";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    done.value = true;
  } catch {
    error.value = "下载失败，请检查平台连接和登录状态。";
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="skill stack">
    <h3>只在报告工作区使用 Hub</h3>
    <p>
      登录账号 <b>{{ me.user }}</b> · 可切换该账号有权限的所有 Hub
      项目。网页当前选中的项目不会限制这份 Skill。
    </p>
    <div class="bar">
      <el-button
        type="primary"
        :disabled="!local"
        :loading="busy"
        @click="download"
        >下载项目级 Skill</el-button
      ><small>DSH / Codex · Python 3.10+ · 无需 MCP</small>
    </div>
    <el-alert
      v-if="!local"
      type="warning"
      title="请通过 HTTPS 或本机地址打开平台。"
    />
    <el-alert v-if="error" type="error" :title="error" />
    <el-alert
      v-if="done"
      type="success"
      title="已生成安装包，请将 .agents 目录解压到报告工作区根目录。"
    />
    <h3>首次安装</h3>
    <ol>
      <li>
        将安装包直接解压到报告项目根目录，例如 <code>D:\报告</code>。检查存在
        <code>D:\报告\.agents\skills\findinghub\SKILL.md</code
        >。代码项目保持原样。
      </li>
      <li>
        在报告目录打开终端，执行下方命令，核对平台地址后自行输入平台密码。压缩包内只含地址、账号和工具文件。
        <pre>python .agents/skills/findinghub/scripts/hub.py login</pre>
      </li>
      <li>
        在 DSH 打开报告工作区，新建会话。升级旧版时覆盖
        <code>.agents/skills/findinghub</code> 后新建会话。
      </li>
    </ol>
    <h3>新会话第一句话</h3>
    <pre>Hub 帮助</pre>
    <p>
      Agent
      会介绍团队工作流，并给出可以直接照着说的例子。查看帮助无需登录。已经知道要做什么，也可以跳过帮助，直接说任务。
    </p>
    <ul>
      <li>先看看　「列出我能访问的 Hub 项目，先别改动。」</li>
      <li>开始写　「从 Hub 商城领取 5 条，用我的模板写报告，写完登记。」</li>
      <li>接着写　「继续写我在 Hub 商城领了还没写的条目，别再领新的。」</li>
    </ul>
    <p>
      Windows 使用当前用户的系统加密保存登录信息，其他系统使用 12
      小时会话。改密或失效后重新登录，运行同一命令并将 login 换成 logout
      可清除本机登录。
    </p>
    <small
      >DSH 按最近的 Git 仓库根目录发现 Skill。没有 Git
      仓库时请直接打开报告目录。代码与报告共用一个仓库时请先拆成独立工作区。已配置全局
      FindingHub MCP 的用户还需停用该连接，保留其他服务。</small
    >
  </div>
</template>
<style scoped>
.skill {
  max-width: 790px;
  padding: 8px 0 24px;
  line-height: 1.7;
}
.skill p,
.skill ol,
.skill .bar {
  margin: 0;
}
.skill ul,
.skill ol {
  padding-left: 22px;
}
.skill li + li {
  margin-top: 12px;
}
.skill code,
.skill pre {
  color: #22507c;
  background: #eef4fa;
  overflow-wrap: anywhere;
}
.skill pre {
  padding: 12px;
  border-radius: 6px;
  white-space: pre-wrap;
  user-select: all;
}
.skill small {
  font-size: 13px;
}
</style>
