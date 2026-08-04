import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import WorkflowRunner from './pages/WorkflowRunner'
import ApprovalQueue from './pages/ApprovalQueue'
import AuditLog from './pages/AuditLog'
import KnowledgeBase from './pages/KnowledgeBase'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="workflows" element={<WorkflowRunner />} />
          <Route path="approvals" element={<ApprovalQueue />} />
          <Route path="audit" element={<AuditLog />} />
          <Route path="knowledge" element={<KnowledgeBase />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
