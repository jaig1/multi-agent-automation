import { useState, useEffect, useCallback } from 'react'
import {
  Search, Plus, BookOpen, RefreshCw, Upload,
  X, ChevronRight, ChevronDown, Database, Zap,
} from 'lucide-react'
import { ragApi } from '../api/client'
import type { Document, ChunkResult } from '../types'
import StatusBadge from '../components/StatusBadge'
import clsx from 'clsx'

type Tab = 'documents' | 'query'

export default function KnowledgeBase() {
  const [tab, setTab] = useState<Tab>('documents')
  const [documents, setDocuments] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)
  const [filterDomain, setFilterDomain] = useState('')
  const [expandedDoc, setExpandedDoc] = useState<string | null>(null)
  const [showIngest, setShowIngest] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // RAG Query state
  const [queryText, setQueryText] = useState('')
  const [queryDomain, setQueryDomain] = useState('')
  const [queryTopK, setQueryTopK] = useState(3)
  const [queryResults, setQueryResults] = useState<ChunkResult[] | null>(null)
  const [querying, setQuerying] = useState(false)
  const [queryError, setQueryError] = useState<string | null>(null)

  // Ingest form
  const [ingestTitle, setIngestTitle] = useState('')
  const [ingestDomain, setIngestDomain] = useState('hr')
  const [ingestContent, setIngestContent] = useState('')
  const [ingesting, setIngesting] = useState(false)
  const [ingestSuccess, setIngestSuccess] = useState<string | null>(null)

  const fetchDocuments = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await ragApi.listDocuments(filterDomain || undefined)
      setDocuments(data.documents)
    } catch {
      setDocuments(MOCK_DOCUMENTS)
      setError('Using demo data (backend not connected)')
    } finally {
      setLoading(false)
    }
  }, [filterDomain])

  useEffect(() => {
    fetchDocuments()
  }, [fetchDocuments])

  const handleQuery = async () => {
    if (!queryText.trim()) return
    setQuerying(true)
    setQueryError(null)
    setQueryResults(null)
    try {
      const data = await ragApi.query(queryText, queryDomain || undefined, queryTopK)
      setQueryResults(data.results)
    } catch (err: unknown) {
      setQueryError(err instanceof Error ? err.message : 'Query failed')
      // Mock results
      setQueryResults(MOCK_CHUNKS)
    } finally {
      setQuerying(false)
    }
  }

  const handleIngest = async () => {
    if (!ingestTitle.trim() || !ingestContent.trim()) return
    setIngesting(true)
    setIngestSuccess(null)
    try {
      const data = await ragApi.ingest(ingestTitle, ingestDomain, ingestContent)
      setIngestSuccess(`Document "${data.title}" ingested successfully with ${data.chunks_embedded} embedded chunks.`)
      setIngestTitle('')
      setIngestContent('')
      fetchDocuments()
      setTimeout(() => setShowIngest(false), 2000)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Ingestion failed')
    } finally {
      setIngesting(false)
    }
  }

  const DOMAINS = ['hr', 'it', 'finance', 'customer', 'general']

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Knowledge Base</h2>
          <p className="text-sm text-gray-500">RAG-powered document store for agent context</p>
        </div>
        <div className="flex gap-2">
          <button onClick={fetchDocuments} disabled={loading} className="btn-secondary flex items-center gap-2">
            <RefreshCw className={clsx('w-4 h-4', loading && 'animate-spin')} />
            Refresh
          </button>
          <button onClick={() => setShowIngest(true)} className="btn-primary flex items-center gap-2">
            <Plus className="w-4 h-4" />
            Add Document
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800">
          {error}
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 bg-gray-100 p-1 rounded-xl w-fit">
        {(['documents', 'query'] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={clsx(
              'px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2',
              tab === t ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-600 hover:text-gray-800',
            )}
          >
            {t === 'documents' ? <BookOpen className="w-4 h-4" /> : <Zap className="w-4 h-4" />}
            {t === 'documents' ? 'Documents' : 'Test Query'}
          </button>
        ))}
      </div>

      {/* Documents Tab */}
      {tab === 'documents' && (
        <div className="space-y-4">
          {/* Domain Filter */}
          <div className="flex items-center gap-3">
            <select
              value={filterDomain}
              onChange={(e) => setFilterDomain(e.target.value)}
              className="input w-48"
            >
              <option value="">All domains</option>
              {DOMAINS.map((d) => (
                <option key={d} value={d}>{d.charAt(0).toUpperCase() + d.slice(1)}</option>
              ))}
            </select>
            <span className="text-sm text-gray-500">{documents.length} documents</span>
          </div>

          {loading ? (
            <div className="card p-12 text-center text-gray-400">
              <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
              Loading documents...
            </div>
          ) : documents.length === 0 ? (
            <div className="card p-12 text-center text-gray-400">
              <Database className="w-12 h-12 mx-auto mb-3 text-gray-200" />
              <p className="font-medium">No documents found</p>
              <p className="text-sm mt-1">Add your first document using the button above</p>
            </div>
          ) : (
            <div className="space-y-2">
              {documents.map((doc) => (
                <DocumentCard
                  key={doc.id}
                  doc={doc}
                  expanded={expandedDoc === doc.id}
                  onToggle={() => setExpandedDoc(expandedDoc === doc.id ? null : doc.id)}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Query Tab */}
      {tab === 'query' && (
        <div className="space-y-4">
          <div className="card p-5">
            <h3 className="font-semibold text-gray-900 mb-4">Test RAG Query</h3>
            <div className="space-y-3">
              <div className="relative">
                <Search className="absolute left-3 top-3 w-4 h-4 text-gray-400" />
                <textarea
                  value={queryText}
                  onChange={(e) => setQueryText(e.target.value)}
                  placeholder="Enter your query (e.g. 'What is the PTO policy for new employees?')"
                  rows={3}
                  className="input pl-9 resize-none"
                />
              </div>
              <div className="flex items-center gap-3">
                <select
                  value={queryDomain}
                  onChange={(e) => setQueryDomain(e.target.value)}
                  className="input w-40"
                >
                  <option value="">All domains</option>
                  {DOMAINS.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
                <div className="flex items-center gap-2">
                  <label className="text-sm text-gray-600 whitespace-nowrap">Top K:</label>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={queryTopK}
                    onChange={(e) => setQueryTopK(parseInt(e.target.value))}
                    className="input w-20"
                  />
                </div>
                <button
                  onClick={handleQuery}
                  disabled={querying || !queryText.trim()}
                  className="btn-primary flex items-center gap-2"
                >
                  {querying ? (
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : (
                    <Search className="w-4 h-4" />
                  )}
                  Search
                </button>
              </div>
            </div>
          </div>

          {queryError && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800">
              {queryError} — showing mock results
            </div>
          )}

          {queryResults !== null && (
            <div className="space-y-3">
              <h3 className="font-semibold text-gray-900">
                {queryResults.length} Result{queryResults.length !== 1 ? 's' : ''}
              </h3>
              {queryResults.length === 0 ? (
                <div className="card p-8 text-center text-gray-400">
                  No matching documents found for your query.
                </div>
              ) : (
                queryResults.map((chunk, i) => (
                  <div key={chunk.chunk_id} className="card p-5">
                    <div className="flex items-start justify-between mb-2 gap-3">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-bold text-gray-900">
                          #{i + 1} · {chunk.document_title}
                        </span>
                        <StatusBadge status={chunk.domain} />
                      </div>
                      <div className="flex-shrink-0">
                        <span className="text-sm font-bold text-brand-600">
                          {(chunk.similarity_score * 100).toFixed(1)}%
                        </span>
                        <span className="text-xs text-gray-400 ml-1">match</span>
                      </div>
                    </div>
                    <p className="text-sm text-gray-700 leading-relaxed">{chunk.content}</p>
                    <div className="text-xs text-gray-400 mt-2">
                      Chunk #{chunk.chunk_index} of document {chunk.document_id.slice(0, 8)}...
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {/* Ingest Modal */}
      {showIngest && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between p-6 border-b border-gray-100">
              <div className="flex items-center gap-2">
                <Upload className="w-5 h-5 text-brand-600" />
                <h3 className="text-lg font-bold text-gray-900">Add Document</h3>
              </div>
              <button onClick={() => setShowIngest(false)} className="btn-ghost p-1 rounded">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-4 overflow-y-auto flex-1">
              {ingestSuccess ? (
                <div className="bg-green-50 border border-green-200 rounded-lg p-4 text-green-800 text-sm">
                  {ingestSuccess}
                </div>
              ) : null}

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Title</label>
                <input
                  type="text"
                  value={ingestTitle}
                  onChange={(e) => setIngestTitle(e.target.value)}
                  placeholder="e.g. Employee Handbook 2024"
                  className="input"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Domain</label>
                <select
                  value={ingestDomain}
                  onChange={(e) => setIngestDomain(e.target.value)}
                  className="input"
                >
                  {DOMAINS.map((d) => (
                    <option key={d} value={d}>{d.charAt(0).toUpperCase() + d.slice(1)}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Content</label>
                <textarea
                  value={ingestContent}
                  onChange={(e) => setIngestContent(e.target.value)}
                  placeholder="Paste or type the document content here..."
                  rows={10}
                  className="input resize-none font-mono text-xs"
                />
                <p className="text-xs text-gray-400 mt-1">
                  {ingestContent.split(/\s+/).filter(Boolean).length} words ·
                  Will be split into ~{Math.ceil(ingestContent.split(/\s+/).filter(Boolean).length / 500)} chunks
                </p>
              </div>
            </div>

            <div className="flex gap-3 p-6 border-t border-gray-100">
              <button onClick={() => setShowIngest(false)} className="btn-secondary flex-1">
                Cancel
              </button>
              <button
                onClick={handleIngest}
                disabled={ingesting || !ingestTitle.trim() || !ingestContent.trim()}
                className="btn-primary flex-1 flex items-center justify-center gap-2"
              >
                {ingesting ? (
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <Upload className="w-4 h-4" />
                )}
                {ingesting ? 'Ingesting...' : 'Ingest Document'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Document Card ─────────────────────────────────────────────────────────────

function DocumentCard({
  doc,
  expanded,
  onToggle,
}: {
  doc: Document
  expanded: boolean
  onToggle: () => void
}) {
  return (
    <div className="card overflow-hidden">
      <button
        onClick={onToggle}
        className="w-full flex items-center gap-4 p-4 text-left hover:bg-gray-50 transition-colors"
      >
        <div className="w-10 h-10 rounded-xl bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0">
          <BookOpen className="w-5 h-5" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-semibold text-gray-900 truncate">{doc.title}</span>
            <StatusBadge status={doc.domain} />
          </div>
          <div className="flex items-center gap-3 mt-0.5 text-xs text-gray-500">
            <span>{doc.chunk_count} chunks</span>
            <span>·</span>
            <span>{new Date(doc.created_at).toLocaleDateString()}</span>
          </div>
        </div>
        {expanded ? <ChevronDown className="w-4 h-4 text-gray-400 flex-shrink-0" /> : <ChevronRight className="w-4 h-4 text-gray-400 flex-shrink-0" />}
      </button>

      {expanded && doc.content && (
        <div className="border-t border-gray-100 bg-gray-50 p-4">
          <h5 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Content Preview</h5>
          <div className="text-sm text-gray-700 bg-white border border-gray-200 rounded-lg p-4 max-h-64 overflow-y-auto whitespace-pre-wrap leading-relaxed">
            {doc.content.slice(0, 1500)}{doc.content.length > 1500 ? '...' : ''}
          </div>
        </div>
      )}
    </div>
  )
}

// ── Mock Data ─────────────────────────────────────────────────────────────────

const MOCK_DOCUMENTS: Document[] = [
  { id: '1', title: 'Employee Onboarding Policy', domain: 'hr', chunk_count: 5, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Complete onboarding policy for new employees...' },
  { id: '2', title: 'Information Security Policy', domain: 'it', chunk_count: 6, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'IT security guidelines and requirements...' },
  { id: '3', title: 'Expense Reimbursement Policy', domain: 'finance', chunk_count: 5, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Expense submission and approval procedures...' },
  { id: '4', title: 'Customer Service Guidelines', domain: 'customer', chunk_count: 5, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Customer service standards and escalation procedures...' },
  { id: '5', title: 'PTO Policy', domain: 'hr', chunk_count: 4, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Paid time off accrual and request procedures...' },
  { id: '6', title: 'IT Asset Management Policy', domain: 'it', chunk_count: 5, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Guidelines for IT asset provisioning and returns...' },
  { id: '7', title: 'Refund and Return Policy', domain: 'customer', chunk_count: 4, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Customer refund and return procedures...' },
  { id: '8', title: 'New Employee Onboarding Checklist', domain: 'hr', chunk_count: 3, created_at: '2024-01-15T10:00:00Z', metadata: {}, content: 'Step-by-step checklist for onboarding new hires...' },
]

const MOCK_CHUNKS: ChunkResult[] = [
  {
    chunk_id: 'c1', document_id: '1', document_title: 'Employee Onboarding Policy',
    domain: 'hr', chunk_index: 0, similarity_score: 0.89,
    content: 'All new employees must complete background verification, sign the offer letter, and submit required documentation at least 3 business days before their start date.',
  },
  {
    chunk_id: 'c2', document_id: '5', document_title: 'PTO Policy',
    domain: 'hr', chunk_index: 0, similarity_score: 0.72,
    content: 'Full-time employees accrue PTO based on years of service: 0-2 years: 15 days/year, 2-5 years: 20 days/year, 5+ years: 25 days/year.',
  },
]
