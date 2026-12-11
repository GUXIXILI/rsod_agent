<template>
  <div class="permission-page">
    <!-- 页面标题 -->
    <div class="page-header">
      <h2>权限管理</h2>
    </div>

    <!-- 用户列表 -->
    <el-table
      :data="userList"
      v-loading="userLoading"
      border
      stripe
      style="width: 100%"
    >
      <el-table-column prop="username" label="用户名" min-width="120" />
      <el-table-column prop="email" label="邮箱" min-width="180" />
      <el-table-column label="角色" min-width="150">
        <template #default="{ row }">
          <template v-if="row.roles && row.roles.length > 0">
            <el-tag
              v-for="role in row.roles"
              :key="role"
              size="small"
              style="margin-right: 4px"
            >
              {{ role }}
            </el-tag>
          </template>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'danger'" size="small">
            {{ row.is_active ? '正常' : '已禁用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" min-width="170">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <!-- 操作列：超管和管理员可见 -->
      <el-table-column
        v-if="userStore.isAdmin"
        label="操作"
        min-width="200"
        align="center"
        fixed="right"
      >
        <template #default="{ row }">
          <!-- 分配角色按钮：仅超管可见 -->
          <el-button
            v-if="userStore.isSuperAdmin"
            type="primary"
            size="small"
            @click="openRoleDialog(row)"
          >
            分配角色
          </el-button>
          <!-- 封号/解封按钮 -->
          <el-button
            :type="row.is_active ? 'warning' : 'success'"
            size="small"
            @click="handleToggleUserStatus(row)"
          >
            {{ row.is_active ? '禁用' : '启用' }}
          </el-button>
          <!-- 删除按钮 -->
          <el-button
            type="danger"
            size="small"
            :disabled="row.id === userStore.user.id"
            @click="handleDeleteUser(row)"
          >
            删除
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无用户数据" :image-size="80" />
      </template>
    </el-table>

    <!-- 分页 -->
    <div class="pagination-wrapper" v-if="userTotal > 0">
      <el-pagination
        v-model:current-page="userPage"
        v-model:page-size="userPageSize"
        :total="userTotal"
        :page-sizes="[10, 20, 50, 100]"
        layout="total, sizes, prev, pager, next, jumper"
        @size-change="fetchUsers"
        @current-change="fetchUsers"
      />
    </div>

    <!-- 分配角色弹窗 -->
    <el-dialog v-model="assignRoleDialogVisible" title="分配角色" width="400px">
      <el-form v-if="selectedUser" label-width="80px">
        <el-form-item label="用户名">
          <span>{{ selectedUser.username }}</span>
        </el-form-item>
        <el-form-item label="角色">
          <el-checkbox-group v-model="selectedRoles">
            <el-checkbox
              v-for="role in allRoles"
              :key="role.name"
              :label="role.name"
            >
              {{ role.display_name }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="assignRoleDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitRoleAssignment">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
/**
 * PermissionManagementPage.vue — 权限管理页面
 *
 * 功能：超级管理员可分配角色、封号/解封、删除用户；
 *       普通管理员可封号/解封、删除用户，但不能分配角色。
 */
import { onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { useUserStore } from "@/stores/user";
import { getUsers, toggleUserStatus, deleteUser } from "@/api/admin";

const userStore = useUserStore();

// ==================== 用户列表 ====================

const userList = ref([]);
const userTotal = ref(0);
const userPage = ref(1);
const userPageSize = ref(10);
const userLoading = ref(false);

/** 获取用户列表 */
async function fetchUsers() {
  userLoading.value = true;
  try {
    const skip = (userPage.value - 1) * userPageSize.value;
    const res = await getUsers({ skip, limit: userPageSize.value });
    userList.value = res.data?.items || [];
    userTotal.value = res.data?.total || 0;
  } catch (e) {
    ElMessage.error("获取用户列表失败");
  } finally {
    userLoading.value = false;
  }
}

/** 启用/禁用用户 */
async function handleToggleUserStatus(row) {
  try {
    await ElMessageBox.confirm(
      `确定要${row.is_active ? "禁用" : "启用"}用户「${row.username}」吗？`,
      "操作确认",
      {
        confirmButtonText: "确定",
        cancelButtonText: "取消",
        type: "warning",
      }
    );
    await toggleUserStatus(row.id, !row.is_active);
    ElMessage.success(
      `已${row.is_active ? "禁用" : "启用"}用户「${row.username}」`
    );
    await fetchUsers();
  } catch (e) {
    if (e !== "cancel" && e !== "close") {
      ElMessage.error("操作失败");
    }
  }
}

/** 删除用户 */
async function handleDeleteUser(row) {
  if (row.id === userStore.user.id) {
    ElMessage.warning("不能删除自己");
    return;
  }
  try {
    await ElMessageBox.confirm(
      `确定要删除用户「${row.username}」吗？此操作不可恢复。`,
      "删除确认",
      {
        confirmButtonText: "确定",
        cancelButtonText: "取消",
        type: "warning",
      }
    );
    await deleteUser(row.id);
    ElMessage.success(`已删除用户「${row.username}」`);
    if (userList.value.length === 1 && userPage.value > 1) {
      userPage.value--;
    }
    await fetchUsers();
  } catch (e) {
    if (e !== "cancel" && e !== "close") {
      ElMessage.error("删除失败");
    }
  }
}

// ==================== 角色分配 ====================

const assignRoleDialogVisible = ref(false);
const selectedUser = ref(null);
const selectedRoles = ref([]);
const allRoles = ref([]);

/** 打开角色分配弹窗，加载用户当前角色和所有可选角色 */
async function openRoleDialog(user) {
  selectedUser.value = user;
  try {
    const { getUserRoles } = await import("@/api/admin");
    const res = await getUserRoles(user.id);
    selectedRoles.value = (res.data?.roles) || [];
  } catch (e) {
    selectedRoles.value = user.roles || [];
  }
  assignRoleDialogVisible.value = true;
}

/** 提交角色分配 */
async function submitRoleAssignment() {
  try {
    const { updateUserRoles } = await import("@/api/admin");
    await updateUserRoles(selectedUser.value.id, selectedRoles.value);
    ElMessage.success("角色分配成功");
    assignRoleDialogVisible.value = false;
    fetchUsers();
  } catch (e) {
    ElMessage.error("角色分配失败：" + (e.message || "未知错误"));
  }
}

// ==================== 工具函数 ====================

/** 格式化日期时间 */
function formatDateTime(dateStr) {
  if (!dateStr) return "-";
  try {
    const d = new Date(dateStr);
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  } catch {
    return dateStr;
  }
}

// ==================== 生命周期 ====================

onMounted(async () => {
  fetchUsers();
  // 加载所有角色列表（用于角色分配弹窗的多选框）
  try {
    const { getRoles } = await import("@/api/roles");
    const rolesRes = await getRoles();
    allRoles.value = (rolesRes?.data) || [];
  } catch {
    allRoles.value = [];
  }
});
</script>

<style scoped>
.permission-page {
  padding: 20px;
  --el-color-primary: #4A90D9;
  --el-color-primary-light-3: #6BADF0;
  --el-color-primary-light-5: #87CEEB;
  --el-color-primary-light-7: #B3DFF5;
  --el-color-primary-light-8: #C9E8F8;
  --el-color-primary-light-9: #E8F2FA;
  --el-color-primary-dark-2: #3A7BC8;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.page-header h2 {
  margin: 0;
  font-size: 22px;
}

.pagination-wrapper {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>