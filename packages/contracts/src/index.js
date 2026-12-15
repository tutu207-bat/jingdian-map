/**
 * 管理端与用户端共用的接口路径常量；服务端按同一路径提供接口，不导入本包。
 *
 * 这里的值都是后端 /api 前缀之后的相对路径：管理端 request.js 以 /api 为 baseURL，
 * 用户端 request.js 也按同样约定拼接。新增接口时在这里加常量，两端引用同一个名字；
 * 不要修改已有常量的含义。
 */
export const API = {
  // GET /api/health：健康检查。管理端起点页（WelcomeView）与用户端起点页均用它探测后端与数据库状态。
  health: '/health',
  // POST /api/admin/login：管理员登录并获取 JWT。使用端：管理端 src/api/index.js 的登录请求。
  adminLogin: '/admin/login',
  // GET /api/admin/me：取当前登录管理员。使用端：管理端 src/api/index.js，用于校验登录态与读取账号信息。
  adminMe: '/admin/me',
  // POST /api/admin/logout：退出登录。使用端：管理端 src/api/index.js 的退出请求。
  adminLogout: '/admin/logout',
  // PUT /api/admin/me/password：修改当前管理员密码。使用端：管理端 src/api/index.js 的改密请求。
  adminPassword: '/admin/me/password',
  // GET /api/spots：公开景点列表（分页/筛选），两端起点页与用户端首页使用。
  spots: '/spots',
  // GET /api/stats：工作台统计（景点/上架/推荐/讲解词数量）。
  stats: '/stats',
  // 管理端景点管理：列表/新增/更新/删除/上下架/排序。
  adminSpots: '/admin/spots',
  adminSpot: (id) => `/admin/spots/${id}`,
  adminSpotStatus: (id) => `/admin/spots/${id}/status`,
  adminSpotSort: (id) => `/admin/spots/${id}/sort`,
  // 图片上传与讲解词管理。
  adminUpload: '/admin/upload',
  adminGuides: '/admin/guides',
  adminGuide: (id) => `/admin/guides/${id}`,
  // 任务三：用户/收藏/打卡（用户端带 X-Device-Id）。
  me: '/me',
  favorites: '/favorites',
  favoriteStatus: '/favorites/status',
  favorite: (spotId) => `/favorites/${spotId}`,
  checkins: '/checkins',
  checkinsMine: '/checkins/mine',
  // 管理端用户与打卡管理。
  adminUsers: '/admin/users',
  adminUserStatus: (id) => `/admin/users/${id}/status`,
  adminCheckins: '/admin/checkins',
  adminCheckinsExport: '/admin/checkins/export',
  // 任务四：AI 导游（ai/welcome 只读、ai/chat 走 SSE；用户端带 X-Device-Id）。
  aiWelcome: '/ai/welcome',
  aiChat: '/ai/chat',
  // 管理端问答日志管理。
  adminAiLogs: '/admin/ai-logs',
  adminAiLog: (id) => `/admin/ai-logs/${id}`,
  adminAiLogBad: (id) => `/admin/ai-logs/${id}/bad`
}
