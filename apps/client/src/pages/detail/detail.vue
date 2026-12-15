<!--
  pages/detail/detail.vue：用户端景点详情（任务二）。

  职责：展示景点详情（封面、简介、地址、开放时间、门票、坐标）与讲解词折叠列表。
  依赖：src/api/spots.js 的 getSpot；onLoad 接收 ?id=。
  跨端：只用内置组件，H5 与小程序共用。
-->

<template>
  <view class="page">
    <view v-if="loading" class="state">正在加载详情…</view>

    <template v-else-if="spot">
      <image class="cover" :src="spot.image" mode="aspectFill" />
      <view class="content">
        <view class="title-row">
          <text class="name">{{ spot.name }}</text>
          <text v-if="spot.is_recommend" class="badge">推荐</text>
        </view>
        <text class="summary">{{ spot.summary }}</text>

        <view class="info-card">
          <view class="info-row"><text class="info-key">地区</text><text class="info-val">{{ spot.district }} · {{ spot.category }}</text></view>
          <view class="info-row"><text class="info-key">地址</text><text class="info-val">{{ spot.address }}</text></view>
          <view class="info-row"><text class="info-key">开放</text><text class="info-val">{{ spot.open_time }}</text></view>
          <view class="info-row"><text class="info-key">门票</text><text class="info-val">{{ spot.ticket }}</text></view>
          <view class="info-row"><text class="info-key">坐标</text><text class="info-val">{{ spot.lng }}, {{ spot.lat }}</text></view>
        </view>

        <view class="desc-card">
          <text class="section-title">景点介绍</text>
          <text class="desc-text">{{ spot.description || spot.summary }}</text>
        </view>

        <view class="guide-section">
          <text class="section-title">讲解词（{{ spot.guides?.length || 0 }}）</text>
          <view v-for="g in spot.guides" :key="g.id" class="guide-card">
            <view class="guide-head" @click="toggleGuide(g.id)">
              <text class="guide-title">{{ g.title }}</text>
              <text class="guide-arrow">{{ openGuides[g.id] ? '−' : '+' }}</text>
            </view>
            <view v-if="openGuides[g.id]" class="guide-body">
              <text class="guide-content">{{ g.content }}</text>
              <text class="guide-source">来源：{{ g.source || '—' }}</text>
            </view>
          </view>
          <view v-if="!spot.guides?.length" class="state">暂无讲解词</view>
        </view>
      </view>

      <!-- 底部操作栏：收藏 + 打卡 -->
      <view class="action-bar">
        <view class="action-btn" :class="{ active: isFavorite }" @click="toggleFavorite">
          <text class="action-icon">{{ isFavorite ? '★' : '☆' }}</text>
          <text class="action-label">{{ isFavorite ? '已收藏' : '收藏' }}</text>
        </view>
        <view class="action-btn checkin" @click="doCheckin">
          <text class="action-icon">◎</text>
          <text class="action-label">到此打卡</text>
        </view>
        <view class="action-btn ai" @click="goAi">
          <text class="action-icon">✦</text>
          <text class="action-label">问 AI</text>
        </view>
      </view>
    </template>

    <view v-else class="state">景点不存在或已下架</view>
  </view>
</template>

<script setup>
import { onLoad } from '@dcloudio/uni-app'
import { reactive, ref } from 'vue'
import { getSpot } from '../../api/spots'
import {
  getFavoriteStatus, addFavorite, removeFavorite, createCheckin
} from '../../api/user'

const spot = ref(null)
const loading = ref(true)
const openGuides = reactive({})
const spotId = ref(null)
const isFavorite = ref(false)

onLoad((options) => {
  spotId.value = options?.id
  if (spotId.value) {
    loadDetail()
    loadFavoriteStatus()
  } else {
    loading.value = false
  }
})

function goAi() {
  if (!spot.value) return
  const name = encodeURIComponent(spot.value.name)
  uni.navigateTo({ url: `/pages/ai/guide?spot_id=${spotId.value}&spot_name=${name}` })
}

async function loadDetail() {
  loading.value = true
  try {
    spot.value = await getSpot(spotId.value)
  } catch {
    spot.value = null
  } finally {
    loading.value = false
  }
}

