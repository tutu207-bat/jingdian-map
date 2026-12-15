<!--
  UserListView.vue：用户管理页（任务三）。

  职责：游客设备用户列表（脱敏设备号）的搜索/状态筛选/分页、启停开关。
  依赖：api/index.js 的 fetchAdminUsers / setUserStatus、Element Plus。
  被谁依赖：router 的 /users 渲染。
-->
<template>
  <div class="user-manage">
    <div class="page-head">
      <div>
        <h1>用户管理</h1>
        <p>共 {{ total }} 位游客 · 设备号已脱敏</p>
      </div>
    </div>

    <el-form :inline="true" class="filter-bar" @submit.prevent>
      <el-form-item label="关键词">
        <el-input
          v-model="filters.keyword"
          placeholder="昵称/设备号"
          clearable
          @keyup.enter="load"
        />
      </el-form-item>
      <el-form-item label="状态">
        <el-select v-model="filters.status" clearable placeholder="全部" style="width: 120px">
          <el-option label="启用" :value="1" />
          <el-option label="停用" :value="0" />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="load">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-alert
      type="info"
      :closable="false"
      show-icon
      title="停用后该游客的写操作（改资料、收藏、打卡）返回 403，但仍可正常浏览（读返回 200）。"
      class="tip"
    />

    <el-table v-loading="loading" :data="rows" size="small" border>
      <el-table-column label="ID" prop="id" width="80" />
      <el-table-column label="昵称" prop="nickname" min-width="140" />
      <el-table-column label="设备号" prop="device_id" min-width="160" />
      <el-table-column label="头像" width="80">
        <template #default="{ row }">
          <el-avatar v-if="row.avatar" :src="row.avatar" :size="30" />
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="row.status === 1 ? 'success' : 'danger'" size="small">
            {{ row.status === 1 ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="注册时间" prop="create_time" width="170" />
      <el-table-column label="最近活跃" prop="last_active_time" width="170" />
      <el-table-column label="操作" width="120" align="center" fixed="right">
        <template #default="{ row }">
          <el-switch
            :model-value="row.status === 1"
            active-text="启用"
            inactive-text="停用"
            @change="(val) => toggleStatus(row, val)"
          />
        </template>
      </el-table-column>
      <template #empty><span v-if="!loading">暂无用户</span></template>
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
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fetchAdminUsers, setUserStatus } from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const filters = reactive({ keyword: '', status: '' })
const pagination = reactive({ page: 1, page_size: 10 })

async function load() {
  loading.value = true
  try {
    const params = { ...pagination }
    if (filters.keyword) params.keyword = filters.keyword
    if (filters.status !== '' && filters.status !== null) params.status = filters.status
    const { data } = await fetchAdminUsers(params)
    rows.value = data.list
    total.value = data.total
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.keyword = ''
  filters.status = ''
  pagination.page = 1
  load()
}

async function toggleStatus(row, val) {
  const status = val ? 1 : 0
  try {
    await ElMessageBox.confirm(
      `确定要${status === 1 ? '启用' : '停用'}用户「${row.nickname}」吗？`,
      '提示',
      { type: 'warning' }
    )
    await setUserStatus(row.id, status)
    ElMessage.success('已更新')
    load()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error?.message || '操作失败')
  }
}

onMounted(load)
</script>

<style scoped>
.user-manage { padding: 4px; }
.page-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.page-head h1 { margin: 0; font-size: 20px; color: #0b3c5d; }
.page-head p { margin: 4px 0 0; color: #8a94a6; font-size: 13px; }
.filter-bar { background: #fff; padding: 14px 16px 0; border-radius: 10px; margin-bottom: 12px; }
.tip { margin-bottom: 12px; }
.pager { display: flex; justify-content: flex-end; margin-top: 16px; }
</style>
