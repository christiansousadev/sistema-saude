import type { Metadata, Viewport } from 'next'
import { GeistSans as geistSans } from 'geist/font/sans'
import { GeistMono as geistMono } from 'geist/font/mono'
import './globals.css'
import { AuthProvider } from '@/contexts/AuthContext'
import PwaRegistrar from '@/components/providers/PwaRegistrar'

export const metadata: Metadata = {
  title: 'Sistema Saúde',
  description: 'Acompanhamento de evolução física, exames clínicos, nutrição e treinos',
  // manifesto único em public/manifest.json
  manifest: '/manifest.json',
  icons: {
    icon: [{ url: '/icon', type: 'image/png', sizes: '32x32' }],
    apple: [{ url: '/apple-icon', type: 'image/png', sizes: '180x180' }],
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: 'black-translucent',
    title: 'Saúde',
  },
  // sem isso o safari tenta transformar números de exames em links de telefone
  formatDetection: { telephone: false },
}

// viewportFit cover habilita as env(safe-area-inset-*) usadas no padding mobile
export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
  themeColor: '#020617',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="pt-BR"
      className={`dark ${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-[var(--background)] text-[var(--foreground)]">
        <AuthProvider>
          <PwaRegistrar />
          {children}
        </AuthProvider>
      </body>
    </html>
  )
}
