<!--
  pages/mine/mine.vue：用户端"我的"（任务三）。

  职责：设备用户资料展示与编辑（昵称/头像）、我的收藏、我的打卡三个切换区。
  依赖：src/api/user.js 的 getMe/updateMe/getFavorites/getMyCheckins；utils/device.js 的 maskDeviceId。
  跨端：只用内置组件，H5 与小程序共用。
-->

<template>
  <view class="page">
    <!-- 用户卡片 -->
    <view class="profile">
      <view class="avatar">{{ (user.nickname || '游').slice(0, 1) }}</view>
      <view class="profile-main">
        <view class="nickname-row">
          <text class="nickname">{{ user.nickname || '海丝游客' }}</text>
          <text class="edit-btn" @click="openEdit">编辑</text>
        </view>
        <text class="device">设备号 {{ maskedDevice }}</text>
      </view>
    </view>

    <!-- 分段切换 -->
    <view class="tabs">
      <text class="tab" :class="{ active: tab === 'favorites' }" @click="switchTab('favorites')">
        我的收藏（{{ favTotal }}）
      </text>
      <text class="tab" :class="{ active: tab === 'checkins' }" @click="switchTab('checkins')">
        我的打卡（{{ checkinTotal }}）
      </text>
    </view>

    <!-- 收藏列表 -->
    <view v-if="tab === 'favorites'" class="list">
      <view
        v-for="item in favorites"
        :key="item.spot_id"
        class="fav-card"
        @click="goDetail(item.spot_id)"
      >
        <image class="fav-cover" :src="item.image" mode="aspectFill" />
        <view class="fav-body">
          <text class="fav-name">{{ item.spot_name }}</text>
          <text class="fav-summary">{{ item.summary }}</text>
          <text class="fav-meta">{{ item.district }} · 收藏于 {{ item.create_time }}</text>
        </view>
      </view>
      <view v-if="!loading && favorites.length === 0" class="state">还没有收藏，去景点页逛逛吧</view>
    </view>

    <!-- 打卡列表 -->
    <view v-else class="list">
      <view v-for="item in checkins" :key="item.id" class="checkin-card">
        <view class="checkin-head">
          <text class="checkin-spot">{{ item.spot_name }}</text>
          <text class="checkin-dist" :class="{ far: item.distance_m > item.radius_m }">
            {{ item.distance_m }} m
          </text>
        </view>
        <text class="checkin-time">{{ item.checkin_time }}</text>
      </view>
      <view v-if="!loading && checkins.length === 0" class="state">还没有打卡记录，去景点看看吧</view>
    </view>

    <!-- 编辑昵称弹层 -->
    <view v-if="editVisible" class="mask" @click="editVisible = false">
      <view class="dialog" @click.stop>
        <text class="dialog-title">编辑资料</text>
        <input class="input" v-model="draftNickname" placeholder="输入昵称" maxlength="50" />
        <view class="dialog-actions">
          <text class="btn" @click="editVisible = false">取消</text>
          <text class="btn primary" @click="saveProfile">保存</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { getMe, updateMe, getFavorites, getMyCheckins } from '../../api/user'
import { maskDeviceId } from '../../utils/device'

const user = ref({ nickname: '海丝游客', device_id: '' })
const maskedDevice = computed(() => maskDeviceId(user.value.device_id))
const tab = ref('favorites')
const favorites = ref([])
const checkins = ref([])
const favTotal = ref(0)
const checkinTotal = ref(0)
const loading = ref(false)
const editVisible = ref(false)
const draftNickname = ref('')

onShow(() => {
  loadProfile()
  loadList()
})

function loadProfile() {
  getMe().then((data) => { user.value = data }).catch(() => {})
}

async function loadList() {
  loading.value = true
  try {
    const [fav, chk] = await Promise.all([
      getFavorites({ page: 1, page_size: 50 }),
      getMyCheckins({ page: 1, page_size: 50 })
    ])
    favorites.value = fav.list
    favTotal.value = fav.total
    checkins.value = chk.list
    checkinTotal.value = chk.total
  } catch {
    favorites.value = []
    checkins.value = []
  } finally {
    loading.value = false
  }
}

