import { ImageResponse } from 'next/og'

// cores dos tokens accent e on-accent em hex: o renderizador de imagem não entende oklch
const ACCENT = '#49d9b9'
const ON_ACCENT = '#001112'

// GERA O ICONE DO APP EM QUALQUER TAMANHO A PARTIR DE UM UNICO DESENHO BASE
export function buildAppIcon(px: number) {
  // a espessura é medida nas unidades do viewbox (24), não em pixels: fica constante em
  // qualquer tamanho, só um pouco mais grossa no favicon para continuar legível
  const strokeWidth = px <= 48 ? 2.75 : 2.25
  return new ImageResponse(
    (
      // fundo sólido de ponta a ponta e traço no miolo: o mesmo arquivo serve como
      // ícone comum e como maskable, já que o recorte do android preserva os 80% centrais
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          background: ACCENT,
        }}
      >
        <svg
          width={px * 0.52}
          height={px * 0.52}
          viewBox="0 0 24 24"
          fill="none"
          stroke={ON_ACCENT}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M22 12h-4l-3 9L9 3l-3 9H2" />
        </svg>
      </div>
    ),
    { width: px, height: px },
  )
}
