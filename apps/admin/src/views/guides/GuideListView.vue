<!--
  GuideListView.vue：讲解词管理页（任务二）。

  职责：讲解词列表（附景点名）的搜索/按景点筛选/分页、新增/编辑弹窗、删除。
  依赖：api/index.js 的讲解词请求函数、景点列表（供下拉选择）、Element Plus 组件。
  被谁依赖：router 的 /guides 渲染。
-->
<template>
  <div class="guide-manage">
    <div class="page-head">
      <div>
        <h1>讲解词管理</h1>
        <p>共 {{ total }} 条讲解词</p>
      </div>
      <el-button type="primary" @click="openCreate">新增讲解词</el-button>
    </div>

    <el-form :inline="true" class="filter-bar" @submit.prevent>
      <el-form-item label="关键词">
        <el-input v-model="filters.keyword" placeholder="标题/内容" clearable @keyup.enter="load" />
      </el-form-item>
      <el-form-item label="景点">
        <el-select
          v-model="filters.spot_id"
          clearable
          filterable
          placeholder="全部景点"
          style="width: 180px"
        >
          <el-option v-for="s in spotOptions" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="load">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows" size="small" border>
      <el-table-column label="ID" prop="id" width="70" />
      <el-table-column label="景点" prop="spot_name" width="140" />
      <el-table-column label="标题" prop="title" min-width="160" show-overflow-tooltip />
      <el-table-column label="内容" prop="content" min-width="300" show-overflow-tooltip />
      <el-table-column label="来源" prop="source" width="180" show-overflow-tooltip />
      <el-table-column label="排序" prop="sort_order" width="80" align="center" />
      <el-table-column label="操作" width="140" align="center" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><span v-if="!loading">暂无讲解词</span></template>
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

    <el-dialog
      v-model="formVisible"
      :title="editingId ? '编辑讲解词' : '新增讲解词'"
      width="600px"
      :close-on-click-modal="false"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="76px">
        <el-form-item label="景点" prop="spot_id">
          <el-select v-model="form.spot_id" filterable placeholder="选择景点" style="width: 100%">
            <el-option v-for="s in spotOptions" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题" prop="title">
          <el-input v-model="form.title" placeholder="讲解词标题" />
        </el-form-item>
        <el-form-item label="内容" prop="content">
          <el-input v-model="form.content" type="textarea" :rows="5" placeholder="讲解词正文" />
        </el-form-item>
        <el-form-item label="来源" prop="source">
          <el-input v-model="form.source" placeholder="如 泉州海外交通史博物馆公开资料" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  fetchAdminGuides, createGuide, updateGuide, deleteGuide, fetchAdminSpots
} from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const spotOptions = ref([])
const filters = reactive({ keyword: '', spot_id: null })
const pagination = reactive({ page: 1, page_size: 10 })

async function load() {
  loading.value = true
  try {
    const params = { ...filters, page: pagination.page, page_size: pagination.page_size }
    if (params.spot_id == null) delete params.spot_id
    const data = await fetchAdminGuides(params)
    rows.value = data?.list || []
    total.value = data?.total || 0
  } catch {
    // 已提示
  } finally {
    loading.value = false
  }
}

async function loadSpots() {
  try {
    const data = await fetchAdminSpots({ page: 1, page_size: 100 })
    spotOptions.value = data?.list || []
  } catch {
    // 已提示
  }
}

function resetFilters() {
  filters.keyword = ''
  filters.spot_id = null
  pagination.page = 1
  load()
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除讲解词「${row.title}」吗？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteGuide(row.id)
    ElMessage.success('已删除')
    load()
  } catch {
    // 已提示
  }
}

const formVisible = ref(false)
const submitting = ref(false)
const editingId = ref(null)
const formRef = ref(null)
const form = reactive(emptyForm())

function emptyForm() {
  return { spot_id: null, title: '', content: '', source: '', sort_order: 0 }
}

const rules = {
  spot_id: [{ required: true, message: '请选择景点', trigger: 'change' }],
  title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
  content: [{ required: true, message: '请输入内容', trigger: 'blur' }],
  source: [{ required: true, message: '请输入来源', trigger: 'blur' }]
}

function openCreate() {
  editingId.value = null
  formVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, emptyForm(), {
    spot_id: row.spot_id,
    title: row.title,
    content: row.content,
    source: row.source,
    sort_order: row.sort_order
  })
  formVisible.value = true
}

function resetForm() {
  Object.assign(form, emptyForm())
  editingId.value = null
  formRef.value?.clearValidate()
}

async function submit() {
  if (submitting.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  submitting.value = true
  try {
    const payload = { ...form }
    if (editingId.value) {
      await updateGuide(editingId.value, payload)
      ElMessage.success('已更新')
    } else {
      await createGuide(payload)
      ElMessage.success('已新增')
    }
    formVisible.value = false
    load()
  } catch {
    // 已提示
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  loadSpots()
  load()
})
</script>

<style scoped>
.guide-manage {
  max-width: 1280px;
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}
.page-head h1 {
  margin: 0;
  font-family: "Songti SC", "STSong", serif;
  font-size: 26px;
  color: var(--color-primary);
}
.page-head p {
  margin: 4px 0 0;
  color: var(--color-muted);
  font-size: 13px;
}
.filter-bar {
  margin-bottom: 8px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
