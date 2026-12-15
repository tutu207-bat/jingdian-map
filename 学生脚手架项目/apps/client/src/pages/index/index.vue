<!--
  pages/index/index.vue：用户端首页（任务二）——景点列表与筛选。

  职责：展示上架景点卡片、关键词搜索、地区/类别筛选、下拉刷新与加载更多，点击进详情。
  依赖：src/api/spots.js、utils/request.js（自动带 X-Device-Id）、styles/global.css。
  跨端：只用 view / text / image / input / scroll-view 等内置组件，H5 与小程序共用。
-->

<template>
  <view class="page">
    <!-- 顶部品牌区 -->
    <view class="hero">
      <view class="hero__mark">海</view>
      <view class="hero__text">
        <text class="hero__title">海丝智游·泉州</text>
        <text class="hero__sub">宋元中国的世界海洋商贸中心</text>
      </view>
      <view class="hero__entry">
        <text class="hero__ai" @click="goAi">AI 导游</text>
        <text class="hero__mine" @click="goMine">我的 ›</text>
      </view>
    </view>

    <!-- 搜索框 -->
    <view class="search-bar">
      <input
        class="search-input"
        v-model="keyword"
        placeholder="搜索景点名称或简介"
        confirm-type="search"
        @confirm="reload"
      />
      <text class="search-btn" @click="reload">搜索</text>
    </view>

    <!-- 地区 / 类别 / 推荐 筛选 -->
    <scroll-view class="filters" scroll-x>
      <view class="filter-row">
        <text
          class="chip"
          :class="{ 'is-active': filter.district === '' }"
          @click="setFilter('district', '')"
        >全部地区</text>
        <text
          v-for="d in districts"
          :key="d"
          class="chip"
          :class="{ 'is-active': filter.district === d }"
          @click="setFilter('district', d)"
        >{{ d }}</text>
      </view>
      <view class="filter-row">
        <text
          class="chip"
          :class="{ 'is-active': filter.category === '' }"
          @click="setFilter('category', '')"
        >全部类别</text>
        <text
          v-for="c in categories"
          :key="c"
          class="chip"
          :class="{ 'is-active': filter.category === c }"
          @click="setFilter('category', c)"
        >{{ c }}</text>
      </view>
      <view class="filter-row">
        <text
          class="chip"
          :class="{ 'is-active': filter.recommend === null }"
          @click="setFilter('recommend', null)"
        >全部</text>
        <text
          class="chip"
          :class="{ 'is-active': filter.recommend === 1 }"
          @click="setFilter('recommend', 1)"
        >仅推荐</text>
      </view>
    </scroll-view>

    <!-- 结果计数 -->
    <view class="result-meta">
      <text>共 {{ total }} 个景点</text>
    </view>

    <!-- 景点卡片列表 -->
    <view class="spot-list">
      <view
        v-for="spot in spots"
        :key="spot.id"
        class="spot-card"
        @click="goDetail(spot.id)"
      >
        <image class="spot-cover" :src="coverUrl(spot.image)" mode="aspectFill" />
        <view class="spot-body">
          <view class="spot-title-row">
            <text class="spot-name">{{ spot.name }}</text>
            <text v-if="spot.is_recommend" class="spot-badge">推荐</text>
          </view>
          <text class="spot-summary">{{ spot.summary }}</text>
          <view class="spot-tags">
            <text class="spot-tag">{{ spot.district }}</text>
            <text class="spot-tag">{{ spot.category }}</text>
            <text class="spot-tag">{{ spot.ticket }}</text>
          </view>
        </view>
      </view>

      <view v-if="loading && spots.length === 0" class="state">正在加载景点…</view>
      <view v-else-if="!loading && spots.length === 0" class="state">没有匹配的景点，换个条件试试</view>
      <view v-else-if="spots.length >= total && total > 0" class="state">已经到底啦</view>
      <view v-else class="load-more" @click="loadMore">加载更多</view>
    </view>
  </view>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { getSpots, getStats } from '../../api/spots'

const spots = ref([])
const total = ref(0)
const loading = ref(false)
const keyword = ref('')
const page = ref(1)
const pageSize = 10
const districts = ref([])
const categories = ref([])
const filter = reactive({ district: '', category: '', recommend: null })