async function loadFavoriteStatus() {
  try {
    const data = await getFavoriteStatus(spotId.value)
    isFavorite.value = data.favorited
  } catch {
    isFavorite.value = false
  }
}

async function toggleFavorite() {
  try {
    if (isFavorite.value) {
      await removeFavorite(spotId.value)
      isFavorite.value = false
      uni.showToast({ title: '已取消收藏', icon: 'none' })
    } else {
      await addFavorite(spotId.value)
      isFavorite.value = true
      uni.showToast({ title: '收藏成功', icon: 'success' })
    }
  } catch (err) {
    // 停用用户写操作会返回 403，request.js 已弹出错误，这里不重复
    if (err?.code === 403) return
    uni.showToast({ title: err?.message || '操作失败', icon: 'none' })
  }
}

async function doCheckin() {
  if (!spot.value) return
  let lat = Number(spot.value.lat)
  let lng = Number(spot.value.lng)
  let simulated = false
  try {
    // 浏览器定位仅在 localhost/HTTPS 可用；失败时用景点坐标兜底并明确告知
    const loc = await new Promise((resolve, reject) => {
      uni.getLocation({ type: 'wgs84', success: resolve, fail: reject })
    })
    lat = loc.latitude
    lng = loc.longitude
  } catch {
    simulated = true
  }
  try {
    const result = await createCheckin({ spot_id: Number(spotId.value), lat, lng })
    const tip = simulated
      ? `定位不可用，已用景点坐标打卡（距景点 ${result.distance_m} 米）`
      : `打卡成功，距景点 ${result.distance_m} 米`
    uni.showToast({ title: tip, icon: 'none', duration: 2500 })
  } catch {
    // 超半径 400 会带出"距离/半径"文案，request.js 已 toast 展示
  }
}

function toggleGuide(id) {
  openGuides[id] = !openGuides[id]
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f7f3ea;
  padding-bottom: 40px;
}
.cover {
  width: 100%;
  height: 240px;
  background: #eee8dc;
}
.content {
  padding: 20px;
}
.title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.name {
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 24px;
  font-weight: 700;
}
.badge {
  padding: 3px 8px;
  background: #e76f51;
  color: #fff;
  border-radius: 4px;
  font-size: 11px;
}
.summary {
  display: block;
  margin-top: 10px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.7;
}
.info-card,
.desc-card {
  margin-top: 18px;
  padding: 16px;
  background: #fff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
}
.info-row {
  display: flex;
  gap: 12px;
  padding: 6px 0;
  border-bottom: 1px solid #f2efe8;
}
.info-row:last-child {
  border-bottom: none;
}
.info-key {
  width: 44px;
  flex-shrink: 0;
  color: #6b7280;
  font-size: 13px;
}
.info-val {
  flex: 1;
  color: #0b3c5d;
  font-size: 13px;
  line-height: 1.6;
}
.section-title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
  margin-bottom: 10px;
}
.desc-text {
  color: #4b5563;
  font-size: 13px;
  line-height: 1.9;
}
.guide-section {
  margin-top: 18px;
  padding: 16px;
  background: #fff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
}
.guide-card {
  border-top: 1px solid #f2efe8;
  padding: 10px 0;
}
.guide-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.guide-title {
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 500;
}
.guide-arrow {
  color: #2a9d8f;
  font-size: 18px;
}
.guide-body {
  margin-top: 10px;
}
.guide-content {
  display: block;
  color: #4b5563;
  font-size: 13px;
  line-height: 1.9;
}
.guide-source {
  display: block;
  margin-top: 8px;
  color: #6b7280;
  font-size: 11px;
}
.state {
  padding: 40px 20px;
  text-align: center;
  color: #6b7280;
  font-size: 14px;
}
.action-bar {
  position: sticky;
  bottom: 0;
  display: flex;
  gap: 12px;
  padding: 12px 20px;
  background: #fff;
  border-top: 1px solid #e5e0d5;
}
.action-btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 10px 0;
  border: 1px solid #e5e0d5;
  border-radius: 24px;
  color: #0b3c5d;
}
.action-btn.active {
  border-color: #e76f51;
  color: #e76f51;
}
.action-btn.checkin {
  background: #0b3c5d;
  border-color: #0b3c5d;
  color: #fff;
}
.action-icon { font-size: 18px; }
.action-label { font-size: 14px; }
</style>
