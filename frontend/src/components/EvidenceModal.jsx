import { useEffect } from 'react'

export default function EvidenceModal({ citation, onClose }) {
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  if (!citation) return null
  return (
    <div
      className="fixed inset-0 z-20 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-lg font-semibold">{citation.company}</h3>
            <p className="text-sm text-slate-600">{citation.report_title}</p>
          </div>
          <span className="rounded-full bg-blue-100 px-3 py-1 text-xs font-semibold text-blue-800">
            PDF page {citation.pdf_page}
            {citation.printed_page_label && ` · printed ${citation.printed_page_label}`}
          </span>
        </div>
        <blockquote className="mt-4 border-l-4 border-blue-500 bg-slate-50 p-4 text-sm leading-relaxed text-slate-800">
          {citation.snippet}
        </blockquote>
        <button
          onClick={onClose}
          className="mt-5 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700"
        >
          Close
        </button>
      </div>
    </div>
  )
}