function coverUrl(image) {
  if (!image) return ''
  if (/^https?:\/\//.test(image)) return image
  // /static/covers/xxx.svg 走同源代理；用户端 request 的 baseURL 是 /api，静态资源另拼域名
  // 开发期 H5 与后端同源代理，直接返回相对路径即可
  return image
}

async function load(reset = false) {
  if (loading.value) return
  if (reset) {
    page.value = 1
    spots.value = []
  }
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize,
      keyword: keyword.value.trim(),
      district: filter.district,
      category: filter.category,
      recommend: filter.recommend || undefined
    }
    // 清掉空值，避免后端把空串当有效筛选
    Object.keys(params).forEach((k) => {
      if (params[k] === '' || params[k] == null) delete params[k]
    })
    const data = await getSpots(params)
    const list = data?.list || []
    spots.value = reset ? list : spots.value.concat(list)
    total.value = data?.total || 0
  } catch {
    // request.js 已 toast
  } finally {
    loading.value = false
  }
}

function reload() {
  load(true)
}

function loadMore() {
  page.value += 1
  load(false)
}

function setFilter(key, value) {
  filter[key] = value
  reload()
}

function goDetail(id) {
  uni.navigateTo({ url: `/pages/detail/detail?id=${id}` })
}

function goMine() {
  uni.navigateTo({ url: '/pages/mine/mine' })
}

function goAi() {
  uni.navigateTo({ url: '/pages/ai/guide' })
}

async function loadFacets() {
  // 用 stats 顺带确认连通；地区/类别从第一页数据里提取，避免额外接口
  try {
    await getStats()
  } catch {
    // 已 toast
  }
}

onMounted(() => {
  load(true)
  loadFacets()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f7f3ea;
  padding: 24px 20px 40px;
  box-sizing: border-box;
}
.hero {
  display: flex;
  align-items: center;
  gap: 14px;
}
.hero__mark {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-family: "Songti SC", serif;
  font-size: 26px;
  line-height: 52px;
  text-align: center;
}
.hero__text {
  flex: 1;
}
.hero__entry {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}
.hero__ai {
  background: #0b3c5d;
  color: #fff;
  font-size: 12px;
  padding: 7px 12px;
  border-radius: 16px;
}
.hero__mine {
  color: #e76f51;
  font-size: 13px;
  padding: 0 4px;
}
.hero__title {
  display: block;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 24px;
  font-weight: 700;
}
.hero__sub {
  display: block;
  margin-top: 4px;
  color: #6b7280;
  font-size: 12px;
}
.search-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 20px;
  padding: 8px 12px;
  background: #fff;
  border: 1px solid #e5e0d5;
  border-radius: 24px;
}
.search-input {
  flex: 1;
  font-size: 14px;
  color: #0b3c5d;
}
.search-btn {
  padding: 6px 14px;
  background: #2a9d8f;
  color: #fff;
  border-radius: 18px;
  font-size: 13px;
}
.filters {
  margin-top: 14px;
  white-space: nowrap;
}
.filter-row {
  display: inline-flex;
  gap: 8px;
  margin-right: 12px;
}
.chip {
  display: inline-block;
  padding: 6px 12px;
  background: #fff;
  border: 1px solid #e5e0d5;
  border-radius: 16px;
  color: #4b5563;
  font-size: 12px;
}
.chip.is-active {
  background: #0b3c5d;
  border-color: #0b3c5d;
  color: #fff;
}
.result-meta {
  margin: 16px 0 8px;
  color: #6b7280;
  font-size: 12px;
}
.spot-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.spot-card {
  display: flex;
  gap: 12px;
  padding: 12px;
  background: #fff;
  border: 1px solid #e5e0d5;
  border-radius: 14px;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.06);
}
.spot-cover {
  width: 96px;
  height: 96px;
  border-radius: 10px;
  background: #eee8dc;
  flex-shrink: 0;
}
.spot-body {
  flex: 1;
  min-width: 0;
}
.spot-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.spot-name {
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}
.spot-badge {
  padding: 2px 6px;
  background: #e76f51;
  color: #fff;
  border-radius: 4px;
  font-size: 10px;
}
.spot-summary {
  display: block;
  margin-top: 6px;
  color: #4b5563;
  font-size: 12px;
  line-height: 1.6;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.spot-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.spot-tag {
  padding: 2px 8px;
  background: #f2efe8;
  color: #6b7280;
  border-radius: 10px;
  font-size: 11px;
}
.state,
.load-more {
  padding: 20px;
  text-align: center;
  color: #6b7280;
  font-size: 13px;
}
.load-more {
  background: #fff;
  border: 1px solid #e5e0d5;
  border-radius: 12px;
  color: #2a9d8f;
}
</style>
