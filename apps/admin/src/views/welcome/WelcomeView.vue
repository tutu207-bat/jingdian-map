<!--
  WelcomeView.vue：登录后的起点页 / 景点工作台。

  职责：实时确认后端与数据库连通状态，展示景点/讲解词概览与景点列表预览，
  并可点开查看景点详情（含讲解词）。这是任务二的第一个业务页面。
  依赖：api/index.js 的 fetchHealth / fetchStats / fetchSpots / fetchSpot。
  被谁依赖：router 的 /welcome 渲染，外层是 AdminLayout；403/404 的“返回首页”也回到这里。

  扩展注意：后续任务二的管理页（景点 CRUD、讲解词管理）做好后，可把工作台拆到独立页面，
  但要让 router 重定向、面包屑首页链接与 403/404 的 goHome 一起改，避免死链。
-->
<template>
  <section class="welcome">
    <p class="welcome__eyebrow">STARTER · 任务二</p>
    <h1>海丝智游 · 景点工作台</h1>
    <p class="welcome__lead">
      后端与 MySQL 连通正常。下面是已导入的景点与讲解词数据，点任意一行可查看详情与讲解词。
    </p>

    <!-- 实时连通自检条：只调已有 /api/health，帮助第一天立刻确认前后端代理与数据库状态 -->
    <div class="health-bar" :class="`is-${healthState}`">
      <div class="health-bar__main">
        <span class="health-bar__dot" />
        <div>
          <strong>{{ healthTitle }}</strong>
          <p>{{ healthDetail }}</p>
        </div>
      </div>
      <el-button size="small" :loading="healthState === 'loading'" @click="checkHealth">
        重新检测
      </el-button>
    </div>

    <!-- 统计卡片：来自 /api/stats -->
    <div class="stats-grid">
      <article v-for="card in statCards" :key="card.key" class="stat-card">
        <span class="stat-card__value">{{ stats[card.key] ?? '—' }}</span>
        <span class="stat-card__label">{{ card.label }}</span>
      </article>
    </div>

    <!-- 景点列表：来自 /api/spots，可刷新、可点详情 -->
    <div class="spot-panel">
      <div class="spot-panel__head">
        <div>
          <h2>景点列表</h2>
          <p>共 {{ spotTotal }} 个上架景点 · 按推荐与排序展示</p>
        </div>
        <el-button size="small" :loading="spotsLoading" @click="loadSpots">刷新列表</el-button>
      </div>

      <el-table
        v-loading="spotsLoading"
        :data="spots"
        size="small"
        row-key="id"
        class="spot-table"
        @row-click="openDetail"
      >
        <el-table-column label="景点" min-width="200">
          <template #default="{ row }">
            <div class="cell-spot">
              <el-image
                v-if="row.image"
                :src="row.image"
                class="cell-thumb"
                fit="cover"
                :preview-src-list="[]"
              />
              <div>
                <strong>{{ row.name }}</strong>
                <span v-if="row.is_recommend" class="tag-recommend">推荐</span>
                <p>{{ row.district }} · {{ row.category }}</p>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="summary" label="简介" min-width="280" show-overflow-tooltip />
        <el-table-column prop="ticket" label="门票" width="180" show-overflow-tooltip />
        <el-table-column label="操作" width="90" align="center">
          <template #default>
            <el-button link type="primary" size="small">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <span v-if="!spotsLoading">暂无上架景点，先检查 CSV 是否已导入。</span>
        </template>
      </el-table>
    </div>

    <p class="welcome__hint">
      下一步继续任务二：景点与讲解词的增删改、上下架、排序与图片上传。契约见
      <code>docs/01-任务与接口速查.md</code>，手写步骤见 <code>docs/02-开发实战指南.md</code>。
    </p>

    <!-- 景点详情弹窗：含讲解词列表 -->
    <el-dialog v-model="detailVisible" :title="detail?.name || '景点详情'" width="640px">
      <div v-if="detailLoading" class="detail-loading">正在加载详情…</div>
      <template v-else-if="detail">
        <p class="detail-summary">{{ detail.summary }}</p>
        <el-descriptions :column="2" size="small" border class="detail-desc">
          <el-descriptions-item label="地区">{{ detail.district }}</el-descriptions-item>
          <el-descriptions-item label="类别">{{ detail.category }}</el-descriptions-item>
          <el-descriptions-item label="地址" :span="2">{{ detail.address }}</el-descriptions-item>
          <el-descriptions-item label="开放时间">{{ detail.open_time }}</el-descriptions-item>
          <el-descriptions-item label="门票">{{ detail.ticket }}</el-descriptions-item>
          <el-descriptions-item label="经度">{{ detail.lng }}</el-descriptions-item>
          <el-descriptions-item label="纬度">{{ detail.lat }}</el-descriptions-item>
        </el-descriptions>
        <h3 class="detail-subtitle">讲解词（{{ detail.guides?.length || 0 }}）</h3>
        <el-collapse v-if="detail.guides?.length">
          <el-collapse-item
            v-for="guide in detail.guides"
            :key="guide.id"
            :title="guide.title"
            :name="guide.id"
          >
            <p class="guide-content">{{ guide.content }}</p>
            <p class="guide-source">来源：{{ guide.source || '—' }}</p>
          </el-collapse-item>
        </el-collapse>
        <el-empty v-else description="暂无讲解词" :image-size="60" />
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { fetchHealth, fetchStats, fetchSpots, fetchSpot } from '../../api'

