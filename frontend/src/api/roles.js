import request from '@/utils/request'

/**
 * 获取所有角色列表
 * @returns {Promise} 响应格式：{ code, message, data: [{ id, name, display_name, description, is_system, permissions, created_at }] }
 */
export function getRoles() {
  return request.get('/roles')
}

/**
 * 创建新角色
 * @param {Object} data - { name, display_name, description, permission_codes }
 * @returns {Promise}
 */
export function createRole(data) {
  return request.post('/roles', data)
}

/**
 * 更新角色信息
 * @param {number} roleId - 角色 ID
 * @param {Object} data - { display_name, description, permission_codes }
 * @returns {Promise}
 */
export function updateRole(roleId, data) {
  return request.put(`/roles/${roleId}`, data)
}

/**
 * 删除角色
 * @param {number} roleId - 角色 ID
 * @returns {Promise}
 */
export function deleteRole(roleId) {
  return request.delete(`/roles/${roleId}`)
}

/**
 * 获取所有权限列表
 * @returns {Promise} 响应格式：{ code, message, data: [{ id, code, name, module, description }] }
 */
export function getPermissions() {
  return request.get('/permissions')
}

/**
 * 给角色分配权限（全量替换）
 * @param {number} roleId - 角色 ID
 * @param {number[]} permissionIds - 权限 ID 列表
 * @returns {Promise}
 */
export function assignPermissions(roleId, permissionIds) {
  return request.post(`/roles/${roleId}/permissions`, { permission_ids: permissionIds })
}