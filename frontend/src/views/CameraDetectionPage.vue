<template>
  <div class="detection-page">
    <!-- 页面标题 -->
    <div class="page-header">
      <h2>摄像头实时检测</h2>
      <el-tag :type="statusTagType" size="large">
        {{ statusText }}
      </el-tag>
    </div>

    <!-- 主体区域 -->
    <div class="main-content">
      <!-- 左侧：视频预览 -->
      <div class="preview-panel">
        <div class="video-wrapper">
          <!-- 原始视频（隐藏，用于获取帧） -->
          <video
            ref="videoRef"
            autoplay
            playsinline
            muted
            style="display: none"
          ></video>

          <!-- 标注画面 Canvas（显示标注后的帧） -->
          <canvas
            ref="canvasRef"
            class="preview-canvas"
          ></canvas>

          <!-- 编码用 Canvas（隐藏，复用不销毁） -->
          <canvas
            ref="encodeCanvasRef"
            style="display: none"
          ></canvas>

          <!-- 未开启时的占位 -->
          <div v-if="!isRunning" class="placeholder">
            <p>点击下方按钮开启摄像头</p>
          </div>
        </div>

        <!-- 控制栏 (已移至视频正下方) -->
        <div class="control-bar">
          <el-button
            v-if="!isRunning"
            type="primary"
            size="large"
            @click="startCamera"
            :loading="isConnecting"
          >
            开启摄像头
          </el-button>
          <el-button v-else type="danger" size="large" @click="stopCamera">
            停止检测
          </el-button>
          <el-button v-if="isRunning" type="success" size="large" @click="generateReport">
            生成报告
          </el-button>

          <el-tooltip content="声音告警">
            <el-button
              :icon="soundEnabled ? 'Bell' : 'Mute'"
              @click="soundEnabled = !soundEnabled"
              circle
              size="small"
            />
          </el-tooltip>

          <el-divider direction="vertical" />

          <!-- 告警灵敏度选择 -->
          <span class="control-label">灵敏度：</span>
          <el-select 
            v-model="alertSensitivity" 
            size="small" 
            style="width: 150px;"
            @change="onSensitivityChange"
          >
            <el-option label="低灵敏度" value="low" />
            <el-option label="中灵敏度" value="medium" />
            <el-option label="高灵敏度" value="high" />
          </el-select>

          <el-divider direction="vertical" />

          <!-- GPU/CPU 模式选择 -->
          <span class="control-label">推理模式：</span>
          <el-radio-group v-model="detectMode" :disabled="isRunning">
            <el-radio-button label="cpu" value="cpu">CPU 节能</el-radio-button>
            <el-radio-button label="gpu" value="gpu">GPU 加速</el-radio-button>
          </el-radio-group>

          <el-divider direction="vertical" />

          <!-- 置信度阈值 -->
          <span class="control-label">置信度：</span>
          <el-slider
            v-model="confThreshold"
            :min="0.1"
            :max="0.9"
            :step="0.05"
            :disabled="isRunning"
            style="width: 150px"
            show-input
          />
        </div>

        <!-- 视频状态标签行 -->
        <div v-if="isRunning" class="video-stats">
          <el-tag type="success">FPS: {{ currentFps }}</el-tag>
          <el-tag type="info">帧: {{ frameCount }}</el-tag>
          <el-tag type="warning">推理: {{ inferenceTime }}ms</el-tag>
        </div>
      </div>

      <!-- 右侧：检测结果 -->
      <div class="result-panel">
        <!-- 实时检测统计 -->
        <el-card class="stats-card" shadow="never">
          <template #header>
            <span>实时检测统计</span>
          </template>
          <div class="stats-grid">
            <div class="stat-item">
              <div class="stat-value">{{ objectCount }}</div>
              <div class="stat-label">当前目标数</div>
            </div>
            <div class="stat-item">
              <div class="stat-value">{{ currentFps }}</div>
              <div class="stat-label">实时 FPS</div>
            </div>
            <div class="stat-item">
              <div class="stat-value">{{ inferenceTime }}</div>
              <div class="stat-label">推理耗时(ms)</div>
            </div>
            <div class="stat-item">
              <div class="stat-value">{{ frameCount }}</div>
              <div class="stat-label">已处理帧</div>
            </div>
          </div>
        </el-card>

        <!-- 火情预警信息 -->
        <el-card class="alert-card" shadow="never" :class="'alert-' + fireLevel">
          <template #header>
            <div class="card-header">
              <span>火情预警信息</span>
              <el-tag :type="alertTagType" size="small">{{ alertText }}</el-tag>
            </div>
          </template>
          <div class="alert-info">
            <div class="alert-row">
              <span class="alert-label">火情等级：</span>
              <span class="alert-value">{{ alertLevelText }}</span>
            </div>
            <div class="alert-row">
              <span class="alert-label">火情目标：</span>
              <span class="alert-value">{{ fireCount }} 个</span>
            </div>
            <div class="alert-row">
              <span class="alert-label">烟雾目标：</span>
              <span class="alert-value">{{ smokeCount }} 个</span>
            </div>
            <div class="alert-row">
              <span class="alert-label">更新时间：</span>
              <span class="alert-value">{{ lastAlertTime || '--' }}</span>
            </div>
          </div>

          <!-- 119 紧急报警按钮（仅 danger 级别显示） -->
          <el-button
            v-if="fireLevel === 'danger'"
            type="danger"
            @click="emergencyCall119"
            style="margin-top: 12px; width: 100%;"
          >
            <el-icon><Phone /></el-icon> 紧急报警（119）
          </el-button>
        </el-card>

        <!-- 当前帧目标列表 -->
        <el-card class="detections-card" shadow="never">
          <template #header>
            <div class="card-header">
              <span>当前帧目标列表</span>
              <el-tag size="small">{{ currentDetections.length }} 个目标</el-tag>
            </div>
          </template>
          <div v-if="currentDetections.length === 0" class="empty-state">
            暂无检测目标
          </div>
          <div v-else class="detection-list">
            <div
              v-for="(det, index) in currentDetections"
              :key="index"
              class="detection-item"
            >
              <div class="det-info">
                <span class="det-class">{{ det.class_name || det.class || det.name || det.label || 'unknown' }}</span>
                <el-progress
                  :percentage="Math.round(det.confidence * 100)"
                  :stroke-width="6"
                  :show-text="true"
                  style="width: 120px"
                />
              </div>
              <div class="det-bbox">
                [{{ det.bbox.map((v) => Math.round(v)).join(', ') }}]
              </div>
            </div>
          </div>
        </el-card>

        <!-- 类别分布统计 -->
        <el-card
          v-if="Object.keys(classDistribution).length > 0"
          class="distribution-card"
          shadow="never"
        >
          <template #header>
            <span>类别分布</span>
          </template>
          <div class="distribution-list">
            <div
              v-for="(count, className) in classDistribution"
              :key="className"
              class="distribution-item"
            >
              <span class="class-name">{{ className }}</span>
              <el-tag size="small" type="primary">{{ count }}</el-tag>
            </div>
          </div>
        </el-card>
      </div>
    </div>
  </div>
