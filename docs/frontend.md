# Desenvolvimento da interface

[Documentação](../README.md#documentação) · [Backend](backend.md) · [Sessões e recuperação](sessoes.md)

Este guia acompanha a interface 4.1. O histórico ao final preserva as decisões das versões anteriores, inclusive os nomes de componentes que mudaram.

## Encontrar o ponto de alteração

O [App Router](../frontend/src/app) organiza as páginas. Os grupos `(auth)` e `(protected)` separam layouts sem alterar a URL. Os componentes reutilizáveis ficam em [components](../frontend/src/components), os contratos em [types](../frontend/src/types/index.ts) e as chamadas HTTP em [lib/services](../frontend/src/lib/services).

| Tarefa | Onde começar | O que conferir |
|---|---|---|
| Adicionar uma página privada | [Proxy](../frontend/src/proxy.ts), [destinos internos](../frontend/src/lib/auth.ts) e [navegação](../frontend/src/components/layout/navigation.ts) | Acesso direto, recarga, volta após login e permissão efetiva na API. |
| Alterar menus e comandos | [AppShell](../frontend/src/components/layout/AppShell.tsx), [Sidebar](../frontend/src/components/layout/Sidebar.tsx), [BottomNav](../frontend/src/components/layout/BottomNav.tsx) e [CommandMenu](../frontend/src/components/command/CommandMenu.tsx) | A lista `NAV_ITEMS` alimenta os menus. O atributo `primary` seleciona destinos da barra inferior. Teste teclado, toque e o atalho Ctrl+K ou Cmd+K. |
| Alterar visualização de dados | [Tema](../frontend/src/app/globals.css), [primitivos de interface](../frontend/src/components/ui) e [gráficos](../frontend/src/components/charts) | Preserve os tokens do `@theme` e os estados de carregamento, erro e ausência de dados. `TelemetryCard`, `DeltaChip`, `RangeBar`, `Skeleton` e `EmptyState` já cobrem esses casos. |
| Alterar configuração de IA | [AiSettings](../frontend/src/components/settings/AiSettings.tsx), [tipo de provedor](../frontend/src/lib/constants/llm-providers.ts) e [serviço de configuração](../frontend/src/lib/services/configService.ts) | Use o catálogo autorizado pela API tanto para o titular quanto para o administrador. Diferencie configuração ausente, operação local e provedor externo. A chave salva não deve preencher o formulário. |

## Entrada, renovação e destino

O proxy examina os cookies de acesso e de expiração antes de renderizar uma página privada. Quando redireciona ao login, conserva o caminho e a consulta em `redirect`. A função `safeDestination` restringe a volta a caminhos internos conhecidos e usa `/dashboard` como destino padrão. O backend verifica a identidade e a permissão de superadministrador.

O [AuthContext](../frontend/src/contexts/AuthContext.tsx) restaura a conta. O [cliente Axios](../frontend/src/lib/api.ts) coordena a renovação e, onde disponível, usa a API de bloqueios do navegador para sincronizar abas. Ele verifica a sessão antes de enviar uma gravação. Em alterações desse fluxo, confirme que o usuário mantém o formulário e que um único clique resulta em uma única gravação.

## Revisar um laudo

1. O [cadastro de exames](../frontend/src/app/%28protected%29/clinical/page.tsx) envia `request_id` e a data de registro. Depois da criação, abre `/clinical/manual-mapping?id=…`.
2. A [página de mapeamento](../frontend/src/app/%28protected%29/clinical/manual-mapping/page.tsx) acompanha a extração. Tanto essa página quanto o cartão no histórico usam [ClinicalReviewForm](../frontend/src/components/clinical/ClinicalReviewForm.tsx).
3. Preserve o índice de origem de cada linha em `source_index`. O formulário distingue remoções explícitas de campos preservados e envia a revisão esperada. Em conflito de edição, recarregue o laudo antes de reaplicar a alteração.
4. Confira as duas representações do resultado. Um rascunho aparece como “Aguardando revisão”. Um valor confirmado sem classificação disponível aparece como “Sem classificação”. A pesquisa envia texto e estado para a API, inclusive para localizar registros fora da primeira página.
5. Abra o [relatório consolidado](../frontend/src/app/%28protected%29/reports/medical-summary/page.tsx). A apresentação para impressão usa [MedicalReportDocument](../frontend/src/components/report/MedicalReportDocument.tsx) e `window.print()`. A opção de salvar em PDF depende do navegador. Confira a data civil, a identificação do exame, os valores, as unidades e o texto impresso.

## Painel, fotos e registros diários

O [painel](../frontend/src/app/%28protected%29/dashboard/page.tsx) busca até 52 medições, 20 exames confirmados e o índice do dia. `Promise.allSettled` permite mostrar os resultados disponíveis se uma consulta falhar. Erros de exames ou medições aparecem na interface. O índice é opcional nessa tela.

O [gráfico de colesterol](../frontend/src/components/charts/CholesterolChart.tsx) distingue `HDL`, `LDL`, `TRIGLICERIDEOS` e `COLESTEROL_TOTAL` pelo código do catálogo. Essa série aceita valores numéricos em `mg/dL` de exames confirmados. Preserve a referência e a classificação de cada amostra. Os [painéis por especialidade](../frontend/src/components/clinical/SpecialtyPanels.tsx) e a [evolução dos biomarcadores](../frontend/src/components/charts/BiomarkerEvolutionChart.tsx) também dependem da normalização feita pelo servidor.

Na [página física](../frontend/src/app/%28protected%29/physical/page.tsx), confira os cartões pendentes até a conclusão da análise. O [comparador](../frontend/src/components/ui/PhotoComparisonModal.tsx) oferece frente, costas e perfil, com divisor deslizante ou lado a lado. A imagem autenticada é solicitada diretamente ao servidor de arquivos. Preserve o host compartilhado com a sessão e o carregamento sem otimização dessas fotos pelo Next.js.

| Fluxo | Regra para manutenção |
|---|---|
| Água, sono e nascimento | [useLocalDay](../frontend/src/lib/hooks/useLocalDay.ts) atualiza o dia no retorno à aba e na virada da data. Use [datas locais](../frontend/src/lib/dates.ts) e [formatação](../frontend/src/lib/utils.ts) para diferenciar um dia civil de um instante com fuso. |
| Nutrição e treinos | Em [nutrição](../frontend/src/app/%28protected%29/nutrition/page.tsx), refeição e favorito compartilham a gravação. Em [treinos](../frontend/src/app/%28protected%29/training/page.tsx), verifique a paginação e a semana local das medidas. |
| Vitalidade | A [página do índice](../frontend/src/app/%28protected%29/score/page.tsx) indica a cobertura dos dados e distingue registros salvos de dias recalculados. |
| Histórico | O [usePagination](../frontend/src/lib/hooks/usePagination.ts) reinicia a busca ao trocar filtros, ignora respostas superadas e recarrega a primeira página após inserções, inclusive retroativas. |

## PWA e uso sem rede

O [registro da PWA](../frontend/src/components/providers/PwaRegistrar.tsx) inicializa a instalação e registra o [service worker](../frontend/public/sw.js). Mantenha o cache restrito aos recursos públicos previstos. Ao trocar de versão, confira a limpeza dos caches antigos e o acesso à [página sem conexão](../frontend/public/offline.html). A API, as páginas com dados pessoais e os anexos privados ficam fora do cache de navegação offline.

O [serviço de notificações](../frontend/src/lib/services/notificationService.ts) verifica suporte, permissão e preferência da conta. Os avisos locais exigem a aplicação em execução. O texto do aviso é genérico para preservar a privacidade.

## Histórico técnico da interface

As versões indicam a primeira entrega citada na auditoria. Os guias acima descrevem os componentes atuais. As mudanças da API e do banco estão no [histórico do backend](backend.md).

### Navegação e sessão

| ID | Versão | Mudança documentada |
|---|---|---|
| B-4 | v2.3.0 | A proteção da rota administrativa passou a ocorrer antes da renderização pelo middleware do Next.js, hoje `proxy.ts`. |
| M-2 | v2.2.0 | O navegador passou a verificar a expiração da sessão. O resumo cronológico antigo também citava esta entrega em v2.1.0. |
| B-13 | v3.2.0 | O interceptor de `lib/api.ts` deixou de executar `window.location.replace('/login')` nos 401 de `/auth/refresh` e `/auth/me`, permitindo que o contexto concluísse a renovação silenciosa. |
| B-15 | v3.2.0 | A tela de login e o contexto passaram a respeitar `?redirect=…` após autenticar, com validação do destino interno. |
| M-19 | v3.2.0 | O antigo `components/layout/Navbar.tsx` ganhou acesso a `/settings` e menu recolhível para telas menores que `sm`. A navegação atual usa o AppShell. |

### Histórico, formulários e configuração

| ID | Versão | Mudança documentada |
|---|---|---|
| B-1 | v2.1.0 | Correção da divergência entre HTML do servidor e hidratação do navegador causada por `new Date()`. |
| B-2 | v2.1.0 | A interface passou a informar falhas de exclusão. |
| B-3 | v2.1.0 | A confirmação de exclusão passou a usar controles da interface em lugar do `confirm()` nativo. |
| B-5 | v2.1.0 | A seleção de modelos passou a identificar os modelos disponíveis no lugar de nomes genéricos. |
| M-1 | v2.1.0 | O antigo `FallbackForm` passou a abrir com dados da extração. A revisão atual usa `ClinicalReviewForm`. |
| M-3 | v2.3.0 | A apresentação de análises de IA ganhou o componente [AiAnalysisCard](../frontend/src/components/ui/AiAnalysisCard.tsx). |
| M-4 | v2.3.0 | O histórico ganhou paginação incremental com “Ver mais” e `usePagination`. |
| B-14 | v3.2.0 | Removida a leitura inútil de `data['.markers']` em `AiAnalysisCard.tsx`, que sempre retornava `undefined`. |
| M-18 | v3.2.0 | `RecordCard` e `ClinicalCard` passaram a usar `React.memo`. `NewMeasurementForm` e `NewExamForm` isolaram a digitação da renderização de 20 ou mais cartões. |
| M-20 | v3.2.0 | `lib/constants/llm-providers.ts` unificou as listas de modelos e provedores de administração e configurações. Hoje esse arquivo define o tipo e a API fornece o catálogo. |

### Painel, relatórios e recursos pessoais

| ID | Versão | Mudança documentada |
|---|---|---|
| B-6 | v2.1.0 | O painel passou a indicar falhas nas consultas de dados. |
| M-10 | v3.1.0 | Comparador visual “Antes e depois” com divisor interativo. |
| M-11 | v3.1.0 | [Calculadora metabólica](../frontend/src/components/ui/MetabolicCard.tsx) com taxa metabólica basal pela equação de Mifflin–St Jeor e estimativa de gasto energético diário. |
| M-12 | v3.1.0 | Relatório médico consolidado com impressão e possibilidade de salvar em PDF. |
| M-15 | v3.1.0 | [Assistente de saúde](../frontend/src/components/ui/HealthAssistantModal.tsx) em formato de conversa. |
| M-17 | v3.2.0 | `CholesterolChart` e `ImcWeightChart` passaram a carregar sob demanda com `next/dynamic`, `ssr: false` e indicadores de carregamento, reduzindo o código inicial do painel. |
| B-18 | v4.0.0 | A regra de cache por extensão `.png` armazenava fotos autenticadas de qualquer origem. A revisão v2 do cache restringiu a estratégia aos estáticos da própria origem. |
| B-19 | v4.0.0 | O padrão genérico de colesterol classificava HDL e LDL como total. A correção histórica mudou a ordem dos padrões. A versão atual seleciona pelo código do analito. |

## Conferência antes de entregar

Siga a [preparação do ambiente de testes](execucao-e-testes.md) e use contas descartáveis. Em `frontend`, rode `npm run typecheck` e `npm run build`. Com a instalação de teste no ar, execute `npm run test:e2e`. O diretório [e2e](../frontend/e2e) contém cenários de sessão e teclado, revisão clínica, datas em Fortaleza e Tóquio e reconexão em tela pequena. Para mudanças de layout, confira também um aparelho físico e a prévia de impressão.
