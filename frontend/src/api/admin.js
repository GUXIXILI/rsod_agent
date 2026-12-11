import request from '@/utils/request'

/**
 * 获取用户列表（管理员接口）
 * @param {Object} params - 分页参数 { skip, limit }
 * @returns {Promise} 响应格式：{ code, message, data: { total, items: [...] } }
 */
export function getUsers(params) {
  return request.get('/admin/users', { params })
}

/**
 * 启用/禁用用户
 * @param {number} userId - 用户 ID
 * @param {boolean} isActive - 目标状态
 * @returns {Promise}
 */
export function toggleUserStatus(userId, isActive) {
  return request.put(`/admin/users/${userId}/status`, { is_active: isActive })
}

/**
 * 删除用户
 * @param {number} userId - 用户 ID
 * @returns {Promise}
 */
export function deleteUser(userId) {
  return request.delete(`/admin/users/${userId}`)
}

/**
 * 获取指定用户的角色列表
 * @param {number} userId - 用户 ID
 * @returns {Promise} 响应格式：{ code, message, data: { user_id, username, is_superuser, roles: [] } }
 */
export function getUserRoles(userId) {
  return request.get(`/admin/users/${userId}/roles`)
}

/**
 * 分配用户角色（全量替换）
 * @param {number} userId - 用户 ID
 * @param {string[]} roleNames - 角色标识列表，如 ['admin', 'member']，空数组表示移除所有角色
 * @returns {Promise}
 */
export function updateUserRoles(userId, roleNames) {
  return request.put(`/admin/users/${userId}/roles`, { role_names: roleNames })
}