</template>

<script setup>
/**
 * CameraDetectionPage.vue — 摄像头实时检测独立页面
 *
 * 功能：
 *   - 浏览器 getUserMedia() 获取摄像头画面（320x240 低分辨率优化）
 *   - WebSocket 实时发送帧数据到后端（JPEG 0.45 压缩）
 *   - 接收后端返回的标注帧并渲染到 Canvas
 *   - 响应驱动帧发送：收到 config_ok → 发第一帧，收到 result 渲染后 → 发下一帧
 *   - GPU/CPU 双模式切换（CPU image_size=320, GPU image_size=640）
 *   - 实时统计：FPS、目标数、推理耗时、帧数、类别分布
 *   - 火情预警通知
 *   - 编码 Canvas 复用（不每次创建新 Canvas）
 */
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'
import { Phone } from '@element-plus/icons-vue'
import { computed, onBeforeUnmount, ref } from 'vue'
import { useUserStore } from '@/stores/user'

const videoRef = ref(null)
const canvasRef = ref(null)
const encodeCanvasRef = ref(null)

const isRunning = ref(false)
const isConnecting = ref(false)

const detectMode = ref('cpu')
const confThreshold = ref(0.25)

const currentFps = ref(0)
const frameCount = ref(0)
const inferenceTime = ref(0)
const objectCount = ref(0)
const currentDetections = ref([])

const fireLevel = ref('safe')
const fireCount = ref(0)
const smokeCount = ref(0)
const lastAlertTime = ref('')

let ws = null
let mediaStream = null
let lastFireLevel = 'safe'
let lastAlertTimestamp = 0
const ALERT_COOLDOWN_MS = 10000  // 10秒冷却时间

// 用户信息
const userStore = useUserStore()
const currentUserId = computed(() => userStore.user?.id)

