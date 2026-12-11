import request from '@/utils/request'

/**
 * 查询预警列表（分页 + 筛选）
 * @param {Object} params - { page, page_size, fire_level, handled_status, scene_id, start_date, end_date }
 */
export function listAlerts(params) {
  return request.get('/alerts', { params })
}

/**
 * 查询预警详情
 * @param {number} id - 预警 ID
 */
export function getAlert(id) {
  return request.get(`/alerts/${id}`)
}

/**
 * 确认预警（仅管理员和会员）
 * @param {number} id - 预警 ID
 */
export function confirmAlert(id) {
  return request.put(`/alerts/${id}/confirm`)
}

/**
 * 消除预警（仅管理员和会员）
 * @param {number} id - 预警 ID
 * @param {Object} data - { reason: string, is_false_alarm: boolean }
 */
export function dismissAlert(id, data) {
  return request.put(`/alerts/${id}/dismiss`, null, { params: data })
}

/**
 * 获取预警统计
 */
export function getAlertStats() {
  return request.get('/alerts/stats')
}