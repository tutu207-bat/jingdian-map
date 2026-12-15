<!--
  AiLogListView.vue：AI 问答日志管理页（任务四）。

  职责：问答日志分页列表（景点/差评/关键词筛选）、详情弹窗（完整问答与错误摘要）、标差评。
  依赖：api/index.js 的 fetchAiLogs / getAiLog / markAiLogBad / fetchAdminSpots。
  被谁依赖：router 的 /ai-logs 渲染。
-->
<template>
  <div class="ai-log-manage">
    <div class="page-head">
      <div>
        <h1>AI 问答日志</h1>
        <p>共 {{ total }} 条问答 · 失败与差评记录可用于复核提示词与资料质量</p>
      </div>
      <el-tag type="info" effect="plain">差评 {{ badCount }} 条</el-tag>
    </div>

    <el-form :inline="true" class="filter-bar" @submit.prevent>
      <el-form-item label="景点">
        <el-select v-model="filters.spot_id" clearable filterable placeholder="全部景点" style="width: 170px">
          <el-option v-for="s in spotOptions" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="评价">
        <el-select v-model="filters.is_bad" clearable placeholder="全部" style="width: 110px">
          <el-option label="仅差评" :value="1" />
          <el-option label="仅正常" :value="0" />
        </el-select>
      </el-form-item>
      <el-form-item label="关键词">
        <el-input v-model="filters.keyword" placeholder="问题/答案/昵称/设备号" clearable @keyup.enter="load" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="load">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows" size="small" border>
      <el-table-column label="ID" prop="id" width="70" />
      <el-table-column label="游客" prop="nickname" min-width="110" />
      <el-table-column label="景点" prop="spot_name" min-width="120">
        <template #default="{ row }">{{ row.spot_name || '通用问答' }}</template>
      </el-table-column>
      <el-table-column label="提问" prop="question" min-width="200" show-overflow-tooltip />
      <el-table-column label="回答" prop="answer" min-width="220" show-overflow-tooltip>
        <template #default="{ row }">
          <span :class="{ 'answer-error': row.error_msg }">
            {{ row.answer || (row.error_msg ? '（生成失败）' : '—') }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="模型" prop="model" min-width="120" show-overflow-tooltip />
      <el-table-column label="评价" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_bad ? 'danger' : 'success'" size="small">
            {{ row.is_bad ? '差评' : '正常' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="时间" prop="create_time" width="165" />
      <el-table-column label="操作" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
          <el-button link :type="row.is_bad ? 'success' : 'danger'" size="small" @click="toggleBad(row)">
            {{ row.is_bad ? '取消差评' : '标差评' }}
          </el-button>
        </template>
      </el-table-column>
      <template #empty><span v-if="!loading">暂无问答记录</span></template>
    </el-table>

    <div class="pager">
      <el-pagination
        background
        layout="prev, pager, next, total"
        :page-size="pagination.page_size"
        :total="total"
        :current-page="pagination.page"
        @current-change="(p) => { pagination.page = p; load() }"
      />
    </div>

    <el-dialog v-model="detailVisible" title="问答详情" width="640px">
      <div v-if="detail" class="detail-body">
        <div class="detail-meta">
          <el-tag size="small">#{{ detail.id }}</el-tag>
          <el-tag size="small" type="info">{{ detail.model || '—' }}</el-tag>
          <span class="detail-time">{{ detail.create_time }}</span>
        </div>
        <div class="qa-block">
          <div class="qa-label">游客提问</div>
          <div class="qa-content">{{ detail.question }}</div>
        </div>
        <div class="qa-block">
          <div class="qa-label">导游回答</div>
          <div class="qa-content answer">{{ detail.answer || '（无回答）' }}</div>
        </div>
        <div v-if="detail.error_msg" class="qa-block">
          <div class="qa-label">错误摘要（脱敏）</div>
          <div class="qa-content error">{{ detail.error_msg }}</div>
        </div>
        <div class="detail-meta">
          <span>设备：{{ detail.device_id || '—' }}</span>
          <span>景点：{{ detail.spot_name || '通用问答' }}</span>
          <span>会话：{{ detail.conversation_id }}</span>
        </div>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchAiLogs, getAiLog, markAiLogBad, fetchAdminSpots } from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const spotOptions = ref([])
const filters = reactive({ spot_id: '', is_bad: '', keyword: '' })
const pagination = reactive({ page: 1, page_size: 10 })
const detailVisible = ref(false)
const detail = ref(null)

const badCount = computed(() => rows.value.filter((r) => r.is_bad).length)

const queryParams = computed(() => {
  const params = {}
  if (filters.spot_id !== '' && filters.spot_id !== null) params.spot_id = filters.spot_id
  if (filters.is_bad !== '' && filters.is_bad !== null) params.is_bad = filters.is_bad
  if (filters.keyword) params.keyword = filters.keyword
  return params
})

async function load() {
  loading.value = true
  try {
    const { data } = await fetchAiLogs({ ...pagination, ...queryParams.value })
    rows.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function loadSpots() {
  try {
    const { data } = await fetchAdminSpots({ page: 1, page_size: 100 })
    spotOptions.value = data.list
  } catch {
    spotOptions.value = []
  }
}

function resetFilters() {
  filters.spot_id = ''
  filters.is_bad = ''
  filters.keyword = ''
  pagination.page = 1
  load()
}

async function openDetail(row) {
  try {
    const { data } = await getAiLog(row.id)
    detail.value = data
    detailVisible.value = true
  } catch {
    ElMessage.error('加载详情失败')
  }
}

async function toggleBad(row) {
  try {
    const { data } = await markAiLogBad(row.id, !row.is_bad)
    row.is_bad = data.is_bad
    ElMessage.success(data.is_bad ? '已标为差评' : '已取消差评')
  } catch {
    ElMessage.error('操作失败')
  }
}

onMounted(() => {
  load()
  loadSpots()
})
</script>

<style scoped>
.ai-log-manage { padding: 4px; }
.page-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.page-head h1 { margin: 0; font-size: 20px; color: #0b3c5d; }
.page-head p { margin: 4px 0 0; color: #8a94a6; font-size: 13px; }
.filter-bar { background: #fff; padding: 14px 16px 0; border-radius: 10px; margin-bottom: 12px; }
.pager { display: flex; justify-content: flex-end; margin-top: 16px; }
.answer-error { color: #c45656; }
.detail-body { display: flex; flex-direction: column; gap: 12px; }
.detail-meta { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; color: #8a94a6; font-size: 12px; }
.detail-time { margin-left: auto; }
.qa-block { background: #f7f9fc; border-radius: 8px; padding: 10px 12px; }
.qa-label { font-size: 12px; color: #0b3c5d; font-weight: 600; margin-bottom: 6px; }
.qa-content { font-size: 13px; line-height: 1.7; white-space: pre-wrap; word-break: break-all; }
.qa-content.answer { color: #374151; }
.qa-content.error { color: #c45656; }
</style>