// 声音告警相关状态
const alertAudio = ref(null)
const soundEnabled = ref(true)  // 声音告警开关

// 告警灵敏度（低/中/高，映射到连续帧确认阈值）
const alertSensitivity = ref('medium')  // 'low' | 'medium' | 'high'
const sensitivityMap = {
  low: { fire: 5, smoke: 4 },
  medium: { fire: 3, smoke: 2 },
  high: { fire: 1, smoke: 1 },
}
const sensitivityLabels = {
  low: '低灵敏度（减少误报）',
  medium: '中灵敏度（推荐）',
  high: '高灵敏度（快速响应）',
}

// 初始化告警音效（使用 Web Audio API 生成蜂鸣音，无需外部文件）
function initAlertAudio() {
  try {
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)()
    const duration = 0.5  // 持续时间 0.5 秒
    const sampleRate = audioCtx.sampleRate
    const numSamples = duration * sampleRate
    const buffer = audioCtx.createBuffer(1, numSamples, sampleRate)
    const data = buffer.getChannelData(0)
    // 生成交替频率的蜂鸣音（800Hz 和 1000Hz 交替，每 0.1 秒切换）
    for (let i = 0; i < numSamples; i++) {
      const t = i / sampleRate
      const cycle = Math.floor(t / 0.1)
      const freq = cycle % 2 === 0 ? 800 : 1000
      data[i] = Math.sin(2 * Math.PI * freq * t) * 0.5
    }
    // 将 AudioBuffer 转换为 WAV Blob URL
    const wavBlob = audioBufferToWav(buffer)
    const url = URL.createObjectURL(wavBlob)
    alertAudio.value = new Audio(url)
    alertAudio.value.loop = false
  } catch (e) {
    console.warn('告警音效初始化失败:', e)
  }
}

// 将 AudioBuffer 转换为 WAV Blob
function audioBufferToWav(buffer) {
  const numChannels = buffer.numberOfChannels
  const sampleRate = buffer.sampleRate
  const format = 1  // PCM
  const bitsPerSample = 16
  const data = buffer.getChannelData(0)
  const dataLength = data.length * (bitsPerSample / 8)
  const headerLength = 44
  const totalLength = headerLength + dataLength

  const arrayBuffer = new ArrayBuffer(totalLength)
  const view = new DataView(arrayBuffer)

  // WAV 头部
  writeString(view, 0, 'RIFF')
  view.setUint32(4, totalLength - 8, true)
  writeString(view, 8, 'WAVE')
  writeString(view, 12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, format, true)
  view.setUint16(22, numChannels, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * numChannels * (bitsPerSample / 8), true)
  view.setUint16(32, numChannels * (bitsPerSample / 8), true)
  view.setUint16(34, bitsPerSample, true)
  writeString(view, 36, 'data')
  view.setUint32(40, dataLength, true)

  // 写入 PCM 数据
  let offset = 44
  for (let i = 0; i < data.length; i++) {
    const sample = Math.max(-1, Math.min(1, data[i]))
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7FFF, true)
    offset += 2
  }

  return new Blob([arrayBuffer], { type: 'audio/wav' })
}

function writeString(view, offset, string) {
  for (let i = 0; i < string.length; i++) {
    view.setUint8(offset + i, string.charCodeAt(i))
  }
}

// 播放告警音效
function playAlertSound() {
  if (!soundEnabled.value) return
  if (alertAudio.value) {
    alertAudio.value.currentTime = 0
    alertAudio.value.play().catch(() => {})
  }
}

// 断线自动重连机制
let reconnectTimer = null
let reconnectAttempts = 0
let shouldReconnect = false
const MAX_RECONNECT_DELAY_MS = 10000  // 最大重连延迟 10 秒

const statusText = computed(() => {
  if (isConnecting.value) return '连接中...'
  if (isRunning.value) return '运行中'
  return '未启动'
})

const statusTagType = computed(() => {
  if (isConnecting.value) return 'warning'
  if (isRunning.value) return 'success'
  return 'info'
})

const classDistribution = computed(() => {
  const dist = {}
  for (const det of currentDetections.value) {
    const name = det.class_name || det.class || det.name || det.label || 'unknown'
    dist[name] = (dist[name] || 0) + 1
  }
  return dist
})

const alertTagType = computed(() => {
  const map = { safe: 'success', notice: 'warning', warning: 'warning', danger: 'danger' }
  return map[fireLevel.value] || 'info'
})
const alertText = computed(() => {
  const map = { safe: '安全', notice: '注意', warning: '警告', danger: '危险' }
  return map[fireLevel.value] || '未知'
})
const alertLevelText = computed(() => {
  const map = { safe: '无火情', notice: '轻微火情', warning: '中度火情', danger: '严重火情' }
  return map[fireLevel.value] || fireLevel.value
})

