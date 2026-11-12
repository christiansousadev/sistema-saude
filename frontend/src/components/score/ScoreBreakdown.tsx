import Link from 'next/link'
import { Droplets, Dumbbell, FlaskConical, Moon, Utensils, type LucideIcon } from 'lucide-react'
import type { ScoreComponent, ScorePillarKey } from '@/types'

const PILLAR_META: Record<ScorePillarKey, { icon: LucideIcon; href: string; action: string }> = {
  sleep: { icon: Moon, href: '#registrar-sono', action: 'Registrar sono' },
  exams: { icon: FlaskConical, href: '/clinical', action: 'Ver exames' },
  training: { icon: Dumbbell, href: '/training', action: 'Registrar treino' },
  hydration: { icon: Droplets, href: '/dashboard', action: 'Registrar água' },
  nutrition: { icon: Utensils, href: '/nutrition', action: 'Abrir nutrição' },
}

// TOM DA BARRA PELA NOTA DO PILAR
function barColor(score: number | null): string {
  if (score == null) return 'bg-transparent'
  if (score >= 80) return 'bg-ok'
  if (score >= 50) return 'bg-accent'
  return 'bg-warn'
}

// LINHA DE UM PILAR: CONTRIBUICAO, RESUMO DOS DADOS USADOS E SUGESTAO
function PillarRow({ component }: { component: ScoreComponent }) {
  const meta = PILLAR_META[component.key]
  const Icon = meta.icon
  // a barra mostra quanto do máximo possível do pilar foi conquistado
  const fill = component.max_contribution > 0 ? (component.contribution / component.max_contribution) * 100 : 0
  const actionClasses =
    'inline-flex min-h-8 flex-shrink-0 items-center rounded-control border border-border-subtle px-2.5 text-[11px] font-medium text-text-2 transition-colors duration-150 hover:border-border-strong hover:text-text-1'

  return (
    <li className="px-5 py-4">
      <div className="flex items-center gap-3">
        <span
          className={`flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-control ${
            component.has_data ? 'bg-accent-soft text-accent' : 'bg-white/[0.04] text-text-3'
          }`}
        >
          <Icon className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-3">
            <p className="text-sm font-medium text-text-1">
              {component.label}
              <span className="ml-2 text-[11px] font-normal text-text-3">peso {component.weight}%</span>
            </p>
            <p className="metric text-sm font-semibold text-text-1">
              {component.has_data ? (
                <>
                  +{component.contribution}
                  <span className="text-[11px] font-normal text-text-3"> de {component.max_contribution} pts</span>
                </>
              ) : (
                <span className="text-[11px] font-normal text-text-3">sem dados</span>
              )}
            </p>
          </div>

          <div
            className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/[0.06]"
            role="img"
            aria-label={
              component.has_data
                ? `${component.label}: ${component.contribution} de ${component.max_contribution} pontos, nota ${component.score} de 100`
                : `${component.label}: sem dados`
            }
          >
            <div
              className={`h-full rounded-full transition-[width] duration-500 ${barColor(component.score)}`}
              style={{ width: `${fill}%` }}
            />
          </div>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 pl-11">
        <div className="min-w-0 flex-1">
          <p className="text-xs text-text-2">{component.summary}</p>
          <p className="mt-0.5 text-xs text-text-3">{component.tip}</p>
        </div>
        {meta.href.startsWith('#') ? (
          <a href={meta.href} className={actionClasses}>
            {meta.action}
          </a>
        ) : (
          <Link href={meta.href} className={actionClasses}>
            {meta.action}
          </Link>
        )}
      </div>
    </li>
  )
}

// RENDERIZA A DECOMPOSICAO DO INDICE POR PILAR COM BARRAS DE CONTRIBUICAO
export default function ScoreBreakdown({ components }: { components: ScoreComponent[] }) {
  // pilares com dados primeiro, na ordem de maior potencial de ganho
  const ordered = [...components].sort((a, b) => {
    if (a.has_data !== b.has_data) return a.has_data ? -1 : 1
    return b.max_contribution - b.contribution - (a.max_contribution - a.contribution)
  })

  return (
    <ul className="divide-y divide-border-subtle">
      {ordered.map((component) => (
        <PillarRow key={component.key} component={component} />
      ))}
    </ul>
  )
}
