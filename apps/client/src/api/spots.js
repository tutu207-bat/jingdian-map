/**
 * 用户端景点请求模块（任务二）。
 *
 * 职责：封装景点列表/详情/讲解词与统计，页面只调这里的函数。
 * 依赖：utils/request.js 的 get（自动带 X-Device-Id、解析统一响应、错误提示）。
 * 路径与 packages/contracts 的 API 常量保持一致（这里直接写相对路径，避免用户端引入管理端 contracts 包）。
 */

import { get } from '../utils/request'

/** 景点列表（公开，只看上架）。 */
export function getSpots(params = {}) {
  return get('/spots', params)
}

/** 景点详情（含讲解词）。 */
export function getSpot(id) {
  return get(`/spots/${id}`)
}

/** 景点讲解词分页。 */
export function getSpotGuides(id, params = {}) {
  return get(`/spots/${id}/guides`, params)
}

/** 工作台统计。 */
export function getStats() {
  return get('/stats')
}
