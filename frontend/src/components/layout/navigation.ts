import {
  Activity,
  Dumbbell,
  FileText,
  FlaskConical,
  HeartPulse,
  LayoutDashboard,
  Settings,
  Utensils,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  href: string
  label: string
  icon: LucideIcon
  // aparece na barra inferior do mobile
  primary?: boolean
}

// fonte única dos destinos, usada pela sidebar, barra inferior e command menu
export const NAV_ITEMS: NavItem[] = [
  { href: '/dashboard', label: 'Painel', icon: LayoutDashboard, primary: true },
  { href: '/score', label: 'Vitalidade', icon: HeartPulse },
  { href: '/physical', label: 'Físico', icon: Activity, primary: true },
  { href: '/clinical', label: 'Clínico', icon: FlaskConical, primary: true },
  { href: '/nutrition', label: 'Nutrição', icon: Utensils },
  { href: '/training', label: 'Treinos', icon: Dumbbell },
  { href: '/reports/medical-summary', label: 'Relatório', icon: FileText },
  { href: '/settings', label: 'Configurações', icon: Settings },
]

// VERIFICA SE O DESTINO CORRESPONDE A ROTA ATUAL
export function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`)
}
