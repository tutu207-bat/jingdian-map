/**
 * 用户端 AI 导游请求模块（任务四）。
 *
 * 职责：欢迎语（普通 GET）与流式对话（uni.request 分块接收 SSE）。
 * 依赖：utils/request.js 的 get / BASE_URL，utils/device.js 的 getDeviceId。
 * 路径与 packages/contracts 的 API 常量一致（用户端不引管理端 contracts 包）。
 *
 * 注意：chat 必须走 uni.request + enableChunked，不能复用普通 post——
 * 普通请求会等整包结束才回调，失去逐字显示效果。这里返回 requestTask 供页面 abort。
 */

import { get, BASE_URL } from '../utils/request'
import { getDeviceId } from '../utils/device'

/** 欢迎语（不调大模型，只读）；可带 spot_id 获取景点相关推荐问题。 */
export function getWelcome(spotId) {
  return get('/ai/welcome', spotId ? { spot_id: spotId } : {})
}

/**
 * 发起流式对话，返回一个带 onChunkReceived / abort 的 requestTask。
 *
 * @param {object} opts
 * @param {string} opts.question 本轮提问
 * @param {number|null} opts.spotId 景点 id（可选）
 * @param {string|null} opts.conversationId 会话 id（可选，续接历史）
 * @param {(frame:{event:string,data:object})=>void} opts.onFrame 收到一帧时回调
 * @param {()=>void} opts.onDone 收到 done 帧时回调
 * @param {(err:Error)=>void} opts.onError 网络/超时错误回调（主动 abort 不触发）
 * @returns {{abort:()=>void}} 可主动停止的任务
 */
export function streamChat({ question, spotId, conversationId, onFrame, onDone, onError }) {
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let stopped = false

  const body = { question, stream: true }
  if (spotId) body.spot_id = spotId
  if (conversationId) body.conversation_id = conversationId

  const handleChunk = (res) => {
    if (stopped) return
    const piece = typeof res.data === 'string'
      ? res.data
      : decoder.decode(res.data, { stream: true })
    buffer = (buffer + piece).replace(/\r\n/g, '\n')
    const frames = buffer.split('\n\n')
    buffer = frames.pop() || '' // 末尾可能是半帧，留到下次拼接
    for (const frame of frames) {
      if (!frame.trim()) continue
      parseFrame(frame, onFrame, onDone)
    }
  }

  const task = uni.request({
    url: `${BASE_URL}/ai/chat`,
    method: 'POST',
    header: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      'X-Device-Id': getDeviceId()
    },
    data: body,
    enableChunked: true,
    responseType: 'text',
    timeout: 120000,
    success(res) {
      if (stopped || typeof onDone !== 'function') return
      // 无分块能力的端：在 success 里对整包补解析一次
      if (typeof res?.data === 'string' && res.data.includes('event:')) {
        const frames = res.data.split('\n\n')
        for (const frame of frames) {
          if (frame.trim()) parseFrame(frame, onFrame, onDone)
        }
      }
    },
    fail(err) {
      if (stopped) return
      const msg = String(err?.errMsg || '')
      if (msg.includes('abort')) return // 主动停止是正常操作，不提示
      onError?.(new Error(msg || '网络请求失败'))
    }
  })

  // 部分端 request 对象上才有 onChunkReceived
  if (typeof task.onChunkReceived === 'function') {
    task.onChunkReceived(handleChunk)
  }

  return {
    abort() {
      stopped = true
      try {
        task.abort()
      } catch (error) {
        // 已结束的任务 abort 可能抛错，忽略
      }
    }
  }
}

/** 解析单帧 SSE：event 行 + data 行 → {event, data} 回调。 */
function parseFrame(frame, onFrame, onDone) {
  let event = 'message'
  let dataLine = ''
  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLine += line.slice(5).trim()
  }
  if (!dataLine) return
  let data
  try {
    data = JSON.parse(dataLine)
  } catch (error) {
    return // 忽略无法解析的帧
  }
  onFrame?.({ event, data })
  if (event === 'done') onDone?.()
  if (event === 'error') onFrame?.({ event: 'error', data })
}
