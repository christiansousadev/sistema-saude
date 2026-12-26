# Arquivos modificados por versão

[Documentação](../README.md#documentação) · [Histórico](historico.md) · [Interface](frontend.md) · [Backend](backend.md)

O apêndice C registrou 56 alterações em três entregas. Cada linha preserva o caminho e a finalidade na data da entrega. Um mesmo arquivo pode aparecer em mais de uma versão. Os links abrem o código da revisão consultada. Quando o componente mudou de nome, a seta indica onde procurar hoje.

As rotas, os limites e as telas abaixo são históricos. Para implementar integrações, use o [contrato atual da API](api.md). Para testar convites e notificações, consulte [sessões e compartilhamento](sessoes.md) e [interface](frontend.md).

## v3.3.0 · 22 registros

O cadastro de segundo fator, o PIN de compartilhamento, os alertas e as notificações passaram a envolver banco, API e interface. Os novos convites usam um fragmento no navegador. Os lembretes locais dependem da aplicação aberta e da permissão do navegador.

| Arquivo na entrega | Mudança registrada |
|---|---|
| [`backend/alembic/versions/d4f8e1a7b9c2_v3_3_health_features_and_2fa.py`](../backend/alembic/versions/d4f8e1a7b9c2_v3_3_health_features_and_2fa.py) | `M-23` · Migração Alembic unificada para v3.3.0 |
| [`backend/app/db/models.py`](../backend/app/db/models.py) | `M-24` · Modelos DailyHabit, Medication, DoctorShareToken, colunas antropométricas e User TOTP |
| [`backend/app/schemas/doctor_share.py`](../backend/app/schemas/doctor_share.py) | `M-25` · Suporte a PIN obrigatório/opcional e schema DoctorShareCheckResponse |
| [`backend/app/schemas/auth.py`](../backend/app/schemas/auth.py) | `M-26` · Suporte a totp_code no login e schemas de setup/verify/disable 2FA |
| [`backend/app/services/medication_interactions.py`](../backend/app/services/medication_interactions.py) | `M-27` · Mecanismo de correlação de medicamentos/suplementos com biomarcadores laboratoriais |
| [`backend/app/services/medical_summary.py`](../backend/app/services/medical_summary.py) | `M-27` · Inclusão de alertas farmacológicos no resumo clínico executivo |
| [`backend/app/api/endpoints/doctor_share.py`](../backend/app/api/endpoints/doctor_share.py) | `M-25` · Verificação de PIN por bcrypt, endpoint de checagem prévia e bloqueio 401 |
| [`backend/app/api/endpoints/auth.py`](../backend/app/api/endpoints/auth.py) | `M-26` · Desafio TOTP 403 no login e endpoints /auth/2fa/setup, /auth/2fa/verify, /auth/2fa/disable |
| [`backend/app/api/endpoints/assistant.py`](../backend/app/api/endpoints/assistant.py) | `M-27` · Incorporação de medicações no prompt da IA e sugestões de perguntas farmacológicas |
| [`backend/tests/test_features_suggestions.py`](../backend/tests/test_features_suggestions.py) | `M-28` · Testes automatizados para PIN em links, farmacologia e ciclo 2FA |
| [`frontend/src/types/index.ts`](../frontend/src/types/index.ts) | `M-29` · Tipagem de 2FA, PIN de convidado médico e novos retornos |
| [`frontend/src/lib/services/auth2faService.ts`](../frontend/src/lib/services/auth2faService.ts) | `M-26` · Cliente frontend para setup, verificação e desativação de 2FA |
| [`frontend/src/lib/services/notificationService.ts`](../frontend/src/lib/services/notificationService.ts) | `M-30` · Cliente de notificações nativas e Service Worker PWA |
| [`frontend/src/contexts/AuthContext.tsx`](../frontend/src/contexts/AuthContext.tsx) | `M-26` · Suporte a totpCode no login e método refreshUser |
| [`frontend/src/app/(auth)/login/page.tsx`](../frontend/src/app/%28auth%29/login/page.tsx) | `M-26` · Passo interativo de autenticação em 2 etapas (TOTP 6 dígitos) |
| [`frontend/src/app/(protected)/settings/page.tsx`](../frontend/src/app/%28protected%29/settings/page.tsx) | `M-26` e `M-30` · Painel de segurança 2FA (QR Code/manual) e card de notificações PWA |
| [`frontend/src/components/ui/DoctorShareModal.tsx`](../frontend/src/components/ui/DoctorShareModal.tsx) | `M-25` · Campo de PIN de 4 a 8 dígitos na emissão de link temporário |
| [`frontend/src/app/share/[token]/page.tsx`](../frontend/src/app/share/%5Btoken%5D/page.tsx) | `M-25` · Tela de desbloqueio com PIN para acesso do médico convidado |
| [`frontend/public/manifest.json`](../frontend/public/manifest.json) | `M-30` · Web App Manifest para instalação PWA standalone |
| [`frontend/public/sw.js`](../frontend/public/sw.js) | `M-30` · Service Worker com cache-first para estáticos e push notifications |
| [`frontend/src/components/providers/PwaRegistrar.tsx`](../frontend/src/components/providers/PwaRegistrar.tsx) | `M-30` · Registro automático do Service Worker na inicialização da aplicação |
| [`frontend/src/components/ui/HydrationWidget.tsx`](../frontend/src/components/ui/HydrationWidget.tsx) | `M-30` · Gatilho de notificação de lembrete de hidratação nativa |

## v3.2.0 · 29 registros

O foco foi limitar requisições, validar anexos e reduzir falhas de autenticação e renderização. O tempo limite do cliente de IA, a seleção de provedores e a política de imagens mudaram depois desta entrega.

| Arquivo na entrega | Mudança registrada |
|---|---|
| [`backend/app/core/limiter.py`](../backend/app/core/limiter.py) | `C-5` · Instância isolada do rate limiter para quebrar import circular |
| [`backend/app/api/endpoints/auth.py`](../backend/app/api/endpoints/auth.py) | `C-5` · Aplicação direta do rate limit na rota login() |
| [`backend/app/api/endpoints/assistant.py`](../backend/app/api/endpoints/assistant.py) | `B-12` · Timeout 30 s no cliente OpenAI. Rate limiting 15 por minuto |
| [`backend/app/api/endpoints/clinical.py`](../backend/app/api/endpoints/clinical.py) | Rate limiting 15 por minuto no endpoint de upload clínico |
| [`backend/app/api/endpoints/physical.py`](../backend/app/api/endpoints/physical.py) | Rate limiting 15 por minuto no endpoint de evolução física |
| [`backend/app/api/endpoints/reports.py`](../backend/app/api/endpoints/reports.py) | Otimização de queries SQL sem .all() desnecessário |
| [`backend/app/schemas/clinical.py`](../backend/app/schemas/clinical.py) | `B-11` · ClinicalDataUpdate validado contra ExtractedDataSchema |
| [`backend/app/services/llm_service.py`](../backend/app/services/llm_service.py) | `B-12` · Timeout de 30 s e duas novas tentativas no cliente OpenAI |
| [`backend/app/services/storage.py`](../backend/app/services/storage.py) | `S-9` · Streaming com corte antecipado de 10 MB e validação MIME |
| [`backend/app/core/deps.py`](../backend/app/core/deps.py) | Extração da função resolve_user_from_token compartilhada |
| [`backend/app/main.py`](../backend/app/main.py) | Deduplicação de auth em /uploads usando deps compartilhadas |
| [`backend/requirements.txt`](../backend/requirements.txt) | `M-21` · Adição de pytesseract para OCR local de imagens |
| [`backend/Dockerfile`](../backend/Dockerfile) | `M-21` · Instalação de tesseract-ocr e tesseract-ocr-por |
| [`backend/tests/test_upload_validation.py`](../backend/tests/test_upload_validation.py) | `M-22` · 3 testes de validação de upload e limites de tamanho |
| [`backend/tests/test_security_hardening.py`](../backend/tests/test_security_hardening.py) | `M-22` · 4 testes de rate limit, reuso de token, IDOR e superadmin |
| `frontend/src/middleware.ts` → [`proxy.ts`](../frontend/src/proxy.ts) | `S-7` · Proteção da rota /reports no Edge Middleware |
| [`frontend/src/app/(protected)/settings/page.tsx`](../frontend/src/app/%28protected%29/settings/page.tsx) | `S-8` · Mascaramento de chave de API no formulário de IA |
| [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts) | `B-13` · Fim da corrida 401 do Axios em rotas de silent refresh |
| [`frontend/src/app/(auth)/login/page.tsx`](../frontend/src/app/%28auth%29/login/page.tsx) | `B-15` · Leitura de ?redirect= pós-login |
| [`frontend/src/contexts/AuthContext.tsx`](../frontend/src/contexts/AuthContext.tsx) | `B-15` · Redirecionamento seguro para rota de origem |
| `frontend/src/components/layout/Navbar.tsx` → [`AppShell.tsx`](../frontend/src/components/layout/AppShell.tsx) | `M-19` · Link de /settings e menu mobile responsivo |
| [`frontend/src/components/ui/AiAnalysisCard.tsx`](../frontend/src/components/ui/AiAnalysisCard.tsx) | `B-14` · Remoção de código morto com chave .markers |
| [`frontend/src/lib/constants/llm-providers.ts`](../frontend/src/lib/constants/llm-providers.ts) | `M-20` · Centralização de constantes de provedores LLM |
| [`frontend/next.config.ts`](../frontend/next.config.ts) | Restrição de hostname em remotePatterns |
| [`frontend/src/app/(protected)/dashboard/page.tsx`](../frontend/src/app/%28protected%29/dashboard/page.tsx) | `M-17` · Lazy loading de Recharts com Skeletons |
| [`frontend/src/app/(protected)/physical/page.tsx`](../frontend/src/app/%28protected%29/physical/page.tsx) | `M-18` · Memoização com React.memo e NewMeasurementForm |
| [`frontend/src/app/(protected)/clinical/page.tsx`](../frontend/src/app/%28protected%29/clinical/page.tsx) | `M-18` · Memoização com React.memo e NewExamForm |
| [`frontend/src/lib/hooks/usePagination.ts`](../frontend/src/lib/hooks/usePagination.ts) | Correção de disparo de fetch em useEffect (React 19) |
| [`.gitignore`](../.gitignore) | Inclusão de `auditoria_sistema.md` na lista de arquivos ignorados |

## v3.1.0 · 5 registros

A entrega introduziu o fluxo de integração contínua e ferramentas para comparar medidas, acompanhar metas e preparar a consulta.

| Arquivo na entrega | Mudança registrada |
|---|---|
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | `M-14` · Pipeline de CI/CD para GitHub Actions |
| [`frontend/src/components/ui/PhotoComparisonModal.tsx`](../frontend/src/components/ui/PhotoComparisonModal.tsx) | `M-10` · Comparador visual com slider interativo |
| [`frontend/src/components/ui/MetabolicCard.tsx`](../frontend/src/components/ui/MetabolicCard.tsx) | `M-11` · Calculadora TMB (Mifflin-St Jeor) e TDEE |
| [`frontend/src/components/ui/HealthAssistantModal.tsx`](../frontend/src/components/ui/HealthAssistantModal.tsx) | `M-15` · Modal de chat com a assistente de IA |
| [`frontend/src/app/(protected)/reports/medical-summary/page.tsx`](../frontend/src/app/%28protected%29/reports/medical-summary/page.tsx) | `M-12` · Prontuário médico com suporte a PDF |