const healthState = ref('loading')
const healthInfo = ref(null)
const healthError = ref('')
const stats = ref({ spots: null, published: null, recommended: null, guides: null })
const spots = ref([])
const spotTotal = ref(0)
const spotsLoading = ref(false)

const statCards = [
  { key: 'spots', label: '景点总数' },
  { key: 'published', label: '已上架' },
  { key: 'recommended', label: '推荐景点' },
  { key: 'guides', label: '讲解词' }
]

const healthTitle = computed(() => {
  if (healthState.value === 'loading') return '正在探测后端 /api/health …'
  if (healthState.value === 'ok') return '后端与 MySQL 已连通（db: ok）'
  if (healthState.value === 'degraded') return '后端已启动，但 MySQL 未连通（db: error）'
  return '无法连接到后端 /api/health'
})

const healthDetail = computed(() => {
  if (healthState.value === 'loading') return '请求会经过 Vite 代理转发到 127.0.0.1:5000。'
  if (healthState.value === 'ok') {
    return `服务版本 ${healthInfo.value?.version || 'starter'}；任务一环境判据已达成。`
  }
  if (healthState.value === 'degraded') {
    return '请检查 MySQL 服务是否已启动、apps/server/.env 里的 DB_* 配置是否正确，改完重启后端。'
  }
  const suffix = healthError.value ? `（返回：${healthError.value}）` : ''
  return `请先在根目录执行 uv run python apps/server/run.py，确认 5000 端口已监听${suffix}。`
})

async function checkHealth() {
  healthState.value = 'loading'
  healthError.value = ''
  try {
    const data = await fetchHealth()
    healthInfo.value = data
    healthState.value = data?.db === 'ok' ? 'ok' : 'degraded'
  } catch (err) {
    healthInfo.value = null
    healthError.value = err?.message || ''
    healthState.value = 'error'
  }
}

async function loadStats() {
  try {
    stats.value = await fetchStats()
  } catch {
    // 错误提示已由 request.js 统一弹出
  }
}

async function loadSpots() {
  spotsLoading.value = true
  try {
    const data = await fetchSpots({ page: 1, page_size: 50 })
    spots.value = data?.list || []
    spotTotal.value = data?.total || 0
  } catch {
    // 错误提示已由 request.js 统一弹出
  } finally {
    spotsLoading.value = false
  }
}