function switchTab(name) {
  tab.value = name
}

function openEdit() {
  draftNickname.value = user.value.nickname || ''
  editVisible.value = true
}

async function saveProfile() {
  const nickname = draftNickname.value.trim()
  if (!nickname) {
    uni.showToast({ title: '昵称不能为空', icon: 'none' })
    return
  }
  try {
    const data = await updateMe({ nickname })
    user.value = data
    editVisible.value = false
    uni.showToast({ title: '已保存', icon: 'success' })
  } catch (err) {
    uni.showToast({ title: err?.message || '保存失败', icon: 'none' })
  }
}

function goDetail(id) {
  uni.navigateTo({ url: `/pages/detail/detail?id=${id}` })
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f7f3ea; padding-bottom: 40px; }
.profile { display: flex; align-items: center; gap: 14px; padding: 28px 20px; background: #0b3c5d; }
.avatar { width: 56px; height: 56px; border-radius: 50%; background: #e76f51; color: #fff; font-size: 24px; font-weight: 700; display: flex; align-items: center; justify-content: center; }
.profile-main { flex: 1; }
.nickname-row { display: flex; align-items: center; gap: 12px; }
.nickname { color: #fff; font-size: 18px; font-weight: 700; }
.edit-btn { color: #ffd9c7; font-size: 13px; border: 1px solid rgba(255,255,255,.4); padding: 2px 10px; border-radius: 12px; }
.device { display: block; color: #a8c4d6; font-size: 12px; margin-top: 6px; }
.tabs { display: flex; background: #fff; border-bottom: 1px solid #e5e0d5; }
.tab { flex: 1; text-align: center; padding: 14px 0; color: #6b7280; font-size: 14px; }
.tab.active { color: #0b3c5d; font-weight: 700; border-bottom: 2px solid #e76f51; }
.list { padding: 16px; }
.fav-card { display: flex; gap: 12px; background: #fff; border: 1px solid #e5e0d5; border-radius: 12px; padding: 10px; margin-bottom: 12px; }
.fav-cover { width: 92px; height: 76px; border-radius: 8px; background: #eee8dc; }
.fav-body { flex: 1; min-width: 0; }
.fav-name { display: block; color: #0b3c5d; font-size: 15px; font-weight: 700; }
.fav-summary { display: block; color: #6b7280; font-size: 12px; line-height: 1.6; margin: 4px 0; overflow: hidden; }
.fav-meta { display: block; color: #9aa2ad; font-size: 11px; }
.checkin-card { background: #fff; border: 1px solid #e5e0d5; border-radius: 12px; padding: 14px; margin-bottom: 10px; }
.checkin-head { display: flex; justify-content: space-between; align-items: center; }
.checkin-spot { color: #0b3c5d; font-size: 15px; font-weight: 700; }
.checkin-dist { color: #2a9d8f; font-size: 14px; font-weight: 700; }
.checkin-dist.far { color: #e76f51; }
.checkin-time { display: block; color: #9aa2ad; font-size: 12px; margin-top: 6px; }
.state { padding: 40px 20px; text-align: center; color: #9aa2ad; font-size: 14px; }
.mask { position: fixed; inset: 0; background: rgba(0,0,0,.45); display: flex; align-items: center; justify-content: center; z-index: 100; }
.dialog { width: 80%; max-width: 320px; background: #fff; border-radius: 14px; padding: 20px; }
.dialog-title { display: block; color: #0b3c5d; font-size: 16px; font-weight: 700; margin-bottom: 14px; }
.input { width: 100%; box-sizing: border-box; border: 1px solid #e5e0d5; border-radius: 8px; padding: 10px; font-size: 14px; }
.dialog-actions { display: flex; justify-content: flex-end; gap: 12px; margin-top: 18px; }
.btn { padding: 6px 18px; border-radius: 18px; font-size: 14px; color: #6b7280; border: 1px solid #e5e0d5; }
.btn.primary { background: #e76f51; color: #fff; border-color: #e76f51; }
</style>
