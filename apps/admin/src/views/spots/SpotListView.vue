<!--
  SpotListView.vue：景点管理页（任务二）。

  职责：景点列表（含下架）的搜索/筛选/分页、新增/编辑弹窗、图片上传、上下架、排序、删除。
  依赖：api/index.js 的管理端景点请求函数、Element Plus 表格/表单/弹窗/上传。
  被谁依赖：router 的 /spots 渲染，外层是 AdminLayout。

  关键约定：
  - 删除遇到 409 时读 err.data 展示各子表关联条数（后端返回）。
  - 上下架/排序成功后才更新本地状态，避免界面与库不一致。
  - 图片上传走 /api/admin/upload，拿到 url 回填表单，不落绝对路径。
-->
<template>
  <div class="spot-manage">
    <div class="page-head">
      <div>
        <h1>景点管理</h1>
        <p>共 {{ total }} 个景点 · 含下架</p>
      </div>
      <el-button type="primary" @click="openCreate">新增景点</el-button>
    </div>

    <!-- 搜索与筛选 -->
    <el-form :inline="true" class="filter-bar" @submit.prevent>
      <el-form-item label="关键词">
        <el-input v-model="filters.keyword" placeholder="名称/简介" clearable @keyup.enter="load" />
      </el-form-item>
      <el-form-item label="地区">
        <el-input v-model="filters.district" placeholder="如 洛江区" clearable @keyup.enter="load" />
      </el-form-item>
      <el-form-item label="状态">
        <el-select v-model="filters.status" clearable placeholder="全部" style="width: 110px">
          <el-option label="上架" :value="1" />
          <el-option label="下架" :value="0" />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="load">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows" size="small" border>
      <el-table-column label="ID" prop="id" width="70" />
      <el-table-column label="景点" min-width="180">
        <template #default="{ row }">
          <div class="cell-spot">
            <el-image v-if="row.image" :src="row.image" class="cell-thumb" fit="cover" />
            <div>
              <strong>{{ row.name }}</strong>
              <p>{{ row.district }} · {{ row.category }}</p>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90" align="center">
        <template #default="{ row }">
          <el-switch
            :model-value="row.status === 1"
            active-text="上架"
            inactive-text="下架"
            @change="(val) => toggleStatus(row, val)"
          />
        </template>
      </el-table-column>
      <el-table-column label="推荐" width="70" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.is_recommend" type="success" size="small">是</el-tag>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column label="排序" width="120">
        <template #default="{ row }">
          <el-input-number
            :model-value="row.sort_order"
            :min="0"
            size="small"
            controls-position="right"
            @change="(val) => changeSort(row, val)"
          />
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><span v-if="!loading">暂无景点</span></template>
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

    <!-- 新增/编辑弹窗 -->
    <el-dialog
      v-model="formVisible"
      :title="editingId ? '编辑景点' : '新增景点'"
      width="640px"
      :close-on-click-modal="false"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="84px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="景点名称" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="类别" prop="category">
              <el-input v-model="form.category" placeholder="如 桥梁" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="地区" prop="district">
              <el-input v-model="form.district" placeholder="如 洛江区" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="经度" prop="lng">
              <el-input-number v-model="form.lng" :precision="6" :step="0.1" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="纬度" prop="lat">
              <el-input-number v-model="form.lat" :precision="6" :step="0.1" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="简介" prop="summary">
          <el-input v-model="form.summary" type="textarea" :rows="2" placeholder="一句话简介" />
        </el-form-item>
        <el-form-item label="地址">
          <el-input v-model="form.address" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="开放时间">
              <el-input v-model="form.open_time" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="门票">
              <el-input v-model="form.ticket" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="封面图">
          <el-upload
            class="cover-upload"
            :action="uploadUrl"
            :headers="uploadHeaders"
            name="file"
            :show-file-list="false"
            :on-success="handleUploadSuccess"
            :before-upload="beforeUpload"
          >
            <el-image v-if="form.image" :src="form.image" class="cover-preview" fit="cover" />
            <div v-else class="cover-placeholder">点击上传封面</div>
          </el-upload>
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="状态">
              <el-select v-model="form.status">
                <el-option label="上架" :value="1" />
                <el-option label="下架" :value="0" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="推荐">
              <el-switch v-model="form.is_recommend" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="排序">
              <el-input-number v-model="form.sort_order" :min="0" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { API } from '@haisi/starter-contracts'
import { TOKEN_KEY } from '../../utils/request'
import {
  fetchAdminSpots, createSpot, updateSpot, deleteSpot, setSpotStatus, setSpotSort
} from '../../api'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const filters = reactive({ keyword: '', district: '', status: null })
const pagination = reactive({ page: 1, page_size: 10 })

