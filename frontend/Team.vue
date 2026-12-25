<script setup lang="ts">
import ProjectZone from "./ProjectZone.vue";
import { computed, ref, watch } from "vue";
import SkillSetup from "./SkillSetup.vue";
import McpSetup from "./McpSetup.vue";
import BackupSettings from "./BackupSettings.vue";
import { ElMessage } from "element-plus";
import {
  UserPlus,
  KeyRound,
  ShieldCheck,
  UsersRound,
  Globe2,
  Package,
  Cable,
  Archive,
  RotateCcw,
  FileSliders,
  Search,
  CircleUserRound,
  TriangleAlert,
} from "@lucide/vue";
const props = defineProps<{
  me: any;
  platform: boolean;
  platformTab: string;
  project: any;
  users: any[];

  control: Function;
  api: Function;
  settings: Function;
  logout: Function;
}>();
const plainHttp = location.protocol === "http:" && !window.isSecureContext;
const mode = ref("skill");
const projectTab = ref("members");
const query = ref("");
const accounts = computed(() =>
  props.users.filter((u) =>
    [u.id, u.name].some((v) =>
      v.toLowerCase().includes(query.value.trim().toLowerCase()),
    ),
  ),
);
const convention = ref("");
watch(
  () => props.project.convention,
  (value) => (convention.value = value || ""),
  { immediate: true },
);
async function saveConvention() {
  await props.settings("update_project", { convention: convention.value });
  ElMessage.success("字段约定已更新");
}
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
  <article
    class="team"
    :id="platform ? 'settings-panel' : undefined"
    :role="platform ? 'tabpanel' : undefined"
    :aria-labelledby="platform ? 'setting-' + platformTab : undefined"
  >
    <template v-if="platform && platformTab === 'agent'">
      <div class="connection-mode" role="group" aria-label="接入方式">
        <button :aria-pressed="mode === 'skill'" @click="mode = 'skill'">
          <Package :size="16" />项目级 Skill <small>推荐</small>
        </button>
        <button :aria-pressed="mode === 'mcp'" @click="mode = 'mcp'">
          <Cable :size="16" />MCP 配置
        </button>
      </div>
      <p v-if="plainHttp" class="transport-note">
        <TriangleAlert :size="16" />当前使用
        HTTP，账号和资料会以未加密方式传输。请在可信网络中使用，建议启用 HTTPS。
      </p>
      <SkillSetup v-if="mode === 'skill'" :me="me" :control="control" />
      <McpSetup v-else :me="me" />
    </template>
    <el-tabs v-if="!platform && project.id" v-model="projectTab">
      <el-tab-pane name="members">
        <template #label><UsersRound :size="17" />项目成员</template>
        <div class="bar settings-title">
          <h3>
            {{ project.name }}
            <small>{{ Object.keys(project.members).length }} 位成员</small>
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
            <el-button
              type="primary"
              :icon="UserPlus"
              :disabled="!member"
              @click="grant(member, 'member')"
              >添加成员</el-button
            ></template
          >
        </div>
        <div class="people-head members">
          <span>成员账号</span><span>项目角色</span
          ><span>{{ lead ? "操作" : "" }}</span>
        </div>
        <div
          v-for="(_, user) in project.members"
          :key="user"
          class="person members"
        >
          <div class="identity">
            <span class="avatar">{{ String(user)[0].toUpperCase() }}</span><b>{{
              user
            }}</b
            ><small v-if="user === me.user">我</small>
          </div>
          <span>{{ user === "admin" ? "管理员" : "成员" }}</span>
          <div class="row-actions" v-if="lead">
            <template v-if="user !== me.user && user !== 'admin'"
              ><el-button
                link
                type="danger"
                @click="grant(String(user), 'remove')"
                >移除</el-button
              ></template
            ><small v-else>—</small>
          </div>
        </div>
      </el-tab-pane>
      <el-tab-pane name="zone">
        <template #label><Globe2 :size="17" />项目时区</template>
        <h3>项目时区</h3>
        <p>
          项目内的日期显示、通报时间录入、登记时间筛选和每日趋势均使用此时区。修改时区不会改变原始登记时间。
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
      <el-tab-pane name="general">
        <template #label><FileSliders :size="17" />项目管理</template>
        <h3>字段约定</h3>
        <p>为团队和 Agent 说明本项目的字段命名与填写规则。</p>
        <el-input
          v-model="convention"
          class="convention"
          type="textarea"
          aria-label="字段约定"
          :rows="5"
          :readonly="!lead || !!project.archived"
          placeholder="尚未设置字段约定"
        />
        <el-button
          v-if="lead && !project.archived"
          type="primary"
          :disabled="convention === (project.convention || '')"
          @click="saveConvention"
          >保存约定</el-button
        >
        <div v-if="lead" class="project-state">
          <div>
            <h3>项目状态</h3>
            <p>
              {{
                project.archived
                  ? "已归档，恢复后可继续协作。"
                  : "归档后保留已有资料，项目进入只读状态。"
              }}
            </p>
          </div>
          <el-button
            :icon="project.archived ? RotateCcw : Archive"
            :type="project.archived ? 'primary' : 'danger'"
            plain
            @click="
              settings(project.archived ? 'restore_project' : 'archive_project')
            "
            >{{ project.archived ? "恢复" : "归档项目" }}</el-button
          >
        </div>
      </el-tab-pane>
    </el-tabs>
    <template v-if="platform && me.admin && platformTab === 'accounts'">
      <div class="bar settings-title">
        <h3>
          平台账号 <small>{{ accounts.length }} / {{ users.length }}</small>
        </h3>
        <el-input
          v-model="query"
          clearable
          :prefix-icon="Search"
          placeholder="搜索账号或名称"
        />
        <el-button type="primary" @click="passwordDialog('create_user')"
          ><UserPlus :size="16" />新建用户</el-button
        >
      </div>
      <div class="people-head accounts">
        <span>账号</span><span>平台角色</span><span>状态</span><span>操作</span>
      </div>
      <el-empty v-if="!accounts.length" description="没有匹配的账号" />
      <div v-for="u in accounts" :key="u.id" class="person accounts">
        <div class="identity">
          <span class="avatar">{{ u.name[0].toUpperCase() }}</span><b>{{
            u.name
          }}</b
          ><small v-if="u.id === me.user">我</small>
        </div>
        <span>{{ u.admin ? "管理员" : "成员" }}</span>
        <span class="account-status" :class="{ off: u.disabled }">{{
          u.disabled ? "已停用" : "正常"
        }}</span>
        <div class="row-actions">
          <el-button
            v-if="me.user === 'admin' && u.id !== 'admin'"
            link
            @click="changeAdmin(u)"
            >{{ u.admin ? "撤销管理员" : "设为管理员" }}</el-button><template
            v-if="
              u.id !== 'admin' &&
              u.id !== me.user &&
              (!u.admin || me.user === 'admin')
            "
            ><el-button link @click="passwordDialog('reset_password', u.id)"
              >重置密码</el-button
            ><el-button
              link
              :type="u.disabled ? 'primary' : 'danger'"
              @click="toggle(u)"
              >{{ u.disabled ? "启用" : "停用" }}</el-button
            ></template
          ><small v-if="u.id === 'admin' || u.id === me.user">—</small>
        </div>
      </div>
    </template>
    <BackupSettings
      v-if="platform && me.admin && platformTab === 'backup'"
      :api="api"
    />
    <template v-if="platform && platformTab === 'access'">
      <div class="identity profile">
        <span class="avatar">{{ me.name[0].toUpperCase() }}</span>
        <div>
          <h3>{{ me.name }}</h3>
          <small>{{ me.admin ? "平台管理员" : "团队成员" }}</small>
        </div>
      </div>
      <div class="profile-row">
        <CircleUserRound />登录账号<b>{{ me.user }}</b>
      </div>
      <div class="profile-row">
        <ShieldCheck />单文件上限<b>{{ me.max_bytes / 1000000 }} MB</b>
      </div>
      <div class="profile-row">
        <KeyRound />登录密码
        <el-button
          v-if="me.user !== 'admin'"
          @click="passwordDialog('change_password', me.user)"
          >修改密码</el-button
        >
        <small v-else>通过服务器 .env 配置</small>
      </div>
    </template>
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
.team {
  container-type: inline-size;
  padding: clamp(16px, 2vw, 28px);
}
.team :deep(.el-tabs__item) {
  gap: var(--sm);
  font-size: 15px;
  height: 46px;
}
.team :deep(.el-tabs__header) {
  margin: 0 0 var(--xl);
}
.team :deep(.el-tabs__nav-wrap::after) {
  height: 1px;
}
.team :deep(.el-tab-pane > p) {
  margin: var(--sm) 0 var(--lg);
  font-size: var(--text);
}
.team :deep(.el-button:not(.is-link)) {
  min-height: 36px;
}
.team :deep(.el-input__wrapper),
.team :deep(.el-select__wrapper) {
  min-height: 36px;
}
.team :deep(.el-button.is-link) {
  font-size: var(--label);
}
.connection-mode {
  display: inline-flex;
  max-width: 100%;
  gap: var(--xs);
  padding: var(--xs);
  border-radius: 10px;
  background: #edf1f7;
  margin-bottom: var(--xl);
}
.connection-mode button {
  padding: 7px 16px;
  border-radius: 7px;
  font-weight: 550;
  color: var(--muted);
}
.connection-mode button[aria-pressed="true"] {
  background: white;
  box-shadow: 0 1px 4px #18243724;
  color: var(--accent);
}
.connection-mode small,
.identity small,
.settings-title small {
  background: var(--tint);
  color: var(--accent);
  font-size: var(--caption);
  padding: 1px 6px;
  border-radius: 5px;
  font-weight: 500;
  white-space: nowrap;
}
.settings-title.bar {
  margin: 0 0 20px;
}
.settings-title h3 {
  overflow-wrap: anywhere;
}
.settings-title .el-select,
.settings-title .el-input {
  width: 228px;
}
.people-head,
.team .person {
  display: grid;
  padding: 14px var(--lg);
  gap: var(--md);
  align-items: center;
}
.accounts {
  grid-template-columns: minmax(135px, 1fr) 16% 14% minmax(235px, 30%);
}
.members {
  grid-template-columns: minmax(0, 1fr) 25% 18%;
}
.people-head {
  background: var(--subtle);
  color: var(--muted);
  border-radius: var(--radius);
  font-size: var(--label);
  font-weight: 600;
  padding-block: 10px;
}
.people-head span:last-child {
  text-align: right;
}
.team .person:last-child {
  border-bottom: none;
}
.team .person:hover {
  background: var(--subtle);
}
.identity,
.row-actions,
.profile-row,
.project-state {
  display: flex;
  gap: var(--md);
  align-items: center;
  min-width: 0;
}
.identity b {
  margin: 0;
  min-width: 0;
  overflow-wrap: anywhere;
  font-weight: 600;
}
.row-actions {
  justify-content: flex-end;
  flex-wrap: wrap;
}
.account-status {
  font-size: var(--label);
  color: var(--success);
}
.account-status.off {
  color: var(--muted);
}
.account-status::before {
  content: "";
  display: inline-block;
  width: 7px;
  height: 7px;
  background: currentColor;
  border-radius: 50%;
  margin-right: 7px;
  vertical-align: 2px;
}
.project-state {
  border-top: 1px solid var(--line);
  margin-top: 28px;
  padding-top: var(--xl);
  justify-content: space-between;
  flex-wrap: wrap;
}
.project-state p {
  margin-top: var(--xs);
}
.convention {
  display: block;
  max-width: 720px;
}
.profile {
  padding-bottom: var(--lg);
  overflow-wrap: anywhere;
}
.profile .avatar {
  width: 48px;
  height: 48px;
  font-size: 21px;
}
.profile-row {
  max-width: 720px;
  border-top: 1px solid var(--line);
  padding: var(--lg) 0;
}
.profile-row > :last-child {
  margin-left: auto;
  overflow-wrap: anywhere;
  max-width: 57%;
}
.profile-row svg {
  width: 18px;
  color: var(--muted);
}
@container (max-width:670px) {
  .people-head {
    display: none;
  }
  .settings-title h3 {
    flex-basis: 100%;
  }
  .settings-title .el-select,
  .settings-title .el-input {
    flex: 1;
    min-width: 0;
  }
  .team .person {
    padding: var(--md) 0;
    gap: var(--sm);
    grid-template-columns: minmax(0, 1fr) auto auto;
    font-size: var(--label);
  }
  .accounts .row-actions {
    grid-column: 1/-1;
    justify-content: flex-start;
    margin-left: 40px;
  }
  .accounts .row-actions:not(:has(button)) {
    display: none;
  }
  .members .row-actions small {
    display: none;
  }
  .members .row-actions {
    min-width: 34px;
  }
  .row-actions :deep(.el-button) {
    min-height: 32px;
  }
  .identity {
    gap: var(--sm);
  }
  .connection-mode button {
    padding: 7px 9px;
    font-size: var(--label);
    gap: var(--xs);
  }
  .team :deep(.el-tabs__item) {
    font-size: var(--label);
    padding-inline: 10px;
    gap: 4px;
  }
}
@container (max-width:330px) {
  .connection-mode button svg,
  .team :deep(.el-tabs__item svg) {
    display: none;
  }
  .connection-mode button {
    padding: 7px;
  }
}
.transport-note {
  display: flex;
  gap: var(--sm);
  align-items: baseline;
  padding: var(--md);
  background: var(--warn-bg);
  border-radius: var(--radius);
  font-size: var(--label);
  color: var(--warn);
  line-height: 1.6;
  margin: 0 0 var(--lg);
}
</style>
