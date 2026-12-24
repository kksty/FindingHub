<script setup lang="ts">
import { ref } from "vue";
import { ElMessage } from "element-plus";
import {
  Download,
  ListOrdered,
  MessageSquareText,
  KeyRound,
  ChevronDown,
} from "@lucide/vue";
const examples = [
  ["查看权限", "列出我能访问的 Hub 项目，先别改动。"],
  ["查看交接", "整理转交给我的未写项，列出交接说明。"],
  ["继续撰写", "继续写我在 Hub 商城领取的未写项，用我的报告模板。"],
];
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
  <div class="skill">
    <section class="skill-head">
      <div>
        <h3>在报告工作区使用 Hub</h3>
        <p>
          以 <b>{{ me.user }}</b> 登录，可切换该账号有权访问的所有项目。
        </p>
      </div>
      <el-button type="primary" :loading="busy" @click="download"
        ><Download :size="16" />下载项目级 Skill</el-button
      >
    </section>
    <el-alert v-if="error" type="error" :title="error" />
    <el-alert
      v-if="done"
      type="success"
      title="安装包已生成，请将 .agents 目录解压到报告工作区根目录。"
    />
    <div class="install">
      <section>
        <h3><ListOrdered />首次安装</h3>
        <ol>
          <li>
            <b>解压安装包</b>
            <p>
              将 <code>.agents</code> 解压至独立的报告目录。例如在
              <code>D:\报告</code> 中应能找到以下文件。
            </p>
            <pre>D:\报告\.agents\skills\findinghub\SKILL.md</pre>
          </li>
          <li>
            <b>在报告目录打开终端，登录 Hub</b>
            <pre>python .agents/skills/findinghub/scripts/hub.py login</pre>
            <p>
              核对平台地址和账号后，在本机终端输入密码。请勿把密码发给 Agent。
            </p>
          </li>
          <li>
            <b>打开工作区，新建会话</b>
            <p>
              用 DSH 或 Codex
              打开报告目录。首次登录后可跨会话使用。升级旧版时覆盖
              <code>.agents/skills/findinghub</code>，重新登录一次。
            </p>
          </li>
        </ol>
      </section>
      <section class="examples">
        <h3><MessageSquareText />试试这样说</h3>
        <p>输入 <code>Hub 帮助</code> 查看用法，无需登录。</p>
        <div v-for="example in examples" :key="example[0]">
          <b>{{ example[0] }}</b>
          <p>{{ example[1] }}</p>
        </div>
      </section>
    </div>
    <small
      >适用于 DSH / Codex，需 Python 3.10+，无需 MCP。DSH 从最近的 Git
      仓库根目录查找 Skill。请将报告与代码分开存放，已配置全局 FindingHub MCP
      的用户需停用该连接。</small
    >
    <details class="sessions">
      <summary><KeyRound />管理长期登录<ChevronDown /></summary>
      <p>
        改密、停用账号或撤销后，本机凭据失效。只退出当前工作区时，请在该目录运行以下命令。
      </p>
      <pre>python .agents/skills/findinghub/scripts/hub.py logout</pre>
      <div class="bar">
        <el-button type="danger" plain :loading="revoking" @click="revokeSkills"
          >撤销全部 Skill 登录</el-button
        >
        <small
          >适用于设备丢失或更换电脑。仅影响当前账号的长期 Skill 凭据。</small
        >
      </div>
    </details>
  </div>
</template>
<style scoped>
.skill {
  display: grid;
  gap: 20px;
  grid-template-columns: minmax(0, 1fr);
  overflow-wrap: anywhere;
}
.skill-head,
.skill h3,
.sessions summary {
  display: flex;
  align-items: center;
  gap: var(--sm);
}
.skill-head {
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--lg);
  padding-bottom: var(--xl);
  border-bottom: 1px solid var(--line);
}
.skill-head h3 {
  font-size: 20px;
}
.skill svg {
  width: 18px;
  height: 18px;
}
.skill h3 svg,
summary svg {
  color: var(--accent);
}
.skill p {
  margin-top: 6px;
  line-height: 1.7;
  font-size: var(--text);
  color: var(--body);
}
.install {
  display: grid;
  grid-template-columns: minmax(0, 1.8fr) minmax(270px, 1fr);
  gap: clamp(20px, 4cqw, 48px);
  align-items: start;
}
ol {
  counter-reset: step;
  list-style: none;
  padding: 0;
  margin: 18px 0 0;
}
li {
  position: relative;
  padding-left: 36px;
  counter-increment: step;
}
li + li {
  margin-top: 20px;
}
li::before {
  content: counter(step);
  position: absolute;
  left: 0;
  top: 0;
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  background: var(--tint);
  color: var(--accent);
  border-radius: 50%;
  font-weight: 650;
  font-size: var(--label);
}
li b {
  font-size: 15px;
}
.skill pre {
  margin: var(--sm) 0 0;
  border: 1px solid var(--line);
  padding: 10px 14px;
  user-select: all;
  color: var(--body);
}
.examples {
  padding: 20px;
  background: var(--soft);
  border-radius: 10px;
}
.examples code {
  color: var(--accent);
  background: white;
}
.examples div {
  margin-top: 16px;
  border-top: 1px solid #dae4f5;
  padding-top: 14px;
}
.examples b {
  color: var(--accent);
  font-size: var(--label);
}
.examples p {
  margin-top: 4px;
}
.sessions {
  border-top: 1px solid var(--line);
  padding-top: 18px;
}
.sessions summary {
  cursor: pointer;
  list-style: none;
  font-size: 15px;
  font-weight: 600;
}
.sessions summary svg:last-child {
  margin-left: auto;
  color: var(--muted);
}
.sessions[open] summary svg:last-child {
  transform: rotate(180deg);
}
.sessions p {
  margin-top: var(--md);
}
@container (max-width:760px) {
  .install {
    grid-template-columns: minmax(0, 1fr);
  }
  .skill-head h3 {
    font-size: 18px;
  }
  .skill-head {
    padding-bottom: var(--lg);
  }
}
</style>
