# Auditoria de infraestrutura e qualidade

[Documentação](../README.md#documentação) · [Histórico](historico.md) · [Execução e testes](execucao-e-testes.md) · [Segurança](seguranca.md)

[Mapa das seções da auditoria de 2026](#onde-encontrar-cada-seção-da-auditoria) · [Situação da infraestrutura](#situação-da-infraestrutura) · [Checklist de revisão](#como-registrar-uma-revisão)

## Situação da infraestrutura

A seção 9 da auditoria de 12/11/2026 acompanhava seis iniciativas. A coluna do repositório identifica o que a equipe consegue verificar no código da versão 4.1. A comprovação de que um serviço está ativo exige evidência do ambiente correspondente.

| ID | Entrega e situação em 4.0 | O que verificar na versão 4.1 |
|---|---|---|
| I-1 | GitHub Actions concluído na 3.1 | O [workflow](../.github/workflows/ci.yml) executa integração contínua. Confira os resultados e artefatos da revisão a entregar. A [implantação](operacao.md) continua sendo uma etapa do operador. |
| I-2 | Suporte a AWS S3 e Cloudflare R2 concluído na 4.0 | Para usar `STORAGE_BACKEND=s3`, provisione o bucket, configure permissões e planeje a cópia com o [script de migração](../backend/scripts/migrate_uploads_to_s3.py). Verifique o inventário, a leitura autenticada e a recuperação dos objetos antes de desativar a cópia local. |
| I-3 | Banco gerenciado planejado | RDS, Supabase e Neon eram opções em avaliação. O Compose inclui PostgreSQL. Para adotar um serviço externo, revise o destino de API, migrações e backup, TLS, cotas de conexões, rede e restauração em homologação. |
| I-4 | Prometheus e Grafana planejados para latência e pool | Examine `/health`, `/ready` e logs da API. Para monitoramento externo, acompanhe tempo de resposta, espera no pool, erros e idade da última cópia. A pilha Prometheus/Grafana permanece uma proposta. |
| I-5 | Planejado `pg_dump` diário com retenção de 30 dias | O [serviço opcional de backup](../compose.backup.yml) cobre banco e anexos locais. Faz uma cópia de imediato, testa a restauração e aguarda 23 horas após sucesso. O Restic retém 30 diárias e 8 semanais. Confirme a ativação, a cópia externa e o [ensaio de recuperação](recuperacao.md). Para S3, valide a recuperação dos objetos separadamente. |
| I-6 | Pytest concluído na 4.0 com 108 testes aprovados | Execute as [verificações da revisão](execucao-e-testes.md), incluindo banco, navegador e instalação integrada. Registre a quantidade e o resultado desta execução. Veja os [marcos anteriores](historico.md). |

## Como registrar uma revisão

Na seção 10 original, os **34 itens** estavam marcados como concluídos. As caixas abaixo ficam abertas para reutilização em cada entrega. As versões entre parênteses indicam o marco registrado na auditoria, mesmo quando o mecanismo mudou.

1. Identifique revisão Git, ambiente, data e responsável. Prepare duas contas comuns isoladas e uma administrativa com dados fictícios.
2. Use uma cópia da lista para registrar o resultado de cada verificação. Se um item falhar ou não se aplicar, registre o motivo e o encaminhamento.
3. Anexe o identificador da execução de CI ou a saída sanitizada do teste. Remova credenciais, cookies, identificadores de pacientes, documentos e URLs temporárias das evidências.

### Segurança do backend

- [ ] Cadastre e autentique uma conta sintética. Verifique o uso de bcrypt nativo para gerar e validar o hash da senha.
- [ ] Confira que o JWT usa HS256 e que, em ambiente isolado, a API recusa `SECRET_KEY` ausente ou vazia.
- [ ] Confira a evidência da rotação de `SECRET_KEY` e o impacto sobre sessões e dados legados. A primeira rotação foi registrada na 2.1.
- [ ] Com duas contas, teste listagem, leitura, alteração e remoção de recursos privados. Confira o filtro por `user_id` e a ausência de dados da outra conta nas respostas (3.2).
- [ ] Envie um arquivo com extensão fora da lista permitida. Confirme a rejeição e a ausência de objeto persistido.
- [ ] Confira a rejeição de assinatura incompatível com HTTP 415 e o corte de arquivo acima de 10 MiB com HTTP 413 durante a leitura em blocos (3.2).
- [ ] Verifique os usuários dos processos de aplicação nas imagens finais. A API usa `appuser` e o Next.js usa `nextjs`, ambos com UID 1001.
- [ ] Inspecione os logs JSON da API em sucesso e falha. Verifique a correlação pelo identificador de requisição e a ausência de segredos e conteúdo clínico nos loggers examinados.
- [ ] Confira a derivação Fernet com HKDF-SHA256 e execute os testes de leitura de registros cifrados após rotação (2.1).
- [ ] Confira as cotas do login e das operações de IA em [limiter.py](../backend/app/core/limiter.py) e nas rotas. Em QA, valide o compartilhamento de contadores pelo Redis (3.2).
- [ ] Confira `internal: true` na rede do banco e do Redis. Na composição de produção confira as portas expostas pelo proxy (2.1).
- [ ] Em `/uploads`, teste sessão ausente, titular correto, outra conta e caminho sem proprietário. Confira o uso do verificador compartilhado de sessão (3.2).
- [ ] Renove a sessão e reapresente a credencial consumida. Verifique a revogação da família afetada e a continuidade de outro login independente (3.2).
- [ ] Simule lentidão com um cliente de IA de teste. Na 3.2 o cliente usava 30 segundos e duas novas tentativas. Hoje [llm_service.py](../backend/app/services/llm_service.py) define 14 segundos, 4 para conexão e `max_retries=0`. Confira também a recuperação pela fila.

### Backend e engenharia

- [ ] Execute a suíte Pytest e examine falhas, avisos e testes ignorados. A linha de base da 3.2 era de 26 testes aprovados.
- [ ] Confira a execução do GitHub Actions para o commit avaliado e o resultado de cada etapa (3.1).
- [ ] Processe uma imagem em português com `pytesseract` e um PDF com texto via `pdfplumber`. Confira o resultado na revisão manual (3.2).
- [ ] Cadastre resultados consecutivos comparáveis e confira ordenação, variação e tratamento de histórico insuficiente no motor de tendências (3.1).
- [ ] Consulte `GET /api/v1/reports/summary` com dados de teste. Confira o conteúdo por titular e examine o volume de consultas para históricos extensos (3.2).
- [ ] Teste `POST /api/v1/assistant/chat` com dados sintéticos e confira o contexto enviado e o comportamento sem provedor disponível (3.1).
- [ ] Teste envio, processamento e retomada de uma análise após interrupção. O fluxo original usava `BackgroundTasks` (2.3). A versão atual registra tarefas no PostgreSQL.
- [ ] Confira os quatro parâmetros `DB_*` do pool e calcule o total de conexões para todos os processos conforme o [guia de ambiente](ambiente.md) (3.0).

### Interface e experiência de uso

- [ ] Selecione dois registros com fotos e use o controle deslizante do comparador. Confira datas, ângulo e diferenças entre medidas (3.1).
- [ ] Confira o cálculo de TMB por Mifflin-St Jeor, o gasto diário estimado (TDEE) e as metas calóricas com entradas sintéticas conhecidas (3.1).
- [ ] Abra a prévia de impressão do relatório e salve um PDF. Confira `@media print`, margens, quebras, datas e campos ausentes (3.1).
- [ ] Abra `HealthAssistantModal`, envie uma pergunta e confira resposta, erro e fechamento pelo teclado (3.1).
- [ ] Após entrar e renovar, confira que os tokens estão em cookies `HttpOnly` e ausentes do `localStorage` (2.2).
- [ ] Sem sessão, abra diretamente `/reports`, `/dashboard` e `/admin`. Confira o [proxy do Next.js](../frontend/src/proxy.ts) e o controle administrativo na API (3.2).
- [ ] Confira o retorno após login com `redirect` interno permitido e a volta segura ao painel quando o destino é externo ou inválido (3.2).
- [ ] Salve uma credencial fictícia de IA e reabra as configurações do titular e do administrador. Confira a ausência da chave salva na resposta, nos campos e no DOM (3.2).
- [ ] Simule rede lenta e confira carregamento sob demanda de gráficos Recharts com `next/dynamic` e indicadores de espera (3.2).
- [ ] Digite nos formulários com histórico extenso. No perfil de renderização, confira o isolamento dos formulários e os cartões com `React.memo` (3.2).
- [ ] Em tela pequena, confira navegação, teclado, toque e acesso às configurações de IA. O antigo menu da `Navbar` evoluiu para a estrutura atual de navegação (3.2).
- [ ] Confira se administração e configurações usam os mesmos provedores autorizados. Na 3.2 a lista ficava em `lib/constants/llm-providers.ts`. Hoje a API fornece o catálogo.

## Verificações adicionais da versão 4.1

Complete a revisão com os cenários de [segundo fator, recuperação e revogação de convites](sessoes.md), edição concorrente de laudos e repetição de gravações no [backend](backend.md), datas locais e cache da [interface](frontend.md), [migração do banco](banco-de-dados.md) e [restauração isolada](recuperacao.md). Registre separadamente as integrações dependentes do provedor ou do ambiente de produção.

## Onde encontrar cada seção da auditoria

A **Auditoria Técnica e Manual de Operações — Sistema Saúde**, versão 4.0.0 de 12/11/2026, foi distribuída pelos guias abaixo. A documentação de uso interno de Engenharia e Governança de TI foi conferida na revisão `906a8b7` da versão 4.1.0. Os identificadores originais permitem localizar cada registro nos guias.

| Origem | Conteúdo | Destino |
|---|---|---|
| Abertura | Escopo, classificação, destaques das versões 4.0 e 3.3, falhas B-16 a B-19 e pendência de fuso horário | [Histórico](historico.md) |
| 1 | Propósito, tecnologias, redes, serviços e rotas | [Arquitetura](arquitetura.md) e [API](api.md) |
| 2 | Governança, autenticação, senhas, cifragem e propriedade dos recursos | [Segurança](seguranca.md), [sessões](sessoes.md) e [rotação](rotacao.md) |
| 3 | Falhas críticas C-1 a C-5 | [Histórico de falhas críticas](seguranca.md#histórico-de-falhas-críticas) |
| 4 | Correções de segurança S-1 a S-9 | [Histórico de segurança](seguranca.md#histórico-de-segurança) |
| 5 | Erros e qualidade B-1 a B-15, complementados pelos quatro registros da abertura | [Histórico do backend](backend.md#histórico-técnico-do-backend) e [da interface](frontend.md#histórico-técnico-da-interface) |
| 6 | Componentes, sessão, navegação, formulários e gráficos | [Desenvolvimento da interface](frontend.md) |
| 7 | Persistência, extração, tendências, validação e integração contínua | [Desenvolvimento do backend](backend.md) |
| 8 | Docker, primeiro superadministrador, Pytest e build do frontend | [Execução e testes](execucao-e-testes.md) |
| 9 | Seis iniciativas I-1 a I-6, estado no repositório e dependências de implantação | [Situação da infraestrutura](#situação-da-infraestrutura) |
| 10 | Lista reutilizável com 14 verificações de segurança, 8 de engenharia e 12 de interface | [Como registrar uma revisão](#como-registrar-uma-revisão) |
| 11 | Mudanças e resultados registrados por versão | [Histórico de versões](historico.md) |
| A | Parâmetros de configuração, obrigatoriedade, padrões e unidades | [Ambiente](ambiente.md) |
| B | Nove migrações até a 4.0, três da 4.1 e mapa das tabelas | [Banco de dados](banco-de-dados.md) |
| C | 56 registros de alterações de arquivos nas versões 3.1, 3.2 e 3.3, incluindo M-23 a M-30 | [Arquivos por versão](arquivos-por-versao.md) |

A numeração M segue o documento de origem. A entrada M-5 aparece no histórico de migrações. As fichas distinguem M-5a e M-5b e passam de M-12 para M-14. Para escolher comandos, nomes de rotas e limites, consulte os guias da versão instalada. Use o histórico para identificar quando e por que o comportamento mudou.
