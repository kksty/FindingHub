<script setup lang="ts">
import { computed, ref } from "vue";
import { ElMessage } from "element-plus";
import { UserPlus, KeyRound, ShieldCheck, UsersRound } from "lucide-vue-next";
const prompt = window.prompt.bind(window);
const props = defineProps<{
  me: any;
  project: any;
  users: any[];
  tokens: any[];
  control: Function;
  settings: Function;
  logout: Function;
}>();
const tab = ref(
  props.project.id ? "members" : props.me.admin ? "accounts" : "access",
);
const lead = computed(() => props.project.members?.[props.me.user] === "lead");
const roles: any = {
  lead: "负责人",
  contributor: "贡献者",
  reader: "只读成员",
};
const form = ref<any>(),
  member = ref(""),
  role = ref("contributor"),
  days = ref(30),
  scope = ref("write"),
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
function toggle(u: any) {
  if (!u.disabled && !confirm("停用账号将撤销其全部令牌，是否继续？")) return;
  return props.control(u.disabled ? "enable" : "disable", { user: u.id });
}
</script>
<template>
  <article class="team">
    <el-tabs v-model="tab">
      <el-tab-pane v-if="project.id" name="members" label="项目成员">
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
            <el-select v-model="role"
              ><el-option
                v-for="(label, k) in roles"
                :label="label"
                :value="k" /></el-select
            ><el-button type="primary" @click="grant(member, role)"
              >添加成员</el-button
            ></template
          >
        </div>
        <div v-for="(r, user) in project.members" class="person">
          <span class="avatar">{{ String(user)[0].toUpperCase() }}</span
          ><b>{{ user }} {{ user === me.user ? "（我）" : "" }}</b
          ><template v-if="lead && user !== me.user"
            ><el-select :model-value="r" @change="(v) => grant(String(user), v)"
              ><el-option
                v-for="(label, k) in roles"
                :label="label"
                :value="k" /></el-select
            ><el-button
              link
              type="danger"
              @click="grant(String(user), 'remove')"
              >移除</el-button
            ></template
          ><span v-else>{{ roles[r] }}</span>
        </div>
        <div v-if="lead" class="bar">
          <el-button
            @click="
              settings('update_project', {
                timezone: prompt('项目时区', project.timezone),
              })
            "
            >时区 · {{ project.timezone }}</el-button
          ><el-button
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
      <el-tab-pane v-if="me.admin" label="用户管理" name="accounts">
        <div class="bar">
          <ShieldCheck />
          <h3>平台账号</h3>
          <el-button type="primary" @click="passwordDialog('create_user')"
            ><UserPlus :size="16" />　新建用户</el-button
          >
        </div>
        <div v-for="u in users" class="person">
          <span class="avatar">{{ u.name[0].toUpperCase() }}</span
          ><b>{{ u.name }}</b
          ><span>{{ u.admin ? "管理员" : u.disabled ? "已停用" : "正常" }}</span
          ><template v-if="!u.admin"
            ><el-button link @click="passwordDialog('reset_password', u.id)"
              >重置密码</el-button
            ><el-button link @click="toggle(u)">{{
              u.disabled ? "启用" : "停用"
            }}</el-button></template
          >
        </div>
      </el-tab-pane>
      <el-tab-pane name="access" label="账号与令牌">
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
        <div class="bar">
          <el-select v-model="scope"
            ><el-option label="MCP 读写" value="write" /><el-option
              label="MCP 只读"
              value="read" /><el-option label="Web" value="web" /></el-select
          ><el-input-number v-model="days" :min="1" :max="365" />天<el-button
            @click="control('issue', { scope, days })"
            >签发令牌</el-button
          >
        </div>
        <div v-for="t in tokens" class="person">
          <b>{{ t.scope }} · {{ t.id.slice(0, 8) }}</b
          >到期 {{ t.expires.slice(0, 10)
          }}<el-button
            :disabled="!!t.revoked"
            @click="control('revoke', { id: t.id })"
            >{{ t.revoked ? "已撤销" : "撤销" }}</el-button
          >
        </div>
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
          ? "创建后在项目成员中分配权限。"
          : "更改密码将撤销该账号的所有会话和令牌。"
      }}</small
      ><el-button type="primary" :loading="saving" native-type="submit"
        >保存账号</el-button
      >
    </form>
  </el-dialog>
</template>
