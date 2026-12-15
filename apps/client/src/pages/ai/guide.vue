<!--
  pages/ai/guide.vue：用户端 AI 导游对话页（任务四）。

  职责：展示欢迎语与推荐问题、多轮对话、逐字流式显示、发送/停止、景点上下文联动。
  依赖：src/api/ai.js 的 getWelcome / streamChat；onLoad 接收 ?spot_id=&spot_name=。
  跨端：流式用 uni.request(enableChunked) + onChunkReceived；无分块能力的端在 success 整包解析。
  注意：只根据景点资料作答，页面文案提醒游客"实时票价等资料未收录内容可能答不了"。
-->

<template>
  <view class="page">
    <!-- 欢迎语卡片 -->
    <view class="welcome-card">
      <view class="welcome-head">
        <view class="guide-avatar">导</view>
        <view>
          <text class="welcome-title">{{ welcome.site_name || '海丝智游·泉州' }} AI 导游</text>
          <text class="welcome-sub">{{ spotName ? `正在讲解：${spotName}` : '景点故事，随时问我' }}</text>
        </view>
      </view>
      <text class="welcome-text">{{ welcome.welcome_text }}</text>
      <view v-if="welcome.suggested_questions?.length" class="suggestions">
        <text
          v-for="(q, i) in welcome.suggested_questions"
          :key="i"
          class="suggestion"
          @click="sendQuestion(q)"
        >{{ q }}</text>
      </view>
    </view>

    <!-- 对话消息列表 -->
    <scroll-view class="messages" scroll-y :scroll-top="scrollTop" scroll-with-animation>
      <view v-if="!messages.length" class="empty-hint">
        <text>试试点上面的推荐问题，或自己输入一个问题</text>
      </view>
      <view v-for="(msg, i) in messages" :key="i" class="message" :class="msg.role">
        <view v-if="msg.role === 'assistant'" class="msg-avatar">导</view>
        <view class="msg-bubble">
          <text class="msg-content">{{ msg.content }}<text v-if="msg.streaming" class="cursor">▍</text></text>
          <text v-if="msg.error" class="msg-error">{{ msg.error }}</text>
        </view>
      </view>
    </scroll-view>

    <!-- 输入区 -->
    <view class="composer">
      <input
        class="composer-input"
        v-model="input"
        :disabled="generating"
        placeholder="问我关于泉州景点的问题…"
        confirm-type="send"
        @confirm="onSend"
      />
      <view
        v-if="generating"
        class="composer-btn stop"
        @click="stopGenerating"
      >停止</view>
      <view
        v-else
        class="composer-btn"
        :class="{ disabled: !input.trim() }"
        @click="onSend"
      >发送</view>
    </view>
    <view class="disclaimer">回答仅依据景区资料 · 实时票价/商户推荐等请以官方公告为准</view>
  </view>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import { getWelcome, streamChat } from '../../api/ai'

const welcome = ref({})
const spotId = ref(null)
const spotName = ref(null)
const input = ref('')
const messages = ref([]) // {role:'user'|'assistant', content, streaming, error}
const generating = ref(false)
const scrollTop = ref(0)
const conversationId = ref(null)
let task = null

onLoad((options) => {
  spotId.value = options?.spot_id ? Number(options.spot_id) : null
  spotName.value = options?.spot_name || null
  loadWelcome()
})

onUnload(() => {
  task?.abort()
})

async function loadWelcome() {
  try {
    welcome.value = await getWelcome(spotId.value)
  } catch {
    welcome.value = { site_name: '海丝智游·泉州', welcome_text: '我是你的 AI 导游，有什么想问的？', suggested_questions: [] }
  }
}

function scrollToBottom() {
  nextTick(() => { scrollTop.value = scrollTop.value + 100000 })
}

function onSend() {
  const text = input.value.trim()
  if (!text || generating.value) return
  input.value = ''
  sendQuestion(text)
}