const detailVisible = ref(false)
const detail = ref(null)
const detailLoading = ref(false)

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await fetchSpot(row.id)
  } catch {
    // 错误提示已由 request.js 统一弹出
  } finally {
    detailLoading.value = false
  }
}

onMounted(() => {
  checkHealth()
  loadStats()
  loadSpots()
})
</script>

<style scoped>
.welcome {
  max-width: 1080px;
  padding: 40px 48px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.welcome__eyebrow {
  margin-bottom: 12px;
  color: var(--color-secondary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.18em;
}

h1 {
  color: var(--color-primary);
  font-family: "Songti SC", "STSong", serif;
  font-size: 32px;
}

.welcome__lead {
  max-width: 760px;
  margin-top: 14px;
  color: var(--color-muted);
  font-size: 15px;
  line-height: 1.8;
}

.health-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 22px;
  padding: 14px 20px;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: #fbf8f1;
}

.health-bar.is-ok {
  border-color: #b7e4c7;
  background: #f2fbf5;
}

.health-bar.is-degraded {
  border-color: #f4d38c;
  background: #fffaf0;
}

.health-bar.is-error {
  border-color: #f3b5ad;
  background: #fff5f4;
}

.health-bar__main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.health-bar__dot {
  flex-shrink: 0;
  width: 10px;
  height: 10px;
  margin-top: 6px;
  border-radius: 50%;
  background: #9ca3af;
}

.health-bar.is-ok .health-bar__dot {
  background: #2a9d8f;
}

.health-bar.is-degraded .health-bar__dot {
  background: #d97706;
}

.health-bar.is-error .health-bar__dot {
  background: #dc2626;
}

.health-bar__main strong {
  color: var(--color-primary);
  font-size: 14px;
}

.health-bar__main p {
  margin-top: 4px;
  color: var(--color-muted);
  font-size: 13px;
  line-height: 1.6;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-top: 22px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 18px 20px;
  background: #fbf8f1;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

.stat-card__value {
  color: var(--color-primary);
  font-size: 30px;
  font-weight: 700;
  line-height: 1;
}

.stat-card__label {
  color: var(--color-muted);
  font-size: 13px;
}

.spot-panel {
  margin-top: 26px;
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

.spot-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.spot-panel__head h2 {
  margin: 0;
  color: var(--color-primary);
  font-size: 18px;
}

.spot-panel__head p {
  margin-top: 4px;
  color: var(--color-muted);
  font-size: 12px;
}

.spot-table {
  cursor: pointer;
}

.cell-spot {
  display: flex;
  align-items: center;
  gap: 12px;
}

.cell-thumb {
  flex-shrink: 0;
  width: 46px;
  height: 46px;
  border-radius: 6px;
  background: #eee8dc;
}

.cell-spot strong {
  color: var(--color-primary);
  font-size: 14px;
}

.cell-spot p {
  margin-top: 2px;
  color: var(--color-muted);
  font-size: 12px;
}

.tag-recommend {
  margin-left: 8px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--color-accent);
  color: #fff;
  font-size: 11px;
}

.detail-summary {
  color: var(--color-muted);
  line-height: 1.7;
  margin-bottom: 16px;
}

.detail-desc {
  margin-bottom: 20px;
}

.detail-subtitle {
  margin: 8px 0 12px;
  color: var(--color-primary);
  font-size: 15px;
}

.guide-content {
  color: var(--color-muted);
  line-height: 1.8;
  white-space: pre-line;
}

.guide-source {
  margin-top: 8px;
  color: var(--color-secondary);
  font-size: 12px;
}

.detail-loading {
  padding: 40px;
  text-align: center;
  color: var(--color-muted);
}

code {
  padding: 2px 6px;
  background: #eee8dc;
  border-radius: 4px;
  color: var(--color-primary);
}

.welcome__hint {
  margin-top: 22px;
  color: var(--color-muted);
  font-size: 13px;
  line-height: 1.8;
}
</style>
