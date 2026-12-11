<template>
  <div class="dataset-page">
    <!-- ── 页面标题 ── -->
    <div class="page-header">
      <h2>数据集管理</h2>
      <el-button text @click="fetchDatasets">
        <el-icon><Refresh /></el-icon>刷新
      </el-button>
    </div>

    <!-- ── 上传区 ── -->
    <el-card class="upload-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>上传数据集</span>
        </div>
      </template>

      <el-form :model="uploadForm" label-width="100px">
        <el-form-item label="数据集名称">
          <el-input
            v-model="uploadForm.name"
            placeholder="请输入数据集名称"
            clearable
            style="max-width: 420px"
          />
        </el-form-item>

        <el-form-item label="数据集描述">
          <el-input
            v-model="uploadForm.description"
            type="textarea"
            :rows="3"
            placeholder="可选，简要描述数据集内容、来源或用途"
            style="max-width: 600px"
          />
        </el-form-item>

        <el-form-item label="ZIP 文件">
          <el-upload
            ref="uploadRef"
            accept=".zip"
            :auto-upload="false"
            :limit="1"
            :on-change="handleFileChange"
            :on-remove="handleFileRemove"
            :on-exceed="handleExceed"
            :file-list="fileList"
          >
            <el-button type="primary">
              <el-icon><UploadFilled /></el-icon>选择 ZIP 文件
            </el-button>
            <template #tip>
              <div class="el-upload__tip">
                仅支持 .zip 格式，压缩包内需包含 data.yaml 与训练/验证/测试图像目录
              </div>
            </template>
          </el-upload>
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            :loading="uploading"
            :disabled="!canUpload"
            @click="handleUpload"
          >
            开始上传
          </el-button>
          <el-button @click="resetUploadForm">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- ── 数据集列表 ── -->
    <el-card class="list-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>数据集列表</span>
          <span class="list-summary">共 {{ datasetList.length }} 个数据集</span>
        </div>
      </template>

      <el-table
        :data="pagedList"
        stripe
        style="width: 100%"
        v-loading="loading"
      >
        <el-table-column prop="name" label="名称" min-width="160" show-overflow-tooltip />

        <el-table-column label="类别" min-width="220">
          <template #default="{ row }">
            <template v-if="row.class_names && row.class_names.length">
              <el-tag
                v-for="cls in row.class_names"
                :key="cls"
                size="small"
                class="class-tag"
              >
                {{ cls }}
              </el-tag>
            </template>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>

        <el-table-column prop="num_classes" label="类别数" width="90" align="center" />

        <el-table-column prop="train_count" label="训练样本" width="100" align="center" />

        <el-table-column prop="val_count" label="验证样本" width="100" align="center" />

        <el-table-column label="磁盘大小" width="110" align="center">
          <template #default="{ row }">
            {{ formatSize(row.total_size) }}
          </template>
        </el-table-column>

        <el-table-column prop="created_at" label="创建时间" width="170" />

        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button
              size="small"
              type="danger"
              text
              @click="handleDelete(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>

        <template #empty>
          <el-empty description="暂无数据集，请上传 ZIP 文件" />
        </template>
      </el-table>

      <!-- ── 分页 ── -->
      <div class="pagination-wrap" v-if="datasetList.length > 0">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50, 100]"
          :total="datasetList.length"
          layout="total, sizes, prev, pager, next, jumper"
          background
        />
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { listDatasets, uploadDataset, deleteDataset } from '@/api/dataset'
import { Refresh, UploadFilled } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

// ── 数据集列表 ──
const datasetList = ref([])
const loading = ref(false)

// ── 上传表单 ──
const uploadForm = ref({
  name: '',
  description: ''
})
const fileList = ref([])
const uploadFile = ref(null)
const uploading = ref(false)
const uploadRef = ref(null)

// ── 分页 ──
const currentPage = ref(1)
const pageSize = ref(20)

// 当前页展示的数据切片
const pagedList = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return datasetList.value.slice(start, start + pageSize.value)
})

// 是否允许上传：名称与文件均必填
const canUpload = computed(
  () => !!uploadForm.value.name.trim() && !!uploadFile.value
)