function sendQuestion(question) {
  if (!question || generating.value) return
  messages.value.push({ role: 'user', content: question, contentReady: true })
  const reply = { role: 'assistant', content: '', streaming: true, error: '' }
  messages.value.push(reply)
  generating.value = true
  scrollToBottom()

  task = streamChat({
    question,
    spotId: spotId.value,
    conversationId: conversationId.value,
    onFrame({ event, data }) {
      if (event === 'meta') {
        if (data.conversation_id) conversationId.value = data.conversation_id
      } else if (event === 'delta') {
        reply.content += data.content || ''
        scrollToBottom()
      } else if (event === 'done') {
        reply.streaming = false
        generating.value = false
        if (data.conversation_id) conversationId.value = data.conversation_id
      } else if (event === 'error') {
        reply.streaming = false
        reply.error = data.message || '生成失败，请稍后重试'
        generating.value = false
      }
    },
    onDone() {
      reply.streaming = false
      generating.value = false
    },
    onError(err) {
      reply.streaming = false
      reply.error = err?.message || '网络错误，请重试'
      generating.value = false
    }
  })
}

function stopGenerating() {
  task?.abort()
  task = null
  // 保留已生成的文本：把仍在流式的气泡收尾
  const last = messages.value[messages.value.length - 1]
  if (last?.role === 'assistant' && last.streaming) {
    last.streaming = false
    last.error = '（已停止）'
  }
  generating.value = false
}
</script>

<style scoped>
.page { display: flex; flex-direction: column; min-height: 100vh; background: #f7f3ea; padding-bottom: 120px; }
.welcome-card { background: linear-gradient(135deg, #0b3c5d, #14688f); color: #fff; padding: 20px 18px; border-radius: 0 0 20px 20px; }
.welcome-head { display: flex; align-items: center; gap: 12px; }
.guide-avatar { width: 44px; height: 44px; border-radius: 50%; background: #f4b942; color: #0b3c5d; display: flex; align-items: center; justify-content: center; font-size: 20px; font-weight: 700; }
.welcome-title { display: block; font-size: 17px; font-weight: 700; }
.welcome-sub { display: block; font-size: 12px; opacity: .8; margin-top: 3px; }
.welcome-text { display: block; font-size: 13px; line-height: 1.7; margin-top: 14px; opacity: .95; }
.suggestions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.suggestion { background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.35); border-radius: 16px; padding: 7px 12px; font-size: 12px; }
.messages { flex: 1; padding: 16px 14px; }
.empty-hint { text-align: center; color: #9aa3b2; font-size: 13px; margin-top: 40px; }
.message { display: flex; gap: 10px; margin-bottom: 16px; align-items: flex-start; }
.message.user { flex-direction: row-reverse; }
.msg-avatar { width: 32px; height: 32px; border-radius: 50%; background: #f4b942; color: #0b3c5d; display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 700; flex-shrink: 0; }
.msg-bubble { max-width: 78%; background: #fff; border-radius: 4px 14px 14px 14px; padding: 10px 14px; box-shadow: 0 2px 10px rgba(11,60,93,.06); }
.message.user .msg-bubble { background: #0b3c5d; border-radius: 14px 4px 14px 14px; }
.msg-content { font-size: 14px; line-height: 1.7; color: #374151; word-break: break-all; }
.message.user .msg-content { color: #fff; }
.cursor { color: #f4b942; }
.msg-error { display: block; font-size: 12px; color: #c45656; margin-top: 6px; }
.composer { position: fixed; left: 0; right: 0; bottom: 34px; display: flex; gap: 10px; padding: 10px 14px; background: #fff; box-shadow: 0 -2px 12px rgba(0,0,0,.06); }
.composer-input { flex: 1; background: #f2f4f7; border-radius: 20px; padding: 10px 16px; font-size: 14px; height: 40px; }
.composer-btn { background: #0b3c5d; color: #fff; border-radius: 20px; padding: 0 20px; display: flex; align-items: center; font-size: 14px; }
.composer-btn.disabled { opacity: .45; }
.composer-btn.stop { background: #c45656; }
.disclaimer { position: fixed; left: 0; right: 0; bottom: 0; text-align: center; font-size: 10px; color: #9aa3b2; background: #fff; padding: 5px 0; }
</style>