async function load() {
  loading.value = true
  try {
    const data = await fetchAdminSpots({
      ...filters,
      page: pagination.page,
      page_size: pagination.page_size
    })
    rows.value = data?.list || []
    total.value = data?.total || 0
  } catch {
    // request.js 已提示
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.keyword = ''
  filters.district = ''
  filters.status = null
  pagination.page = 1
  load()
}

async function toggleStatus(row, val) {
  try {
    await setSpotStatus(row.id, val ? 1 : 0)
    row.status = val ? 1 : 0
    ElMessage.success('状态已更新')
  } catch {
    // 失败时不改本地状态，表格会回弹到原值
  }
}

async function changeSort(row, val) {
  if (val == null || val === row.sort_order) return
  try {
    await setSpotSort(row.id, val)
    row.sort_order = val
  } catch {
    // 失败保持原值
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除景点「${row.name}」吗？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteSpot(row.id)
    ElMessage.success('已删除')
    load()
  } catch (err) {
    // 409 时后端 data 带各子表关联计数
    if (err?.code === 409 && err.data) {
      const parts = Object.entries(err.data)
        .filter(([, n]) => n > 0)
        .map(([key, n]) => `${key}(${n})`)
      ElMessageBox.alert(`该景点存在关联数据：${parts.join('、')}，请先清理。`, '无法删除', { type: 'warning' })
    }
  }
}

// ---------- 表单 ----------
const formVisible = ref(false)
const submitting = ref(false)
const editingId = ref(null)
const formRef = ref(null)
const form = reactive(emptyForm())

function emptyForm() {
  return {
    name: '', category: '', district: '', lng: 118.5, lat: 24.8,
    address: '', open_time: '', ticket: '', image: '', summary: '',
    description: '', status: 1, is_recommend: false, sort_order: 0
  }
}

const rules = {
  name: [{ required: true, message: '请输入景点名称', trigger: 'blur' }],
  category: [{ required: true, message: '请输入类别', trigger: 'blur' }],
  district: [{ required: true, message: '请输入地区', trigger: 'blur' }],
  lng: [{ required: true, message: '请输入经度', trigger: 'blur' }],
  lat: [{ required: true, message: '请输入纬度', trigger: 'blur' }],
  summary: [{ required: true, message: '请输入简介', trigger: 'blur' }]
}

function openCreate() {
  editingId.value = null
  formVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, emptyForm(), {
    ...row,
    is_recommend: Boolean(row.is_recommend)
  })
  formVisible.value = true
}

function resetForm() {
  Object.assign(form, emptyForm())
  editingId.value = null
  formRef.value?.clearValidate()
}

const uploadUrl = `${import.meta.env.VITE_API_BASE || '/api'}${API.adminUpload}`
const uploadHeaders = { Authorization: `Bearer ${localStorage.getItem(TOKEN_KEY) || ''}` }

function beforeUpload(file) {
  const ok = ['image/jpeg', 'image/png', 'image/webp'].includes(file.type)
  if (!ok) ElMessage.error('仅支持 jpg/png/webp 图片')
  return ok
}

function handleUploadSuccess(res) {
  // request 拦截器在 el-upload 里不生效，这里拿到的是后端原始 { code, data }
  if (res?.code === 0) {
    form.image = res.data.url
    ElMessage.success('封面上传成功')
  } else {
    ElMessage.error(res?.message || '上传失败')
  }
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
    const payload = { ...form, is_recommend: form.is_recommend ? 1 : 0 }
    if (editingId.value) {
      await updateSpot(editingId.value, payload)
      ElMessage.success('已更新')
    } else {
      await createSpot(payload)
      ElMessage.success('已新增')
    }
    formVisible.value = false
    load()
  } catch {
    // 错误已提示
  } finally {
    submitting.value = false
  }
}

load()
</script>

<style scoped>
.spot-manage {
  max-width: 1180px;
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
.cell-spot {
  display: flex;
  align-items: center;
  gap: 10px;
}
.cell-thumb {
  width: 40px;
  height: 40px;
  border-radius: 4px;
  background: #eee8dc;
}
.cell-spot strong {
  color: var(--color-primary);
  font-size: 13px;
}
.cell-spot p {
  margin: 2px 0 0;
  color: var(--color-muted);
  font-size: 12px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
.cover-upload :deep(.el-upload) {
  border: 1px dashed var(--color-border);
  border-radius: 6px;
  cursor: pointer;
}
.cover-preview,
.cover-placeholder {
  width: 120px;
  height: 80px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-muted);
  font-size: 12px;
}
</style>
