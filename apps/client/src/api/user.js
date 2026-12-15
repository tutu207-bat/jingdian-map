/**
 * 用户端身份/收藏/打卡请求模块（任务三）。
 *
 * 职责：封装 /me、/favorites、/checkins，页面只调这里的函数。
 * 依赖：utils/request.js 的 get/post/put/del（自动带 X-Device-Id、解析统一响应、错误提示）。
 * 路径与后端 /api 前缀一致；用户端不引入 contracts 包，直接写相对路径。
 */

import { get, post, put, del } from '../utils/request'

/** 读取当前设备用户（首次自动建）。 */
export function getMe() {
  return get('/me')
}

/** 修改昵称/头像（忽略 status）。 */
export function updateMe(data) {
  return put('/me', data)
}

/** 我的收藏分页。 */
export function getFavorites(params = {}) {
  return get('/favorites', params)
}

/** 是否收藏某景点。 */
export function getFavoriteStatus(spotId) {
  return get('/favorites/status', { spot_id: spotId })
}

/** 收藏景点（幂等）。 */
export function addFavorite(spotId) {
  return post('/favorites', { spot_id: spotId })
}

/** 取消收藏（幂等）。 */
export function removeFavorite(spotId) {
  return del(`/favorites/${spotId}`)
}

/**  GPS 打卡（距离后端实算）。 */
export function createCheckin(data) {
  return post('/checkins', data)
}

/** 我的打卡分页。 */
export function getMyCheckins(params = {}) {
  return get('/checkins/mine', params)
}
