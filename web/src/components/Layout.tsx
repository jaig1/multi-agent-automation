import { Outlet, useLocation } from 'react-router-dom'
import { useState, useEffect } from 'react'
import { Bell, Settings, User, Wifi, WifiOff, LogIn } from 'lucide-react'
import Sidebar from './Sidebar'
import { authApi, getStoredUser, setToken, setStoredUser, checkDemoMode } from '../api/client'
import type { User as UserType } from '../types'

const PAGE_TITLES: Record<string, string> = {
  '/dashboard': 'Dashboard',
  '/workflows': 'Run Workflow',
  '/approvals': 'Approval Queue',
  '/audit': 'Audit Log',
  '/knowledge': 'Knowledge Base',
}

export default function Layout() {
  const location = useLocation()
  const [user, setUser] = useState<UserType | null>(getStoredUser())
  const [demoMode, setDemoMode] = useState(false)
  const [checking, setChecking] = useState(true)

  const title = PAGE_TITLES[location.pathname] ?? 'AgentOps Platform'

  useEffect(() => {
    // Auto-login with demo token if no user stored
    const initAuth = async () => {
      setChecking(true)
      const isDemo = await checkDemoMode()
      setDemoMode(isDemo)

      if (!getStoredUser()) {
        try {
          const resp = await authApi.getDemoToken()
          setToken(resp.token)
          setStoredUser(resp.user)
          setUser(resp.user)
        } catch {
          // No backend available - show mock user
          const mockUser: UserType = {
            id: '00000000-0000-0000-0000-000000000001',
            email: 'admin@company.com',
            name: 'Demo Admin',
            role: 'admin',
            department: 'IT',
            permissions: ['run_workflows', 'approve_workflows', 'view_audit', 'view_metrics'],
          }
          setUser(mockUser)
        }
      }
      setChecking(false)
    }

    initAuth()
  }, [])

  const handleLoginAs = async (email: string) => {
    try {
      const resp = await authApi.login({ email, password: 'demo' })
      setToken(resp.token)
      setStoredUser(resp.user)
      setUser(resp.user)
    } catch {
      // ignore
    }
  }

  const roleBadgeColor: Record<string, string> = {
    admin: 'bg-red-100 text-red-800',
    manager: 'bg-blue-100 text-blue-800',
    employee: 'bg-gray-100 text-gray-700',
  }

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      <Sidebar />

      <div className="flex flex-col flex-1 overflow-hidden">
        {/* Top bar */}
        <header className="flex items-center justify-between px-6 py-3.5 bg-white border-b border-gray-200 shadow-sm flex-shrink-0">
          <div>
            <h1 className="text-lg font-bold text-gray-900">{title}</h1>
            <p className="text-xs text-gray-500">Multi-Agent Business Process Automation</p>
          </div>

          <div className="flex items-center gap-3">
            {/* Backend status */}
            <div className="flex items-center gap-1.5 text-xs">
              {demoMode ? (
                <>
                  <WifiOff className="w-3.5 h-3.5 text-amber-500" />
                  <span className="text-amber-600 font-medium">Demo Mode</span>
                </>
              ) : (
                <>
                  <Wifi className="w-3.5 h-3.5 text-green-500" />
                  <span className="text-green-600 font-medium">Connected</span>
                </>
              )}
            </div>

            <div className="w-px h-5 bg-gray-200" />

            {/* Notifications */}
            <button className="relative p-2 rounded-lg text-gray-500 hover:text-gray-700 hover:bg-gray-100 transition-colors">
              <Bell className="w-4.5 h-4.5" />
              <span className="absolute top-1.5 right-1.5 w-1.5 h-1.5 bg-red-500 rounded-full" />
            </button>

            {/* User info */}
            {!checking && user && (
              <div className="flex items-center gap-2.5 pl-2 border-l border-gray-200">
                <div className="w-8 h-8 rounded-full bg-brand-600 flex items-center justify-center flex-shrink-0">
                  <User className="w-4 h-4 text-white" />
                </div>
                <div>
                  <div className="text-sm font-semibold text-gray-900 leading-tight">{user.name}</div>
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`inline-block px-1.5 py-0.5 rounded text-xs font-medium ${roleBadgeColor[user.role] ?? 'bg-gray-100 text-gray-700'}`}
                    >
                      {user.role}
                    </span>
                    {user.department && (
                      <span className="text-xs text-gray-400">{user.department}</span>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Demo login switcher */}
            {!demoMode && (
              <div className="relative group">
                <button className="p-2 rounded-lg text-gray-500 hover:text-gray-700 hover:bg-gray-100 transition-colors">
                  <LogIn className="w-4.5 h-4.5" />
                </button>
                <div className="absolute right-0 top-full mt-1 w-56 bg-white border border-gray-200 rounded-lg shadow-lg z-50 hidden group-hover:block">
                  <div className="p-2">
                    <div className="text-xs font-semibold text-gray-500 px-2 py-1 mb-1">Switch Demo User</div>
                    {[
                      { email: 'admin@company.com', label: 'Alex Administrator (Admin)' },
                      { email: 'sarah.manager@company.com', label: 'Sarah Johnson (Manager)' },
                      { email: 'lisa.hr@company.com', label: 'Lisa Brown (Employee)' },
                    ].map(({ email, label }) => (
                      <button
                        key={email}
                        onClick={() => handleLoginAs(email)}
                        className="w-full text-left px-2 py-1.5 text-sm text-gray-700 hover:bg-gray-50 rounded"
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </header>

        {/* Page content - only render child routes after auth check completes */}
        <main className="flex-1 overflow-y-auto p-6">
          {checking ? (
            <div className="flex items-center justify-center h-64">
              <div className="text-gray-400 text-sm">Loading...</div>
            </div>
          ) : (
            <Outlet />
          )}
        </main>
      </div>
    </div>
  )
}
