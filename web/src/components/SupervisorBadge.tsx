import { useState } from 'react'
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Cpu,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import type { SupervisorReview } from '../types/api'

interface SupervisorBadgeProps {
  review: SupervisorReview
  compact?: boolean
  defaultExpanded?: boolean
}

function formatWorkerLabel(workerModel: string, tier: 'large' | 'small'): string {
  const lower = workerModel.toLowerCase()
  if (lower.includes('neon')) return 'Gemini Neon'
  if (lower.includes('carbon')) return 'Gemini Carbon'
  return tier === 'large' ? 'Gemini Carbon' : 'Gemini Neon'
}

function formatManagerLabel(managerModel: string): string {
  if (managerModel.toLowerCase().includes('claude')) {
    return 'Claude Manager'
  }
  return managerModel
}

export function SupervisorBadge({
  review,
  compact = false,
  defaultExpanded = false,
}: SupervisorBadgeProps) {
  const [expanded, setExpanded] = useState(defaultExpanded)

  const isApproved = review.verdict === 'approved'
  const isLarge = review.task_tier === 'large'
  const checks = review.audit_checks ?? []
  const passedCount = checks.filter((c) => c.passed).length

  if (compact) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-medium text-cyan-300">
            <Cpu className="h-3 w-3" />
            {formatWorkerLabel(review.worker_model, review.task_tier)}
            <span className="text-[10px] text-cyan-400/80">({review.worker_model})</span>
          </span>
          <span className="text-slate-500">→</span>
          <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/30 bg-violet-500/15 px-2 py-0.5 font-medium text-violet-300">
            <ShieldCheck className="h-3 w-3 text-amber-400" />
            {formatManagerLabel(review.manager_model)}
          </span>
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-semibold ${
              isApproved
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
            }`}
          >
            {isApproved ? (
              <CheckCircle2 className="h-3 w-3" />
            ) : (
              <AlertTriangle className="h-3 w-3" />
            )}
            {isApproved ? 'Disetujui' : 'Direvisi'}
          </span>
          {review.latency_ms > 0 && (
            <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-slate-500">
              <Clock className="h-3 w-3" />
              {review.latency_ms} ms
            </span>
          )}
        </div>
        {review.supervisor_notes && (
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">
            {review.supervisor_notes}
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-3.5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 text-xs font-semibold text-cyan-300">
            {isLarge ? <Sparkles className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5" />}
            {formatWorkerLabel(review.worker_model, review.task_tier)}
            <span className="rounded bg-cyan-950/80 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
              {review.worker_model}
            </span>
          </span>

          <span className="rounded-full border border-slate-700 bg-slate-800/80 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-300">
            {isLarge ? 'Tier: Large' : 'Tier: Small'}
          </span>

          <span className="text-xs text-slate-500">→</span>

          <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/35 bg-violet-500/15 px-2.5 py-1 text-xs font-semibold text-violet-200">
            <ShieldCheck className="h-3.5 w-3.5 text-amber-400" />
            {formatManagerLabel(review.manager_model)}
            <span className="hidden font-mono text-[10px] text-violet-300/80 sm:inline">
              ({review.manager_model})
            </span>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
              isApproved
                ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                : 'border-amber-500/35 bg-amber-500/15 text-amber-300'
            }`}
          >
            {isApproved ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <AlertTriangle className="h-3.5 w-3.5" />
            )}
            {isApproved ? 'Approved' : 'Revised'}
          </span>
          {review.latency_ms > 0 && (
            <span className="inline-flex items-center gap-1 text-[11px] tabular-nums text-slate-400">
              <Clock className="h-3 w-3" />
              {review.latency_ms} ms
            </span>
          )}
        </div>
      </div>

      {review.supervisor_notes && (
        <div className="mt-2.5 rounded-xl border border-slate-800/90 bg-slate-950/60 px-3 py-2 text-xs leading-relaxed text-slate-300">
          <span className="mr-1.5 font-semibold text-violet-300">Catatan Supervisor:</span>
          {review.supervisor_notes}
        </div>
      )}

      {checks.length > 0 && (
        <div className="mt-2.5">
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:text-white"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-amber-400" />
            <span>
              Audit Guardrails ({passedCount}/{checks.length} Lolos)
            </span>
            {expanded ? (
              <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
            )}
          </button>

          {expanded && (
            <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
              {checks.map((item, idx) => (
                <div
                  key={`${item.check}-${idx}`}
                  className={`flex items-start gap-2 rounded-xl border px-2.5 py-2 text-xs ${
                    item.passed
                      ? 'border-emerald-500/20 bg-emerald-500/5 text-slate-200'
                      : 'border-amber-500/25 bg-amber-500/10 text-amber-100'
                  }`}
                >
                  {item.passed ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                  ) : (
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                  )}
                  <div className="min-w-0">
                    <div className="font-medium text-slate-100">{item.check}</div>
                    <div className="text-[11px] leading-snug text-slate-400">{item.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default SupervisorBadge