async function startCamera() {
  try {
    isConnecting.value = true

    mediaStream = await navigator.mediaDevices.getUserMedia({
      video: { width: 320, height: 240, facingMode: 'environment' },
      audio: false,
    })

    videoRef.value.srcObject = mediaStream
    await videoRef.value.play()

    connectWebSocket()

    isRunning.value = true
    ElMessage.success('摄像头已开启')

    // 初始化告警音效
    initAlertAudio()
  } catch (err) {
    console.error('[摄像头开启失败]', err)
    ElMessage.error(`摄像头开启失败: ${err.message}`)
    isConnecting.value = false
  }
}

function connectWebSocket() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const host = window.location.host
  const token = localStorage.getItem('rsod_token') || localStorage.getItem('token')
  const wsUrl = `${protocol}//${host}/api/detection/camera?token=${token}`

  ws = new WebSocket(wsUrl)

  ws.onopen = () => {
    console.log('[WebSocket] 连接已建立')
    shouldReconnect = true  // 连接成功后允许自动重连
    reconnectAttempts = 0   // 重置重连计数

    const imageSize = detectMode.value === 'cpu' ? 320 : 640
    ws.send(JSON.stringify({
      type: 'config',
      user_id: currentUserId.value || 1,
      mode: detectMode.value,
      conf: confThreshold.value,
      iou: 0.45,
      image_size: imageSize,
      scene_id: 1,
      sensitivity: alertSensitivity.value,
      required_frames: sensitivityMap[alertSensitivity.value],
    }))
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)

      // ── 心跳保活：收到服务端 ping 时回复 pong ─────────────────
      if (data.type === 'ping') {
        ws.send(JSON.stringify({ type: 'pong' }))
        return
      }

      if (data.type === 'result') {
        currentFps.value = data.fps || 0
        frameCount.value = data.frame_count || 0
        inferenceTime.value = data.inference_time || 0
        objectCount.value = data.object_count || data.total_objects || 0
        currentDetections.value = data.detections || []

        if (data.annotated_frame) {
          renderAnnotatedFrame(data.annotated_frame)
        }

        fireLevel.value = data.fire_level || 'safe'
        fireCount.value = data.fire_count || 0
        smokeCount.value = data.smoke_count || 0
        lastAlertTime.value = new Date().toLocaleTimeString()

        const detectedLevel = data.fire_level || ''
        const now = Date.now()
        const levelMap = { notice: '注意', warning: '警告', danger: '危险' }

        // 仅当等级变化且超过冷却时间时才触发通知
        if (detectedLevel !== lastFireLevel && 
            ['notice', 'warning', 'danger'].includes(detectedLevel) &&
            (now - lastAlertTimestamp > ALERT_COOLDOWN_MS || lastFireLevel === '')) {
          lastFireLevel = detectedLevel
          lastAlertTimestamp = now
          ElNotification({
            title: '火情预警',
            message: `检测到 ${data.object_count || data.total_objects || 0} 个目标，火情等级：${levelMap[detectedLevel] || detectedLevel}`,
            type: 'warning',
            duration: 5000,
          })
          // 播放声音告警
          playAlertSound()
        }
      } else if (data.type === 'config_ok') {
        console.log('[WebSocket] 配置确认:', data.message)
        requestAnimationFrame(sendSingleFrame)
      } else if (data.type === 'error') {
        console.error('[WebSocket] 服务端错误:', data.message)
        ElMessage.error(data.message)
      }
    } catch (err) {
      console.error('[WebSocket] 消息解析失败:', err)
    }
  }

  ws.onclose = () => {
    console.log('[WebSocket] 连接已关闭')
    isConnecting.value = false
    // 自动重连：指数退避策略，最大延迟 10 秒
    if (shouldReconnect && isRunning.value) {
      const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), MAX_RECONNECT_DELAY_MS)
      reconnectAttempts++
      console.log(`[WebSocket] ${delay}ms 后第 ${reconnectAttempts} 次重连`)
      reconnectTimer = setTimeout(() => {
        connectCamera()
      }, delay)
    }
  }

  ws.onerror = (err) => {
    console.error('[WebSocket] 连接错误:', err)
    ElMessage.error('WebSocket 连接失败，请检查后端服务')
    isConnecting.value = false
  }
}

