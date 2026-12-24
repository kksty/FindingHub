<script setup lang="ts">
import { ref } from "vue";
import { ElMessage } from "element-plus";
const props = defineProps<{ me: any; control: Function }>();
const revoking = ref(false);
async function revokeSkills() {
  if (
    !window.confirm(
      "撤销当前账号在所有设备上的长期 Skill 登录？所有报告工作区都需重新登录，网页会话不受影响。",
    )
  )
    return;
  revoking.value = true;
  try {
    await props.control("revoke_skills", {});
    ElMessage.success("已撤销当前账号的全部长期 Skill 登录");
  } finally {
    revoking.value = false;
  }
}
const busy = ref(false),
  error = ref(""),
  done = ref(false);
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
      <el-button type="primary" :loading="busy" @click="download"
        >下载项目级 Skill</el-button
      ><small>DSH / Codex · Python 3.10+ · 无需 MCP</small>
    </div>
    <el-alert v-if="error" type="error" :title="error" />
    <el-alert
      v-if="done"
      type="success"
      title="已生成安装包，请将 .agents 目录解压到报告工作区根目录。"
    />
    <el-alert type="info" :closable="false" title="登录一次，长期有效">
      新会话可直接使用。请在本机终端输入密码，无需把密码发给
      Agent。旧版升级后需重新登录一次。
    </el-alert>
    <h3>首次安装</h3>
    <ol>
      <li>
        将安装包解压到报告项目根目录，例如
        <code>D:\报告</code>。解压后应能找到这个文件。
        <pre>D:\报告\.agents\skills\findinghub\SKILL.md</pre>
      </li>
      <li>
        在报告目录打开终端，运行以下命令。核对平台地址和账号后，在终端输入密码。
        <pre>python .agents/skills/findinghub/scripts/hub.py login</pre>
      </li>
      <li>
        在 DSH 打开报告工作区，新建会话。升级旧版时覆盖
        <code>.agents/skills/findinghub</code> 后新建会话。
      </li>
    </ol>
    <h3>新会话第一句话</h3>
    <p>
      输入
      <code>Hub 帮助</code> 查看工作流和对话示例，无需登录。也可以直接说任务。
    </p>
    <ul>
      <li>先看看　「列出我能访问的 Hub 项目，先别改动。」</li>
      <li>开始写　「从 Hub 商城领取 5 条，用我的模板写报告，写完登记。」</li>
      <li>接着写　「继续写我在 Hub 商城领了还没写的条目，别再领新的。」</li>
    </ul>
    <h3>管理长期登录</h3>
    <p>
      本机保存专用凭据，改密、停用账号或撤销后失效。只退出当前工作区，请在该目录运行
    </p>
    <pre>python .agents/skills/findinghub/scripts/hub.py logout</pre>
    <div class="bar">
      <el-button type="danger" plain :loading="revoking" @click="revokeSkills"
        >撤销全部 Skill 登录</el-button
      >
      <small>适用于设备丢失或更换电脑。仅影响当前账号的长期 Skill 凭据。</small>
    </div>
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
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
  padding: var(--sm) 0 var(--xl);
  line-height: 1.7;
}
.skill p,
.skill ul,
.skill ol,
.skill .bar {
  margin: 0;
}
.skill ul,
.skill ol {
  padding-left: var(--xl);
}
.skill li + li {
  margin-top: var(--md);
}
.skill code,
.skill pre {
  font:
    13px/1.6 Consolas,
    "Microsoft YaHei",
    monospace;
  color: var(--body);
  background: var(--subtle);
  overflow-wrap: anywhere;
}
.skill pre {
  margin: var(--sm) 0 0;
  padding: var(--md) var(--lg);
  border-radius: var(--radius);
  white-space: pre-wrap;
  user-select: all;
}
.skill small {
  font-size: var(--label);
}
</style>
