<script setup lang="ts">
import ProjectZone from "./ProjectZone.vue";
import { computed, ref, watch } from "vue";
import SkillSetup from "./SkillSetup.vue";
import McpSetup from "./McpSetup.vue";
import BackupSettings from "./BackupSettings.vue";
import { ElMessage } from "element-plus";
import { UserPlus, KeyRound, ShieldCheck, UsersRound } from "@lucide/vue";
const prompt = window.prompt.bind(window);
const props = defineProps<{
  me: any;
  platform: boolean;
  project: any;
  users: any[];

  control: Function;
  api: Function;
  settings: Function;
  logout: Function;
}>();
const plainHttp = location.protocol === "http:" && !window.isSecureContext;
const mode = ref("skill");
const platformTab = defineModel<string>("platformTab", { required: true });
const projectTab = ref("members");
const tab = computed({
  get: () => (props.platform ? platformTab.value : projectTab.value),
  set: (value) => {
    if (props.platform) platformTab.value = value;
    else projectTab.value = value;
  },
});
const zone = ref(props.project.timezone);
watch(
  () => props.project.timezone,
  (value) => {
    zone.value = value;
  },
);
async function saveZone() {
  await props.settings("update_project", { timezone: zone.value });
  ElMessage.success("项目时区已更新");
}
const lead = computed(() => props.me.admin);
const form = ref<any>(),
  member = ref(""),
  saving = ref(false);