function sendSingleFrame() {
  if (!ws || ws.readyState !== WebSocket.OPEN) return
  if (!videoRef.value || videoRef.value.readyState < 2) return

  const encodeCanvas = encodeCanvasRef.value
  const targetSize = detectMode.value === 'cpu' ? 320 : 640

  encodeCanvas.width = targetSize
  encodeCanvas.height = targetSize
  const ctx = encodeCanvas.getContext('2d')

  const vw = videoRef.value.videoWidth
  const vh = videoRef.value.videoHeight
  const scale = Math.min(targetSize / vw, targetSize / vh)
  const x = (targetSize - vw * scale) / 2
  const y = (targetSize - vh * scale) / 2
  ctx.drawImage(videoRef.value, x, y, vw * scale, vh * scale)

  const dataUrl = encodeCanvas.toDataURL('image/jpeg', 0.45)
  const base64Data = dataUrl.split(',')[1]

  ws.send(JSON.stringify({
    type: 'frame',
    data: base64Data,
    timestamp: Date.now(),
  }))
}

function renderAnnotatedFrame(annotatedBase64) {
  if (!canvasRef.value) return

  const img = new Image()
  img.onload = () => {
    const canvas = canvasRef.value
    const ctx = canvas.getContext('2d')
    canvas.width = img.width
    canvas.height = img.height
    ctx.drawImage(img, 0, 0)

    requestAnimationFrame(sendSingleFrame)
  }
  img.src = `data:image/jpeg;base64,${annotatedBase64}`
}

function stopCamera() {
  // 停止自动重连
  shouldReconnect = false
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: 'close' }))
    ws.close()
    ws = null
  }

  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop())
    mediaStream = null
  }

  if (videoRef.value) {
    videoRef.value.srcObject = null
  }

  isRunning.value = false
  isConnecting.value = false
  currentFps.value = 0
  frameCount.value = 0
  inferenceTime.value = 0
  objectCount.value = 0
  currentDetections.value = []
  lastFireLevel = 'safe'

  if (canvasRef.value) {
    const ctx = canvasRef.value.getContext('2d')
    ctx.clearRect(0, 0, canvasRef.value.width, canvasRef.value.height)
  }

  ElMessage.info('摄像头已停止')
}

function onSensitivityChange() {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({
      type: 'config',
      sensitivity: alertSensitivity.value,
      required_frames: sensitivityMap[alertSensitivity.value],
    }))
    ElMessage.success(`告警灵敏度已切换为：${sensitivityLabels[alertSensitivity.value]}`)
  }
}

function generateReport() {
  const lines = [
    '===== 摄像头检测报告 =====',
    `生成时间：${new Date().toLocaleString()}`,
    `检测模式：${detectMode.value === 'cpu' ? 'CPU 节能' : 'GPU 加速'}`,
    `置信度阈值：${confThreshold.value}`,
    '',
    '--- 实时统计 ---',
    `当前目标数：${objectCount.value}`,
    `实时 FPS：${currentFps.value}`,
    `推理耗时：${inferenceTime.value}ms`,
    `已处理帧：${frameCount.value}`,
    '',
    '--- 火情预警 ---',
    `火情等级：${alertLevelText.value}`,
    `火情目标：${fireCount.value} 个`,
    `烟雾目标：${smokeCount.value} 个`,
    '',
    '--- 当前帧目标列表 ---',
  ]
  if (currentDetections.value.length > 0) {
    for (const det of currentDetections.value) {
      const name = det.class_name || det.class || det.name || 'unknown'
      lines.push(`  ${name}: 置信度 ${Math.round((det.confidence || 0) * 100)}%, bbox [${(det.bbox || []).map(v => Math.round(v)).join(', ')}]`)
    }
  } else {
    lines.push('  暂无检测目标')
  }
  lines.push('')
  lines.push('--- 类别分布 ---')
  const dist = classDistribution.value
  if (Object.keys(dist).length > 0) {
    for (const [name, count] of Object.entries(dist)) {
      lines.push(`  ${name}: ${count}`)
    }
  } else {
    lines.push('  暂无数据')
  }
  const reportText = lines.join('\n')

  ElMessageBox.alert(reportText, '检测报告', {
    confirmButtonText: '复制报告',
    dangerouslyUseHTMLString: false,
    customClass: 'report-dialog',
    callback: (action) => {
      if (action === 'confirm') {
        navigator.clipboard.writeText(reportText).then(() => {
          ElMessage.success('报告已复制到剪贴板')
        }).catch(() => {
          ElMessage.info('请手动复制报告内容')
        })
      }
    }
  })
}

