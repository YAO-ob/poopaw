import { NavLink, Outlet } from 'react-router-dom'
import { Activity, History, TrendingUp, Bell, PawPrint, Sparkles, NotebookPen, LayoutDashboard, Cat as CatIcon, Settings } from 'lucide-react'
import CatSwitcher from './CatSwitcher'

const NAV = [
  { to: '/', label: '总览', icon: LayoutDashboard, end: true },
  { to: '/realtime', label: '实时分析', icon: Activity, end: false },
  { to: '/history', label: '历史记录', icon: History, end: false },
  { to: '/trend', label: '健康趋势', icon: TrendingUp, end: false },
  { to: '/alerts', label: '告警中心', icon: Bell, end: false },
  { to: '/chat', label: 'AI 助手', icon: Sparkles, end: false },
  { to: '/diary', label: '养猫日记', icon: NotebookPen, end: false },
  { to: '/cats', label: '猫咪档案', icon: CatIcon, end: false },
  { to: '/settings', label: '系统设置', icon: Settings, end: false },
]

export default function Layout() {
  return (
    <div className="flex min-h-screen bg-[#fbf7f2]">
      {/* 侧边导航（桌面端常驻，移动端顶部横排） */}
      <aside className="hidden md:flex md:w-56 md:flex-col md:border-r md:border-orange-100 md:bg-white/80 md:backdrop-blur">
        <div className="flex items-center gap-2 border-b border-orange-100/70 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white shadow-sm shadow-orange-200">
            <PawPrint className="h-5 w-5" />
          </div>
          <div className="leading-tight">
            <p className="text-sm font-semibold text-slate-800">大便先生</p>
            <p className="text-[11px] text-slate-400">poopaw</p>
          </div>
        </div>
        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-brand-50 text-brand-700'
                      : 'text-slate-600 hover:bg-orange-50/60 hover:text-slate-900'
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </NavLink>
            )
          })}
        </nav>
        <div className="border-t border-orange-100/70 px-5 py-3 text-[11px] text-slate-400">
          接口契约：backend/API.md v1.3
        </div>
      </aside>

      {/* 移动端顶部导航 */}
      <div className="md:hidden fixed inset-x-0 top-0 z-30 border-b border-orange-100 bg-white">
        <div className="flex items-center gap-2 px-4 py-2.5">
          <PawPrint className="h-5 w-5 text-brand-600" />
          <span className="text-sm font-semibold text-slate-800">大便先生</span>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-2 pb-2">
          {NAV.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium ${
                    isActive
                      ? 'bg-brand-50 text-brand-700'
                      : 'text-slate-500 hover:bg-orange-50/60'
                  }`
                }
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </NavLink>
            )
          })}
        </nav>
      </div>

      {/* 主内容 */}
      <main className="flex-1 px-4 py-6 md:px-8 md:py-8 md:pt-8 pt-28">
        <div className="mx-auto max-w-6xl">
          {/* 顶部：猫咪切换器（全局，切换后各页 device_id 自动联动） */}
          <div className="mb-5 flex justify-end">
            <CatSwitcher />
          </div>
          <Outlet />
        </div>
      </main>
    </div>
  )
}
