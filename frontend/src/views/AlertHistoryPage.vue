<template>
  <div class="alert-history-page">
    <div class="page-header">
      <h2>预警中心</h2>
    </div>

    <!-- 统计卡片行 -->
    <el-row :gutter="16" style="margin-bottom: 20px;">
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value">{{ stats.today?.total ?? 0 }}</div>
            <div class="stat-label">今日预警</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #E6A23C;">{{ stats.unhandled ?? 0 }}</div>
            <div class="stat-label">未处理</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value">{{ stats.week?.total ?? 0 }}</div>
            <div class="stat-label">本周预警</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value">{{ ((stats.false_alarm_rate ?? 0) * 100).toFixed(1) }}%</div>
            <div class="stat-label">误报率</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 筛选栏 -->
    <el-card style="margin-bottom: 16px;">
      <el-form :inline="true" :model="filters">
        <el-form-item label="火情等级">
          <el-select v-model="filters.fire_level" placeholder="全部" clearable style="width: 120px;">
            <el-option label="安全" value="safe" />
            <el-option label="关注" value="notice" />
            <el-option label="警告" value="warning" />
            <el-option label="危险" value="danger" />
          </el-select>
        </el-form-item>
        <el-form-item label="处理状态">
          <el-select v-model="filters.handled_status" placeholder="全部" clearable style="width: 120px;">
            <el-option label="未处理" value="unhandled" />
            <el-option label="已确认" value="confirmed" />
            <el-option label="已消除" value="resolved" />
          </el-select>
        </el-form-item>
        <el-form-item label="日期范围">
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            style="width: 240px;"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="search">搜索</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 预警列表 -->
    <el-card>
      <el-table :data="alertList" v-loading="loading" stripe style="width: 100%;">
        <el-table-column prop="created_at" label="时间" width="180">
          <template #default="{ row }">
            {{ formatTime(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column prop="scene_name" label="监控点" width="150">
          <template #default="{ row }">
            {{ row.scene_name || `监控点 #${row.scene_id}` }}
          </template>
        </el-table-column>
        <el-table-column prop="fire_level" label="火情等级" width="100">
          <template #default="{ row }">
            <el-tag :type="levelTagType(row.fire_level)" size="small">
              {{ levelLabel(row.fire_level) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="content" label="预警内容" min-width="200" show-overflow-tooltip />
        <el-table-column prop="handled_status" label="处理状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.handled_status)" size="small">
              {{ statusLabel(row.handled_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="showDetail(row)">详情</el-button>
            <el-button
              v-if="row.handled_status === 'unhandled'"
              size="small"
              type="warning"
              @click="handleConfirm(row)"
            >
              确认火情
            </el-button>
            <el-button
              v-if="row.handled_status === 'confirmed'"
              size="small"
              type="success"
              @click="handleDismiss(row)"
            >
              消除预警
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 分页 -->
      <div style="margin-top: 16px; text-align: right;">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.page_size"
          :total="pagination.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @size-change="search"
          @current-change="search"
        />
      </div>
    </el-card>

    <!-- 预警详情弹窗 -->
    <el-dialog v-model="detailVisible" title="预警详情" width="600px">
      <el-descriptions :column="2" border v-if="currentAlert">
        <el-descriptions-item label="预警 ID">{{ currentAlert.id }}</el-descriptions-item>
        <el-descriptions-item label="火情等级">
          <el-tag :type="levelTagType(currentAlert.fire_level)" size="small">
            {{ levelLabel(currentAlert.fire_level) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="监控点">{{ currentAlert.scene_name || `#${currentAlert.scene_id}` }}</el-descriptions-item>
        <el-descriptions-item label="处理状态">
          <el-tag :type="statusTagType(currentAlert.handled_status)" size="small">
            {{ statusLabel(currentAlert.handled_status) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="创建时间" :span="2">{{ formatTime(currentAlert.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="预警内容" :span="2">{{ currentAlert.content }}</el-descriptions-item>
        <el-descriptions-item label="处置建议" :span="2">{{ currentAlert.suggestion || '无' }}</el-descriptions-item>
        <el-descriptions-item label="确认人" v-if="currentAlert.confirmer_name">{{ currentAlert.confirmer_name }}</el-descriptions-item>
        <el-descriptions-item label="确认时间" v-if="currentAlert.confirmed_at">{{ formatTime(currentAlert.confirmed_at) }}</el-descriptions-item>
        <el-descriptions-item label="消除人" v-if="currentAlert.dismisser_name">{{ currentAlert.dismisser_name }}</el-descriptions-item>
        <el-descriptions-item label="消除时间" v-if="currentAlert.dismissed_at">{{ formatTime(currentAlert.dismissed_at) }}</el-descriptions-item>
        <el-descriptions-item label="消除原因" :span="2" v-if="currentAlert.dismiss_reason">{{ currentAlert.dismiss_reason }}</el-descriptions-item>
        <el-descriptions-item label="误报" v-if="currentAlert.dismiss_reason">{{ currentAlert.is_false_alarm ? '是' : '否' }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listAlerts, getAlert, confirmAlert, dismissAlert, getAlertStats } from '@/api/alert'

const loading = ref(false)
const alertList = ref([])
const detailVisible = ref(false)
const currentAlert = ref(null)
const dateRange = ref([])

const filters = reactive({
  fire_level: '',
  handled_status: '',
})

const pagination = reactive({
  page: 1,
  page_size: 20,
  total: 0,
})

const stats = ref({})

// 火情等级标签
function levelLabel(level) {
  const map = { safe: '安全', notice: '关注', warning: '警告', danger: '危险' }
  return map[level] || level
}

function levelTagType(level) {
  const map = { safe: 'success', notice: 'info', warning: 'warning', danger: 'danger' }
  return map[level] || 'info'
}

// 处理状态标签
function statusLabel(status) {
  const map = { unhandled: '未处理', confirmed: '已确认', resolved: '已消除' }
  return map[status] || status
}

function statusTagType(status) {
  const map = { unhandled: 'danger', confirmed: 'warning', resolved: 'success' }
  return map[status] || 'info'
}

// 格式化时间
function formatTime(timeStr) {
  if (!timeStr) return '-'
  return new Date(timeStr).toLocaleString('zh-CN')
}

// 搜索
async function search() {
  loading.value = true
  try {
    const params = {
      page: pagination.page,
      page_size: pagination.page_size,
    }
    if (filters.fire_level) params.fire_level = filters.fire_level
    if (filters.handled_status) params.handled_status = filters.handled_status
    if (dateRange.value && dateRange.value.length === 2) {
      params.start_date = dateRange.value[0]
      params.end_date = dateRange.value[1]
    }
    const res = await listAlerts(params)
    alertList.value = res.items || []
    pagination.total = res.total || 0
  } catch (e) {
    ElMessage.error('加载预警列表失败')
  } finally {
    loading.value = false
  }
}

// 重置筛选
function resetFilters() {
  filters.fire_level = ''
  filters.handled_status = ''
  dateRange.value = []
  pagination.page = 1
  search()
}

// 获取统计
async function fetchStats() {
  try {
    const res = await getAlertStats()
    stats.value = res
  } catch (e) {
    console.error('加载统计失败', e)
  }
}

// 查看详情
async function showDetail(row) {
  try {
    const res = await getAlert(row.id)
    currentAlert.value = res
    detailVisible.value = true
  } catch (e) {
    ElMessage.error('加载详情失败')
  }
}

// 确认火情
function handleConfirm(row) {
  ElMessageBox.confirm(
    `确认该预警为真实火情？确认后状态将变为"已确认"。`,
    '确认火情',
    { confirmButtonText: '确认火情', cancelButtonText: '取消', type: 'warning' }
  ).then(async () => {
    try {
      await confirmAlert(row.id)
      ElMessage.success('火情已确认')
      search()
      fetchStats()
    } catch (e) {
      ElMessage.error(e.response?.data?.detail || '确认失败')
    }
  }).catch(() => {})
}

// 消除预警
function handleDismiss(row) {
  ElMessageBox.prompt(
    '请选择消除原因：',
    '消除预警',
    {
      confirmButtonText: '消除',
      cancelButtonText: '取消',
      inputType: 'select',
      inputOptions: [
        { label: '已处理（火情已扑灭）', value: '已处理' },
        { label: '误报（非真实火情）', value: '误报' },
        { label: '其他', value: '其他' },
      ],
      inputPlaceholder: '请选择消除原因',
    }
  ).then(async ({ value }) => {
    const isFalseAlarm = value === '误报'
    try {
      await dismissAlert(row.id, { reason: value, is_false_alarm: isFalseAlarm })
      ElMessage.success('预警已消除')
      search()
      fetchStats()
    } catch (e) {
      ElMessage.error(e.response?.data?.detail || '消除失败')
    }
  }).catch(() => {})
}

onMounted(() => {
  search()
  fetchStats()
})
</script>

<style scoped>
.alert-history-page {
  padding: 20px;
  max-width: 1400px;
  margin: 0 auto;
}

.page-header {
  margin-bottom: 20px;
}

.page-header h2 {
  margin: 0;
}

.stat-card {
  text-align: center;
  padding: 8px 0;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}
</style>