// 119 紧急报警：生成结构化报警信息
function emergencyCall119() {
  ElMessageBox.confirm(
    '确认生成 119 报警信息？系统将生成结构化报警文本供您口述拨打 119 时使用。',
    '紧急报警确认',
    {
      confirmButtonText: '生成报警信息',
      cancelButtonText: '取消',
      type: 'warning',
      confirmButtonClass: 'el-button--danger'
    }
  ).then(() => {
    const info = [
      '【火灾报警信息】',
      `监控点：摄像头实时监控`,
      `火情等级：${fireLevel.value === 'danger' ? '危险（DANGER）' : fireLevel.value}`,
      `检测时间：${new Date().toLocaleString('zh-CN')}`,
      `火焰目标：${fireCount.value} 个`,
      `烟雾目标：${smokeCount.value} 个`,
      '---',
      '请立即拨打 119 火警电话，并口述以上信息。',
    ].join('\n')

    ElMessageBox.alert(info, '报警信息', {
      confirmButtonText: '复制信息并关闭',
      callback: (action) => {
        if (action === 'confirm') {
          navigator.clipboard.writeText(info).then(() => {
            ElMessage.success('报警信息已复制到剪贴板，请立即拨打 119')
          }).catch(() => {
            ElMessage.warning('复制失败，请手动复制上述信息')
          })
        }
      }
    })
  }).catch(() => {
    // 用户取消
  })
}

onBeforeUnmount(() => {
  stopCamera()
})
</script>

<style lang="scss" scoped>
.detection-page {
  /* 仅替换 Element Plus 的核心蓝色为目标色 */
  --el-color-primary: #4A90D9;
  --el-color-primary-light-3: #6BADF0;
  --el-color-primary-light-5: #87CEEB;
  --el-color-primary-light-7: #B3DFF5;
  --el-color-primary-light-9: #E8F2FA;
  --el-color-primary-dark-2: #3A7BC8;

  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 20px;
  background: #FFFAF5; /* 保持原有的背景色 */
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;

  h2 {
    margin: 0;
  }
}

.main-content {
  display: flex;
  gap: 20px;
  flex: 1;
  overflow: hidden;
}

/* 左侧预览区 */
.preview-panel {
  flex: 3;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.video-wrapper {
  position: relative;
  background: #000;
  border-radius: 8px;
  overflow: hidden;
  min-height: 400px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.preview-canvas {
  width: 100%;
  height: auto;
  display: block;
}

.placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #7F8C8D;
  font-size: 16px;
}

.video-stats {
  display: flex;
  gap: 8px;
}

/* 控制栏 (移动到了视频正下方) */
.control-bar {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 8px 0;
  margin-top: 8px;
}

.control-label {
  font-size: 14px;
  color: #5A6C7D;
  white-space: nowrap;
}

/* 右侧结果区 */
.result-panel {
  flex: 2;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}

.stat-item {
  text-align: center;
  padding: 12px;
  background: #FFF8F0;
  border-radius: 8px;
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  color: #4A90D9; /* 将原本的蓝色 #409eff 替换为目标色 */
}

.stat-label {
  font-size: 12px;
  color: #7F8C8D;
  margin-top: 4px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.empty-state {
  text-align: center;
  color: #7F8C8D;
  padding: 20px;
}

.detection-list {
  max-height: 300px;
  overflow-y: auto;
}

.detection-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid #EDE6DE;

  &:last-child {
    border-bottom: none;
  }
}

.det-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.det-class {
  font-weight: 600;
  min-width: 80px;
}

.det-bbox {
  font-size: 12px;
  color: #7F8C8D;
  font-family: monospace;
}

.distribution-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.distribution-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  background: #FFF8F0;
  border-radius: 4px;
}

.class-name {
  font-weight: 500;
}

/* 火情预警卡片 */
.alert-card {
  margin-bottom: 12px;
  &.alert-safe { border-left: 3px solid #67c23a; }
  &.alert-notice { border-left: 3px solid #e6a23c; }
  &.alert-warning { border-left: 3px solid #e6a23c; }
  &.alert-danger { border-left: 3px solid #f56c6c; }
}
.alert-info {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.alert-row {
  display: flex;
  align-items: center;
}
.alert-label {
  color: #7F8C8D;
  font-size: 13px;
  min-width: 80px;
}
.alert-value {
  font-weight: 600;
  font-size: 14px;
}
</style>