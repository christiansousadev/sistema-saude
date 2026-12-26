import { Activity, FlaskConical, TriangleAlert } from 'lucide-react'

import { formatDate, formatDateTime } from '@/lib/utils'
import type { EnrichedMarker, MedicalSummaryResponse } from '@/types'

interface MedicalReportDocumentProps {
  report: MedicalSummaryResponse
  // o médico não vê o e-mail do paciente; o paciente vê os próprios dados completos
  audience: 'patient' | 'doctor'
}

// na tela seguem os tokens; na impressão viram papel branco com texto preto e bordas cinza
const SHEET = 'rounded-card border border-border-subtle bg-surface-1 print:rounded-none print:border-0 print:bg-white print:p-0 print:text-black'
const BOX = 'rounded-control border border-border-subtle bg-surface-2 print:border-slate-300 print:bg-white'
const RULE = 'border-border-subtle print:border-slate-300'
const MUTED = 'text-text-3 print:text-slate-600'
const STRONG = 'text-text-1 print:text-black'

// status com texto além da cor, para continuar legível numa impressão em preto e branco
const STATUS_STYLES: Record<string, { label: string; classes: string }> = {
  normal: { label: 'Normal', classes: 'border-ok/25 bg-ok-soft text-ok print:border-slate-400 print:bg-white print:text-black' },
  alto: { label: 'Alto', classes: 'border-alert/25 bg-alert-soft text-alert print:border-black print:bg-white print:font-bold print:text-black' },
  baixo: { label: 'Baixo', classes: 'border-warn/25 bg-warn-soft text-warn print:border-black print:bg-white print:font-bold print:text-black' },
}

const TREND_STYLES: Record<string, string> = {
  melhora: 'text-ok',
  piora: 'text-warn',
  estavel: 'text-text-3',
  novo: 'text-text-3',
}

