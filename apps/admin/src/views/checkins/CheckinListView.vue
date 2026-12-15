<!--
  CheckinListView.vue：打卡记录管理页（任务三）。

  职责：打卡列表（景点/日期区间/关键词筛选）与 CSV 导出（复用同一筛选条件）。
  依赖：api/index.js 的 fetchAdminCheckins / exportCheckins、utils/request.js 的 downloadResponse。
  被谁依赖：router 的 /checkins 渲染。
-->
<template>
  <div class="checkin-manage">
    <div class="page-head">
      <div>
        <h1>打卡记录</h1>
        <p>共 {{ total }} 条打卡 · 距离由后端实算，前端提交的位置仅供参考</p>
      </div>
      <el-button type="success" :loading="exporting" @click="doExport">导出 CSV</el-button>
    </div>

    <el-form :inline="true" class="filter-bar" @submit.prevent>
      <el-form-item label="景点">
        <el-select
          v-model="filters.spot_id"
          clearable
          filterable
          placeholder="全部景点"
          style="width: 170px"
        >
          <el-option v-for="s in spotOptions" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="日期">
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          value-format="YYYY-MM-DD"
          range-separator="至"
          start-placeholder="开始"
          end-placeholder="结束"
        />
      </el-form-item>
      <el-form-item label="关键词">
        <el-input v-model="filters.keyword" placeholder="昵称/设备号/景点" clearable @keyup.enter="load" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="load">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows" size="small" border>
      <el-table-column label="ID" prop="id" width="80" />
      <el-table-column label="游客" prop="nickname" min-width="120" />
      <el-table-column label="设备号" prop="device_id" min-width="150" />
      <el-table-column label="景点" prop="spot_name" min-width="130" />
      <el-table-column label="距离(米)" prop="distance_m" width="100" align="right" />
      <el-table-column label="半径(米)" prop="radius_m" width="100" align="right" />
      <el-table-column label="是否达标" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="row.distance_m <= row.radius_m ? 'success' : 'danger'" size="small">
            {{ row.distance_m <= row.radius_m ? '达标' : '超距' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="打卡时间" prop="checkin_time" width="170" />
      <template #empty><span v-if="!loading">暂无打卡记录</span></template>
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
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchAdminCheckins, exportCheckins, fetchAdminSpots } from '../../api'
import { downloadResponse } from '../../utils/request'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const exporting = ref(false)
const spotOptions = ref([])
const dateRange = ref([])
const filters = reactive({ spot_id: '', keyword: '' })
const pagination = reactive({ page: 1, page_size: 10 })

// 列表与导出共用同一份筛选参数，保证导出内容与当前查询一致
const exportParams = computed(() => {
  const params = {}
  if (filters.spot_id !== '' && filters.spot_id !== null) params.spot_id = filters.spot_id
  if (filters.keyword) params.keyword = filters.keyword
  if (dateRange.value?.length === 2) {
    params.start_date = dateRange.value[0]
    params.end_date = dateRange.value[1]
  }
  return params
})

async function load() {
  loading.value = true
  try {
    const { data } = await fetchAdminCheckins({ ...pagination, ...exportParams.value })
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
  filters.keyword = ''
  dateRange.value = []
  pagination.page = 1
  load()
}

async function doExport() {
  exporting.value = true
  try {
    const res = await exportCheckins(exportParams.value)
    const name = downloadResponse(res, 'checkins.csv')
    ElMessage.success(`已导出 ${name}`)
  } catch (error) {
    // request.js 已把 Blob 错体解成 Error，这里直接读 message，不访问 err.response
    ElMessage.error(error?.message || '导出失败')
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  load()
  loadSpots()
})
</script>

<style scoped>
.checkin-manage { padding: 4px; }
.page-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.page-head h1 { margin: 0; font-size: 20px; color: #0b3c5d; }
.page-head p { margin: 4px 0 0; color: #8a94a6; font-size: 13px; }
.filter-bar { background: #fff; padding: 14px 16px 0; border-radius: 10px; margin-bottom: 12px; }
.pager { display: flex; justify-content: flex-end; margin-top: 16px; }
</style>
