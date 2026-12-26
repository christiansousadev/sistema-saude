# Histórico de versões do Sistema Saúde

[Documentação](../README.md#documentação) · [Arquivos por versão](arquivos-por-versao.md) · [Migrações](banco-de-dados.md) · [Auditoria](auditoria.md)

A **Auditoria Técnica e Manual de Operações — Sistema Saúde** foi emitida em **12/11/2026** para a versão **4.0.0**, com classificação interna de Engenharia e Governança de TI. Abrange o monorepo `sistema-saude`, a API FastAPI, a interface Next.js, a infraestrutura Docker e a integração contínua. Este histórico reúne a abertura e a seção 11 do documento e acrescenta a evolução da 4.1.0.

Os resultados registrados descrevem cada entrega. Para avaliar uma instalação específica, siga [execução e testes](execucao-e-testes.md) e registre as evidências do ambiente.

## v4.1.0 · revisão `906a8b7`

- **Sessões e credenciais.** A revogação passou a alcançar os acessos vinculados à sessão. O segundo fator ganhou configuração temporária, troca protegida e recuperação por código de uso único. Convites passaram a usar o fragmento da URL, limite de tentativas e uma sessão curta de leitura. Veja [sessões e compartilhamento](sessoes.md).
- **Registros clínicos.** A revisão do exame preserva a origem dos itens e detecta alterações concorrentes. Rascunhos e resultados confirmados têm estados distintos. A fila em banco permite retomar análises e exclusões. O catálogo da API delimita os destinos de IA disponíveis.
- **Registros cotidianos.** Água, sono e demais registros dependentes do dia civil usam a data do navegador nos fluxos atualizados. Chaves de requisição permitem reconhecer repetições de gravações. A interface recebeu ajustes de navegação, revisão de laudos, impressão e uso em telas pequenas.
- **Infraestrutura.** O Compose separa as migrações da inicialização da API e usa Redis para as cotas. A implantação admite HTTPS com Caddy e um serviço opcional de backup e restauração para armazenamento local. Consulte [operação](operacao.md) e [recuperação](recuperacao.md).

Na validação local da entrega em 26/12/2026, passaram **194 testes Pytest** com 12 avisos e **7 cenários Playwright**. Houve ensaios integrados com Docker, ciclo de atualização, reversão e nova atualização no PostgreSQL 16 e conferência no PostgreSQL 17. O ensaio de restauração sem rede recuperou 11 contas sintéticas e 14 anexos em 6 segundos. Esse tempo cobre a etapa automatizada com a amostra de teste. Uma recuperação completa de produção inclui infraestrutura, segredos, verificação dos dados e retomada de acesso.

## v4.0.0 · 12/11/2026

### Funcionalidades

- O tema ganhou tokens semânticos em `@theme` e componentes `TelemetryCard`, `DeltaChip`, `RangeBar`, `Skeleton` e `EmptyState`. A navegação passou a usar barra lateral, barra inferior e menu de comandos por Ctrl+K. O painel recebeu indicadores, dicas nos gráficos e períodos predefinidos.
- O catálogo clínico e `biomarker_results` normalizaram resultados para painéis por especialidade. O módulo de nutrição passou a acompanhar calorias e macronutrientes com cálculos em `metabolic.py`. Os treinos passaram a admitir comparação com a evolução corporal.
- O Vitality Score passou a apresentar uma pontuação determinística com explicação e histórico. O sono passou a ser registrado em `sleep_minutes`. A exportação dos dados do titular passou a incluir nutrição, treinos e pontuação.
- A abstração `StorageBackend` passou a permitir `LocalStorage` e `S3Storage`, inclusive Cloudflare R2. Após conferir a propriedade do arquivo, o servidor pode redirecionar a leitura com HTTP 307 para uma URL pré-assinada.

### Falhas e verificação

| Registro | Sintoma e correção na entrega |
|---|---|
| B-16 | Fotos e laudos retornavam 404 porque `/uploads/{subfolder}/{filename}` só aceitava dois segmentos. `{subfolder:path}` passou a acomodar `<tipo>/<user_id>` antes do arquivo. A exigência desses dois componentes também impediu omitir o proprietário. Cobertura em [test_storage_backends.py](../backend/tests/test_storage_backends.py). |
| B-17 | A exportação consultava `PhysicalEvolution.visceral_fat` e `ClinicalTest.title`, atributos inexistentes. Uma conta vazia ocultava o erro. As consultas foram revistas e o nome passou a vir de `extracted_data.exam_type`. O [teste de exportação](../backend/tests/test_vitality_score.py) passou a incluir registros preenchidos. |
| B-18 | O service worker guardava fotos autenticadas por causa de uma regra geral para `.png`. O cache v2 restringiu a política a estáticos da mesma origem. O [service worker atual](../frontend/public/sw.js) identifica o cache como `sistema-saude-v5`. |
| B-19 | `CholesterolChart` tratava HDL e LDL como colesterol total porque o padrão genérico vinha primeiro. A ordem foi ajustada e a implementação atual usa o código do analito. |

A entrega registrou **108 testes aprovados**, build do Next.js concluído e migrações verificadas no PostgreSQL 16 com atualização, reversão e nova atualização.

**Pendência de fuso horário registrada na 4.0.** Água e sono usavam `date.today()` no servidor. Com contêiner em UTC, a partir das 21h no horário de Brasília ou de Fortaleza um registro podia cair no dia seguinte. Nutrição, treino e pontuação já usavam data local. Na 4.1, confira o envio do dia civil pelo navegador e teste clientes que omitem a data, pois nesses casos o servidor ainda fornece o valor padrão.

## v3.3.0 · 15/10/2026

As três fases de evolução acrescentaram a linha do tempo de biomarcadores com faixas de referência, hábitos e hidratação no PostgreSQL com histórico de sete dias, circunferências e indicadores de relação cintura-quadril (RCQ) e cintura-estatura (RCEst). O comparador passou a mostrar fotos de frente, costas e perfil.

Também chegaram o resumo executivo por IA, perguntas para a consulta, acompanhamento de medicamentos e suplementos, acesso médico temporário e exportação em ZIP com JSON, CSVs e termo legal. A entrega incluiu uma migração Alembic unificada. Os registros M-23 a M-30 estão detalhados [por arquivo](arquivos-por-versao.md).

| Recurso | Entrega original e evolução |
|---|---|
| Acesso de convidados | O link histórico `/share/[token]` expirava e admitia PIN de 4 a 8 dígitos verificado por bcrypt. A pré-validação era descrita como `/public/reports/share/{token}/check`. Hoje o link usa `/share/r#<identificador>`. As operações POST `check`, `unlock` e `view` ficam sob `/api/v1/public/reports/share/`. Emitir um link sem PIN requer confirmação explícita. |
| Alertas no resumo | O módulo de correlação incluiu regras como creatina e creatinina, estatinas e CPK/AST/ALT, vitamina D e cálcio. São exemplos históricos de regras do software. A leitura dos resultados requer revisão humana. |
| Autenticação | O cadastro de TOTP por QR ou chave manual e o desafio de seis dígitos no login passaram a aceitar aplicativos autenticadores como Google Authenticator. |
| Aplicação instalável | A PWA ganhou manifesto, service worker e suporte sem conexão. A auditoria chamava os lembretes de hidratação e medicação de “Web Push”. Na implementação atual, os avisos locais exigem permissão e aplicação em execução. Veja [interface](frontend.md). |

**Divergência no documento de origem.** O registro de alterações informava 33 testes aprovados. A abertura da mesma auditoria indicava 36 aprovados e build do Next.js concluído. O documento não identificava as execuções que explicariam a diferença.

## v3.2.0 · 23/09/2026

A versão tratou o acúmulo dos limites no SlowAPI (C-5), aplicou cotas às rotas de IA e configurou tempos de espera do cliente OpenAI (B-12). Reforçou `ClinicalDataUpdate` (B-11) e a leitura de uploads em blocos com limite de 10 MiB (S-9).

A interface passou a proteger `/reports` (S-7), ocultar credenciais salvas (S-8), carregar Recharts sob demanda (M-17), reduzir renderizações do histórico (M-18) e oferecer menu móvel (M-19). O OCR local ganhou Tesseract (M-21). A suíte chegou a **26 testes aprovados** (M-22).

## v3.1.0 · 31/08/2026

Entraram 19 testes Pytest, o fluxo de GitHub Actions, o comparador antes/depois com controle deslizante, a calculadora de TMB e TDEE, o relatório médico em PDF, as tendências de biomarcadores e o assistente de IA.

## Entregas de 16/06/2026

| Versão | Registro |
|---|---|
| v3.0.0 | Pool configurável (B-7), rotação da credencial de renovação (M-5a) e renovação automática no `AuthContext`. |
| v2.3.0 | Middleware Next.js (B-4), `AiAnalysisCard` (M-3), paginação com `usePagination` e “Ver mais” (M-4), tipagem de JSONB (M-8) e processamento assíncrono de IA (M-9). |
| v2.2.0 | JWT em cookie `HttpOnly` (S-1). O logout e o `AuthContext` passaram a operar com cookies. |
| v2.1.0 | Registros C-1 a C-4, S-2 a S-6, B-1, B-2, B-3, B-5, B-6, B-8, B-9, B-10, M-1, M-2, M-5b, M-6 e M-7. Os detalhes estão em [segurança](seguranca.md), [backend](backend.md) e [frontend](frontend.md). |
| v2.0.0 | Auditoria inicial do sistema. |

O registro da 2.1 inclui M-2, embora a ficha individual da mudança esteja datada da 2.2. As [migrações](banco-de-dados.md) preservam ainda os marcos de esquema 1.0 e 1.1 anteriores à auditoria inicial.