function passwordDialog(op: string, user = "") {
  form.value = { op, user, password: "", current_password: "" };
}
async function submit() {
  const { op, user, password, current_password } = form.value;
  if (!user.trim() || password.length < 8)
    return ElMessage.warning("请填写账号和至少 8 位密码");
  saving.value = true;
  try {
    await props.control(op, { user: user.trim(), password, current_password });
    form.value = null;
    if (op === "change_password") return props.logout();
    ElMessage.success("账号已更新");
  } finally {
    saving.value = false;
  }
}
async function grant(user: string, role: string) {
  if (!user) return;
  if (role === "remove" && !confirm("确认移除 " + user + " 的项目权限？"))
    return;
  await props.control("member", {
    project_id: props.project.id,
    user,
    role,
    expected_version: props.project.version,
  });
  member.value = "";
}
async function changeAdmin(u: any) {
  const action = u.admin ? "撤销管理员权限" : "授予管理员权限";
  if (
    !confirm(
      "为 " +
        u.name +
        " " +
        action +
        "？管理员可访问全部项目并管理普通账号和备份，变更后该用户需要重新登录。",
    )
  )
    return;
  await props.control(u.admin ? "revoke_admin" : "grant_admin", { user: u.id });
  ElMessage.success("权限已更新");
}
function toggle(u: any) {
  if (!u.disabled && !confirm("停用账号将结束其全部会话，是否继续？")) return;
  return props.control(u.disabled ? "enable" : "disable", { user: u.id });
}
</script>
<template>
  <article class="team">
    <el-tabs v-model="tab">
      <el-tab-pane v-if="platform" name="agent" label="Agent 接入">
        <template v-if="tab === 'agent'">
          <div class="bar">
            <el-button
              :type="mode === 'skill' ? 'primary' : 'default'"
              @click="mode = 'skill'"
              >项目级 Skill（推荐）</el-button
            >
            <el-button
              :type="mode === 'mcp' ? 'primary' : 'default'"
              @click="mode = 'mcp'"
              >MCP 配置</el-button
            >
          </div>
          <p v-if="plainHttp" class="transport-note">
            当前使用
            HTTP，账号和资料会以未加密方式传输。请在可信网络中使用，建议启用
            HTTPS。
          </p>
          <SkillSetup v-if="mode === 'skill'" :me="me" :control="control" />
          <McpSetup v-else :me="me" />
        </template>
      </el-tab-pane>

      <el-tab-pane
        v-if="!platform && project.id"
        name="members"
        label="项目成员"
      >
        <div class="bar">
          <UsersRound />
          <h3>
            {{ project.name }} ·
            {{ Object.keys(project.members).length }} 位成员
          </h3>
          <template v-if="lead">
            <el-select
              filterable
              allow-create
              default-first-option
              v-model="member"
              placeholder="输入或选择账号"
              ><el-option
                v-for="u in users.filter(
                  (x) => !x.disabled && !project.members[x.id],
                )"
                :value="u.id"
                :label="u.name"
            /></el-select>
            <el-button type="primary" @click="grant(member, 'member')"
              >添加成员</el-button
            ></template
          >
        </div>
        <div v-for="(_, user) in project.members" class="person">
          <span class="avatar">{{ String(user)[0].toUpperCase() }}</span><b
            >{{ user }} {{ user === me.user ? "（我）" : "" }}</b
          ><template v-if="lead && user !== me.user && user !== 'admin'"
            ><el-button
              link
              type="danger"
              @click="grant(String(user), 'remove')"
              >移除</el-button
            ></template
          ><span v-else>{{ user === "admin" ? "管理员" : "成员" }}</span>
        </div>
        <div v-if="lead" class="bar">
          <el-button
            @click="
              settings('update_project', {
                convention: prompt('字段约定', project.convention || ''),
              })
            "
            >字段约定</el-button
          ><el-button
            @click="
              settings(project.archived ? 'restore_project' : 'archive_project')
            "
            >{{ project.archived ? "恢复" : "归档项目" }}</el-button
          >
        </div>
      </el-tab-pane>
      <el-tab-pane v-if="!platform && project.id" name="zone" label="项目时区">
        <h3>项目时区</h3>
        <p>
          “今天、本周、本月”和每日趋势按此时区计算。修改时区不会改变原始登记时间。
        </p>
        <div class="bar">
          <ProjectZone
            v-model="zone"
            :disabled="!lead || !!project.archived"
            style="width: 320px; max-width: 100%"
          />
          <el-button
            v-if="lead"
            type="primary"
            :disabled="zone === project.timezone || !!project.archived"
            @click="saveZone"
            >保存时区</el-button
          >
        </div>
      </el-tab-pane>
      <el-tab-pane v-if="platform && me.admin" label="用户管理" name="accounts">
        <div class="bar">
          <ShieldCheck />
          <h3>平台账号</h3>
          <el-button type="primary" @click="passwordDialog('create_user')"
            ><UserPlus :size="16" />　新建用户</el-button
          >
        </div>
        <div v-for="u in users" class="person">
          <span class="avatar">{{ u.name[0].toUpperCase() }}</span><b>{{
            u.name
          }}</b
          ><span>{{ u.admin ? "管理员" : u.disabled ? "已停用" : "正常" }}</span
          ><el-button
            v-if="me.user === 'admin' && u.id !== 'admin'"
            link
            @click="changeAdmin(u)"
            >{{ u.admin ? "撤销管理员" : "设为管理员" }}</el-button
          ><template
            v-if="
              u.id !== 'admin' &&
              u.id !== me.user &&
              (!u.admin || me.user === 'admin')
            "
            ><el-button link @click="passwordDialog('reset_password', u.id)"
              >重置密码</el-button
            ><el-button link @click="toggle(u)">{{
              u.disabled ? "启用" : "停用"
            }}</el-button></template
          >
        </div>
      </el-tab-pane>
      <el-tab-pane v-if="platform && me.admin" name="backup" label="自动备份"
        ><BackupSettings v-if="tab === 'backup'" :api="api"
      /></el-tab-pane>
      <el-tab-pane v-if="platform" name="access" label="我的账号">
        <div class="bar">
          <KeyRound />
          <h3>{{ me.name }} · 访问凭证</h3>
          <el-button
            v-if="me.user !== 'admin'"
            @click="passwordDialog('change_password', me.user)"
            >修改密码</el-button
          >
        </div>
        <p>
          管理员密码通过服务器 .env 配置。单文件上限
          {{ me.max_bytes / 1000000 }} MB。
        </p>
      </el-tab-pane>
    </el-tabs>
  </article>
  <el-dialog
    :model-value="!!form"
    width="min(440px,92vw)"
    :title="form?.op === 'create_user' ? '新建用户' : '更新密码'"
    @close="form = null"
  >
    <form v-if="form" class="stack" @submit.prevent="submit">
      <el-input
        v-model="form.user"
        placeholder="用户账号"
        :disabled="form.op !== 'create_user'"
      /><el-input
        v-if="form.op === 'change_password'"
        type="password"
        v-model="form.current_password"
        placeholder="当前密码"
      /><el-input
        v-model="form.password"
        type="password"
        autocomplete="new-password"
        show-password
        placeholder="新密码，至少 8 位"
      /><small>{{
        form.op === "create_user"
          ? "创建后进入「项目设置 → 项目成员」分配权限。"
          : "更改密码将撤销该账号的所有会话。"
      }}</small
      ><el-button type="primary" :loading="saving" native-type="submit"
        >保存账号</el-button
      >
    </form>
  </el-dialog>
</template>

<style scoped>
.transport-note {
  font-size: var(--label);
  color: var(--warn);
  line-height: 1.6;
  margin: 0 0 var(--sm);
}
</style>
