import request from '@/utils/request'

/**
 * 上传数据集（multipart/form-data）
 * 后端接收 ZIP 文件并自动解析 data.yaml，提取类别与样本统计信息
 * @param {File} file - ZIP 文件对象
 * @param {string} name - 数据集名称
 * @param {string} [description=''] - 数据集描述（可选）
 * @returns {Promise} 上传响应，data 为 DatasetResponse
 */
export function uploadDataset(file, name, description = '') {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('name', name)
  if (description) formData.append('description', description)
  return request.post('/datasets/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

/**
 * 获取数据集列表
 * @param {number} [skip=0] - 跳过的记录数
 * @param {number} [limit=50] - 返回的最大记录数
 * @returns {Promise} 列表响应，data 为 DatasetResponse[]
 */
export function listDatasets(skip = 0, limit = 50) {
  return request.get('/datasets', { params: { skip, limit } })
}

/**
 * 获取数据集详情
 * @param {number|string} id - 数据集 ID
 * @returns {Promise} 详情响应，data 为 DatasetResponse
 */
export function getDataset(id) {
  return request.get(`/datasets/${id}`)
}

/**
 * 删除数据集
 * @param {number|string} id - 数据集 ID
 * @returns {Promise} 删除响应
 */
export function deleteDataset(id) {
  return request.delete(`/datasets/${id}`)
}
