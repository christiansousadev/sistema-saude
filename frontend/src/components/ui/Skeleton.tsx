import React from 'react'

// BLOCO BASE DE CARREGAMENTO COM BRILHO DESLIZANTE
export function Skeleton({
  className = '',
  style,
}: {
  className?: string
  style?: React.CSSProperties
}) {
  return (
    <div
      aria-hidden="true"
      style={style}
      className={`animate-shimmer rounded-md bg-[linear-gradient(90deg,var(--color-surface-2)_25%,var(--color-surface-3)_50%,var(--color-surface-2)_75%)] bg-[length:200%_100%] ${className}`}
    />
  )
}

// ESPELHA A GEOMETRIA DO TELEMETRYCARD PARA NAO HAVER SALTO DE LAYOUT
export function TelemetryCardSkeleton({ className = '' }: { className?: string }) {
  return (
    <div
      className={`flex flex-col gap-3 rounded-card border border-border-subtle bg-surface-1 p-4 sm:p-5 ${className}`}
    >
      <div className="flex items-center justify-between">
        <Skeleton className="h-3 w-20" />
        <Skeleton className="h-1.5 w-1.5 rounded-full" />
      </div>
      <div className="flex items-end justify-between">
        <Skeleton className="h-9 w-24" />
        <Skeleton className="h-7 w-24" />
      </div>
      <Skeleton className="h-5 w-16 rounded-full" />
    </div>
  )
}

// PLACEHOLDER DE GRAFICO COM A MESMA ALTURA DO GRAFICO FINAL
export function ChartSkeleton({ height = 280, className = '' }: { height?: number; className?: string }) {
  return (
    <div className={`rounded-card border border-border-subtle bg-surface-1 p-5 ${className}`}>
      <div className="mb-4 flex items-center justify-between">
        <Skeleton className="h-3 w-40" />
        <Skeleton className="h-6 w-32 rounded-full" />
      </div>
      <Skeleton className="w-full rounded-xl" style={{ height }} />
    </div>
  )
}

// PLACEHOLDER DE LISTA COM LINHAS DE ALTURA FIXA
export function ListSkeleton({ rows = 3, rowClassName = 'h-12' }: { rows?: number; rowClassName?: string }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className={`w-full rounded-xl ${rowClassName}`} />
      ))}
    </div>
  )
}
