import { NavLink } from 'react-router-dom'
import clsx from 'clsx'
import {
  LayoutDashboard,
  Zap,
  CheckCircle,
  FileText,
  BookOpen,
  Bot,
  ChevronRight,
} from 'lucide-react'

const NAV_ITEMS = [
  {
    to: '/dashboard',
    label: 'Dashboard',
    icon: LayoutDashboard,
    description: 'Platform metrics & overview',
  },
  {
    to: '/workflows',
    label: 'Run Workflow',
    icon: Zap,
    description: 'Execute AI agent workflows',
  },
  {
    to: '/approvals',
    label: 'Approval Queue',
    icon: CheckCircle,
    description: 'Review pending approvals',
  },
  {
    to: '/audit',
    label: 'Audit Log',
    icon: FileText,
    description: 'Activity & compliance trail',
  },
  {
    to: '/knowledge',
    label: 'Knowledge Base',
    icon: BookOpen,
    description: 'RAG documents & queries',
  },
]

export default function Sidebar() {
  return (
    <aside className="flex flex-col h-full bg-gray-900 text-white w-60 flex-shrink-0">
      {/* Logo / Brand */}
      <div className="flex items-center gap-3 px-5 py-5 border-b border-gray-800">
        <div className="w-8 h-8 bg-brand-600 rounded-lg flex items-center justify-center flex-shrink-0">
          <Bot className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="font-bold text-sm text-white leading-tight">AgentOps</div>
          <div className="text-xs text-gray-400">Multi-Agent Platform</div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        <div className="px-2 py-1 mb-2">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Navigation</span>
        </div>
        {NAV_ITEMS.map(({ to, label, icon: Icon, description }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              clsx(
                'group flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all duration-150',
                isActive
                  ? 'bg-brand-600 text-white shadow-sm'
                  : 'text-gray-400 hover:bg-gray-800 hover:text-white',
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={clsx(
                    'w-4 h-4 flex-shrink-0',
                    isActive ? 'text-white' : 'text-gray-500 group-hover:text-gray-300',
                  )}
                />
                <div className="flex-1 min-w-0">
                  <div className="font-medium truncate">{label}</div>
                </div>
                {isActive && <ChevronRight className="w-3.5 h-3.5 text-brand-300 flex-shrink-0" />}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Active Agents */}
      <div className="px-4 py-4 border-t border-gray-800">
        <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3">
          Active Agents
        </div>
        <div className="space-y-2">
          {[
            { name: 'HR Agent', color: 'bg-pink-500' },
            { name: 'IT Agent', color: 'bg-cyan-500' },
            { name: 'Finance Agent', color: 'bg-emerald-500' },
            { name: 'Customer Agent', color: 'bg-orange-500' },
          ].map(({ name, color }) => (
            <div key={name} className="flex items-center gap-2">
              <div className={clsx('w-2 h-2 rounded-full flex-shrink-0 animate-pulse', color)} />
              <span className="text-xs text-gray-400">{name}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Version */}
      <div className="px-4 py-3 border-t border-gray-800">
        <div className="text-xs text-gray-600">v1.0.0 · Powered by Claude</div>
      </div>
    </aside>
  )
}