function MarkerStatusChip({ status }: { status: string | null }) {
  const style = status ? STATUS_STYLES[status] : null
  if (!style) return <span className={`text-[11px] ${MUTED}`}>Sem classificação</span>
  return (
    <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-medium ${style.classes}`}>
      {style.label}
    </span>
  )
}

function MarkerTrend({ marker }: { marker: EnrichedMarker }) {
  if (marker.delta_pct == null) return <span className={MUTED}>—</span>
  return (
    <span className={`metric font-medium print:text-black ${TREND_STYLES[marker.trend] ?? 'text-text-3'}`}>
      {marker.delta_pct > 0 ? '+' : ''}
      {marker.delta_pct.toLocaleString('pt-BR')}% · {marker.trend}
    </span>
  )
}

function MetricBox({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className={`${BOX} p-4`}>
      <p className={`eyebrow ${MUTED}`}>{label}</p>
      <p className={`metric mt-1 text-xl font-semibold ${STRONG}`}>{value}</p>
      {sub && <p className={`mt-0.5 text-[11px] ${MUTED}`}>{sub}</p>}
    </div>
  )
}

// SINAL EXPLICITO PARA VARIACOES NO DOCUMENTO
function signed(value: number, unit: string): string {
  return `${value > 0 ? '+' : ''}${value.toLocaleString('pt-BR')}${unit}`
}

// RENDERIZA O PRONTUARIO CONSOLIDADO, IGUAL NA TELA DO PACIENTE E NO LINK DO MEDICO
export default function MedicalReportDocument({ report, audience }: MedicalReportDocumentProps) {
  const { patient, physical, clinical } = report

  return (
    <article className={`${SHEET} space-y-8 p-6 sm:p-10`}>
      <header className={`flex flex-col gap-4 border-b pb-6 sm:flex-row sm:items-start sm:justify-between ${RULE}`}>
        <div>
          <div className="mb-1 flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-on-accent print:border print:border-black print:bg-white print:text-black">
              <Activity className="h-4 w-4" strokeWidth={2.5} aria-hidden="true" />
            </span>
            <h2 className={`text-lg font-semibold tracking-tight ${STRONG}`}>Prontuário de saúde consolidado</h2>
          </div>
          <p className={`text-xs ${MUTED}`}>Evolução antropométrica, biomarcadores laboratoriais e alertas clínicos.</p>
        </div>
        <p className={`text-xs sm:text-right ${MUTED}`}>
          Gerado em {formatDateTime(report.generated_at)}
        </p>
      </header>

      <section className={`${BOX} p-5`} aria-labelledby="report-patient">
        <h3 id="report-patient" className={`eyebrow mb-3 ${MUTED}`}>
          Identificação do paciente
        </h3>
        <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
          <div className="min-w-0">
            <dt className={`text-xs ${MUTED}`}>Nome</dt>
            <dd className={`truncate font-medium ${STRONG}`}>{patient.name}</dd>
          </div>
          <div>
            <dt className={`text-xs ${MUTED}`}>Idade</dt>
            <dd className={`font-medium ${STRONG}`}>
              {patient.age != null ? `${patient.age} anos` : '—'}
              {patient.birth_date ? ` · ${formatDate(patient.birth_date)}` : ''}
            </dd>
          </div>
          <div>
            <dt className={`text-xs ${MUTED}`}>Altura</dt>
            <dd className={`font-medium ${STRONG}`}>{patient.height_cm ? `${patient.height_cm} cm` : '—'}</dd>
          </div>
          {audience === 'patient' && (
            <div className="min-w-0">
              <dt className={`text-xs ${MUTED}`}>E-mail</dt>
              <dd className={`truncate font-medium ${STRONG}`}>{patient.email}</dd>
            </div>
          )}
        </dl>
      </section>

      <section className="space-y-4" aria-labelledby="report-physical">
        <div className={`flex items-center justify-between border-b pb-2 ${RULE}`}>
          <h3 id="report-physical" className={`text-sm font-semibold ${STRONG}`}>
            1. Acompanhamento físico e antropométrico
          </h3>
          <span className={`text-xs ${MUTED}`}>{physical.total_records} medições</span>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <MetricBox
            label="Peso atual"
            value={physical.latest_weight_kg != null ? `${physical.latest_weight_kg.toLocaleString('pt-BR')} kg` : '—'}
            sub={physical.delta_weight_kg != null ? `${signed(physical.delta_weight_kg, ' kg')} desde o início` : undefined}
          />
          <MetricBox
            label="IMC"
            value={physical.latest_imc != null ? physical.latest_imc.toLocaleString('pt-BR') : '—'}
            sub={physical.imc_classification ?? undefined}
          />
          <MetricBox
            label="Gordura corporal"
            value={physical.latest_body_fat_pct != null ? `${physical.latest_body_fat_pct.toLocaleString('pt-BR')}%` : '—'}
            sub={physical.delta_body_fat_pct != null ? `${signed(physical.delta_body_fat_pct, ' p.p.')} desde o início` : undefined}
          />
          <MetricBox
            label="Massa muscular"
            value={physical.latest_muscle_mass_kg != null ? `${physical.latest_muscle_mass_kg.toLocaleString('pt-BR')} kg` : '—'}
            sub="Bioimpedância"
          />
        </div>
      </section>

      <section className="space-y-4" aria-labelledby="report-clinical">
        <div className={`flex items-center justify-between border-b pb-2 ${RULE}`}>
          <h3 id="report-clinical" className={`flex items-center gap-2 text-sm font-semibold ${STRONG}`}>
            <FlaskConical className="h-4 w-4 text-accent print:hidden" aria-hidden="true" />
            2. Biomarcadores laboratoriais
          </h3>
          {clinical.latest_exam_date && (
            <span className={`text-xs ${MUTED}`}>Último laudo em {formatDate(clinical.latest_exam_date)}</span>
          )}
        </div>

        {(clinical.latest_exam_type || clinical.latest_lab_name) && (
          <p className="text-sm">{[clinical.latest_exam_type, clinical.latest_lab_name].filter(Boolean).join(' · ')}</p>
        )}
        {clinical.latest_markers.length === 0 ? (
          <p className={`py-4 text-sm ${MUTED}`}>Nenhum resultado confirmado disponível.</p>
        ) : (
          <>
            {/* tabela em telas largas e na impressão */}
            <div className={`hidden overflow-hidden rounded-control border sm:block print:block ${RULE}`}>
              <table className="w-full border-collapse text-left text-xs">
                <thead className={`border-b bg-surface-2 print:bg-slate-100 ${RULE}`}>
                  <tr className={MUTED}>
                    <th scope="col" className="p-3 font-medium">Biomarcador</th>
                    <th scope="col" className="p-3 font-medium">Resultado</th>
                    <th scope="col" className="p-3 font-medium">Referência</th>
                    <th scope="col" className="p-3 font-medium">Status</th>
                    <th scope="col" className="p-3 font-medium">Variação</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle print:divide-slate-300">
                  {clinical.latest_markers.map((marker, index) => (
                    <tr key={index} className="break-inside-avoid">
                      <td className={`p-3 font-medium ${STRONG}`}>{marker.name}</td>
                      <td className={`metric p-3 font-semibold ${STRONG}`}>
                        {marker.value} {marker.unit}
                      </td>
                      <td className={`p-3 ${MUTED}`}>{marker.reference_range || '—'}</td>
                      <td className="p-3">
                        <MarkerStatusChip status={marker.status} />
                      </td>
                      <td className="p-3">
                        <MarkerTrend marker={marker} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* cartões no celular, onde a tabela forçaria rolagem horizontal */}
            <ul className="space-y-2 sm:hidden print:hidden">
              {clinical.latest_markers.map((marker, index) => (
                <li key={index} className={`${BOX} p-3.5`}>
                  <div className="flex items-start justify-between gap-3">
                    <span className={`text-sm font-medium ${STRONG}`}>{marker.name}</span>
                    <MarkerStatusChip status={marker.status} />
                  </div>
                  <div className="mt-2 flex items-center justify-between gap-2 text-xs">
                    <span className={`metric font-semibold ${STRONG}`}>
                      {marker.value} {marker.unit}
                    </span>
                    <span className={MUTED}>ref. {marker.reference_range || '—'}</span>
                  </div>
                  <div className="mt-1.5 text-xs">
                    <MarkerTrend marker={marker} />
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      {clinical.active_alerts.length > 0 && (
        <section
          className="space-y-2 rounded-control border border-warn/25 bg-warn-soft p-5 print:border-black print:bg-white"
          aria-labelledby="report-alerts"
        >
          <h3 id="report-alerts" className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-warn print:text-black">
            <TriangleAlert className="h-3.5 w-3.5 print:hidden" aria-hidden="true" />
            Pontos de atenção clínica ({clinical.active_alerts.length})
          </h3>
          <ul className="space-y-1.5 text-xs text-text-2 print:text-black">
            {clinical.active_alerts.map((alert) => (
              <li key={`${alert.marker}-${alert.message}`} className="break-inside-avoid">
                <span className={`font-semibold ${STRONG}`}>
                  {alert.marker} ({alert.value}):
                </span>{' '}
                {alert.message}
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className={`space-y-8 border-t pt-6 ${RULE}`}>
        <p className={`text-[11px] ${MUTED}`}>{report.disclaimer}</p>
        {/* linhas de assinatura só fazem sentido no papel */}
        <div className="hidden grid-cols-2 gap-10 pt-10 text-center text-xs print:grid">
          <div className="border-t border-black pt-2">
            <p className="font-semibold text-black">{patient.name}</p>
            <p className="text-[10px] text-slate-600">Paciente</p>
          </div>
          <div className="border-t border-black pt-2">
            <p className="font-semibold text-black">Profissional responsável</p>
            <p className="text-[10px] text-slate-600">Carimbo e CRM / CRN</p>
          </div>
        </div>
      </footer>
    </article>
  )
}