/**
 * 字节数格式化为 KB / MB / GB
 * @param {number} bytes
 * @returns {string}
 */
function formatSize(bytes) {
  if (bytes == null || isNaN(bytes)) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = Number(bytes)
  let idx = 0
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024
    idx++
  }
  return `${value.toFixed(value >= 10 || idx === 0 ? 0 : 2)} ${units[idx]}`
}

/**
 * 拉取数据集列表
 * 兼容后端返回数组或 { code, data } 两种结构
 */
async function fetchDatasets() {
  loading.value = true
  try {
    const res = await listDatasets(0, 1000)
    // 响应拦截器已解包 response.data，res 即后端返回体
    if (Array.isArray(res)) {
      datasetList.value = res
    } else if (Array.isArray(res.data)) {
      datasetList.value = res.data
    } else if (Array.isArray(res.items)) {
      datasetList.value = res.items
    } else {
      datasetList.value = []
    }
    // 重置到第一页，避免越界
    currentPage.value = 1
  } catch (e) {
    // 响应拦截器已统一提示错误，这里不重复弹窗
    datasetList.value = []
  } finally {
    loading.value = false
  }
}

/**
 * el-upload 文件选择变化回调
 * 仅保留最新一个文件（limit=1）
 */
function handleFileChange(file) {
  uploadFile.value = file.raw
  fileList.value = [file]
}

function handleFileRemove() {
  uploadFile.value = null
  fileList.value = []
}

/**
 * 超出文件数量限制时提示
 */
function handleExceed() {
  ElMessage.warning('仅支持上传一个 ZIP 文件，请先移除已有文件')
}

/**
 * 处理上传：校验后调用 uploadDataset
 */
async function handleUpload() {
  if (!canUpload.value) {
    ElMessage.warning('请填写数据集名称并选择 ZIP 文件')
    return
  }
  uploading.value = true
  try {
    await uploadDataset(
      uploadFile.value,
      uploadForm.value.name.trim(),
      uploadForm.value.description.trim()
    )
    ElMessage.success('数据集上传成功')
    resetUploadForm()
    await fetchDatasets()
  } catch (e) {
    // 响应拦截器已显示具体错误，这里不再重复弹窗
  } finally {
    uploading.value = false
  }
}

/**
 * 重置上传表单与文件列表
 */
function resetUploadForm() {
  uploadForm.value.name = ''
  uploadForm.value.description = ''
  uploadFile.value = null
  fileList.value = []
  // 清除 el-upload 内部已选文件状态
  if (uploadRef.value) {
    uploadRef.value.clearFiles()
  }
}

/**
 * 删除数据集，需二次确认
 */
async function handleDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定要删除数据集「${row.name}」吗？此操作不可恢复。`,
      '确认删除',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消'
      }
    )
  } catch (action) {
    // 用户取消，无需处理
    return
  }

  try {
    await deleteDataset(row.id)
    ElMessage.success('删除成功')
    await fetchDatasets()
  } catch (e) {
    // 响应拦截器已显示具体错误，这里不再重复弹窗
  }
}

// ── 生命周期：进入页面即拉取列表 ──
onMounted(() => {
  fetchDatasets()
})
</script>

<style lang="scss" scoped>
$color-main-dark: #4a90d9;
$color-main-light: #87ceeb;

.dataset-page {
  padding: 20px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;

  h2 {
    margin: 0;
    font-size: 22px;
  }
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.list-summary {
  font-size: 13px;
  color: #909399;
}

.upload-card,
.list-card {
  margin-bottom: 20px;
  border-radius: 8px;
  border: 1px solid #e8e0d8;
  transition: box-shadow 0.3s ease;

  &:hover {
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
  }
}

.class-tag {
  margin: 2px 4px 2px 0;
}

.muted {
  color: #c0c4cc;
}

.pagination-wrap {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

:deep(.el-button--primary) {
  --el-button-bg-color: #{$color-main-dark};
  --el-button-text-color: #fff;
  --el-button-border-color: #{$color-main-dark};
  --el-button-hover-bg-color: #3a7bc8;
  --el-button-hover-border-color: #3a7bc8;
}
</style>
