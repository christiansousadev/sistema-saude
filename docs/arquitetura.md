# Arquitetura do Sistema Saúde

[Documentação](../README.md#documentação) · [API](api.md) · [Operação](operacao.md)

**Referência da versão 4.1.0** · Corresponde aos itens 1.1 a 1.3 da auditoria de 12/11/2026. O [inventário da API](api.md) cobre o item 1.4.

O titular usa o navegador para manter um histórico de saúde, revisar documentos e preparar informações para consulta. A interface Next.js envia requisições à API FastAPI. O PostgreSQL guarda os registros, as revisões e as tarefas. Os arquivos ficam em armazenamento privado. O titular decide se usa um modelo de IA e se compartilha o relatório.

## Funcionalidades e dados

| Área | Entrada | Resultado e limite de uso |
|---|---|---|
| Evolução física | Data, peso, percentual de gordura, massa muscular, circunferências e fotos de frente, costas e perfil | O histórico permite acompanhar a evolução com fotos semanais. A foto frontal pode iniciar uma análise assíncrona. No modo local a aplicação confere os metadados da imagem e indica revisão manual. As medidas são informadas pelo usuário. |
| Comparador | Duas avaliações com fotos | [Comparação visual](../frontend/src/components/ui/PhotoComparisonModal.tsx) com divisor ajustável ou fotos lado a lado, seleção de ângulo e variação das medidas disponíveis. |
| Metabolismo e metas | Altura, peso, sexo, idade obtida da data de nascimento ou informada e atividade | O [serviço metabólico](../backend/app/services/metabolic.py) estima o metabolismo basal pela equação de Mifflin–St Jeor, o gasto diário e as metas de calorias e macronutrientes. |
| Nutrição | Metas, refeições, calorias, macronutrientes e favoritos | Totais e adesão por dia local. A refeição pode criar um favorito na mesma transação. |
| Exames clínicos | PDF, imagem ou preenchimento manual | A [extração local](../backend/app/services/cv_service.py) usa pdfplumber e OCR com Tesseract. Também há extração por modelo de IA. O titular confere marcadores, unidades, faixas, laboratório e data quando disponíveis. A revisão preserva o conteúdo original e o histórico de edições. |
| Biomarcadores | Resultados de exames confirmados e catálogo de nomes equivalentes | Painéis por especialidade, linha do tempo, variação percentual e alertas de tendência quando as unidades são compatíveis. Um resultado sem referência aplicável pode ficar sem classificação. |
| Hábitos e medicamentos | Água, sono, atividade diária, medicamentos e suplementos ativos ou pausados | Diário, metas de água, lembretes locais opcionais e alertas de possíveis relações entre substâncias e marcadores. A aplicação precisa estar em execução para os lembretes. |
| Treinos | Exercícios próprios ou do catálogo, sessões, séries, repetições e cargas | Agregação por semana local e estimativa de correlação com a evolução corporal quando há registros suficientes. |
| Vitality Score | Sono, exames, treinos, hidratação e nutrição | Índice com contribuição por área e cobertura dos dados. A série distingue registros salvos de dias recalculados. Dados insuficientes limitam a interpretação. |
| Relatório e compartilhamento | Histórico físico e clínico, hábitos, medicações e demais dados consolidados pelo [serviço de resumo](../backend/app/services/medical_summary.py) | O navegador usa o [documento de relatório](../frontend/src/components/report/MedicalReportDocument.tsx) e estilos de impressão para imprimir ou salvar PDF. O titular pode criar um convite temporário revogável. |
| Assistente | Perguntas em linguagem natural e contexto da conta | Conversa, síntese executiva e perguntas para o médico. O [assistente](../backend/app/api/endpoints/assistant.py) também oferece respostas por regras locais. |
| Exportação | Registros do titular e opção de incluir originais | ZIP com arquivos estruturados, inventário de anexos e indicação de arquivos ausentes. O pacote baixado contém informações privadas. |

A navegação inclui barra lateral, barra inferior em telas pequenas e busca de comandos com `Ctrl+K` ou `Cmd+K`. A [PWA](../frontend/public/sw.js) mantém recursos estáticos da mesma origem e uma página de indisponibilidade. Sem rede, os formulários não oferecem gravação para sincronização posterior.

## Fluxos que afetam a consistência

**Entrada e autorização.** O [proxy do Next.js](../frontend/src/proxy.ts) verifica os cookies de acesso e expiração antes da renderização e preserva o destino do login. O [contexto da interface](../frontend/src/contexts/AuthContext.tsx) coordena a sessão com o [cliente HTTP](../frontend/src/lib/api.ts). A [API](../backend/app/core/deps.py) confere token, conta ativa e autorização. As rotas administrativas exigem superadministrador. Os originais permanecem restritos ao titular. Veja [sessões e convites](sessoes.md).

**Recebimento e revisão de laudos.** O navegador envia o arquivo com `request_id`. A API valida tamanho e formato, salva o objeto, registra o exame como rascunho e agenda a extração. O cliente consulta o resultado pelo ID. A [revisão](../backend/app/services/clinical_review.py) aceita alterações parciais e remoções explícitas. A confirmação sincroniza os valores normalizados com o [catálogo](../backend/app/services/biomarker_catalog.py). Relatórios, tendências e índice usam os dados confirmados. Um cliente legado que envia arquivo sem `request_id` ainda obtém a extração inicial durante a requisição.

**Processamento e exclusão.** A [fila](../backend/app/services/jobs.py) usa a tabela `pending_jobs`. A criação do registro e do trabalho ocorre na mesma transação. Uma tarefa em segundo plano pode acordar a fila após a requisição. Um processo periódico na API também procura trabalhos pendentes. A reserva expira após dez minutos, de modo que outro processo possa retomar a tarefa. Após três tentativas com erro, uma análise fica disponível para recuperação pelo operador. As exclusões continuam em espera até a remoção do arquivo. Consulte os procedimentos de [operação](operacao.md).

**Seleção da IA.** A [configuração](../backend/app/services/ai_configuration.py) determina se o processamento ocorre localmente ou usa um serviço compatível com Chat Completions. O [catálogo de destinos](../backend/app/services/ai_providers.py) contempla OpenAI, Gemini, Claude, Grok e DeepSeek, além de bases explicitamente autorizadas pelo operador. Um serviço local como Ollama depende de endereço autorizado e interface compatível. Antes de usar um modelo, confirme que aceita o tipo de entrada. Se a seleção mudar durante a espera, a [tarefa de extração](../backend/app/services/ai_factory.py) usa o processamento local. O cliente [LLM](../backend/app/services/llm_service.py) define 4 segundos para conexão, 14 segundos como timeout padrão das operações de rede e zero repetições automáticas pelo SDK. O tempo total de uma tarefa inclui leitura do arquivo e processamento da fila.

## Tecnologias da versão 4.1

As versões abaixo vêm dos [pacotes travados do frontend](../frontend/package-lock.json), das [dependências de execução](../backend/requirements.txt), das [dependências de desenvolvimento](../backend/requirements-dev.txt) e dos Dockerfiles do [frontend](../frontend/Dockerfile) e [backend](../backend/Dockerfile).

| Camada | Componentes |
|---|---|
| Interface | Node.js 22, Next.js 16.4.6 em modo standalone, React 19.2.4 com Context API, TypeScript 5.9.3 em modo estrito, Tailwind CSS 4.3.5, fontes Geist, Recharts 3.8.1 com carregamento sob demanda, Axios 1.21.1, React Hook Form 7.79.0 e Zod 4.6.7. |
| API | Python 3.12, FastAPI 0.135.4, Uvicorn 0.32.1, Pydantic 2.14.4 e pydantic-settings 2.6.1. |
| Persistência | PostgreSQL 16 em Alpine, colunas relacionais e JSONB, SQLAlchemy 2.0.36 com `Mapped`, Alembic 1.14.0 e pool configurável. O padrão usa cinco conexões por processo (`DB_POOL_SIZE`) e até dez adicionais (`DB_MAX_OVERFLOW`). |
| Sessões e limites | bcrypt, python-jose com JWT, PyOTP, cryptography com Fernet e HKDF, SlowAPI com Redis 7.4 no Compose. O Redis armazena contadores temporários por IP. |
| Documentos e modelos | python-magic e libmagic, Pillow, pdfplumber, pypdfium2, pytesseract e Tesseract com português. O cliente de modelos usa o SDK OpenAI 1.109.1 e HTTPX. O acesso S3 usa boto3. |
| Entrega | [GitHub Actions](../.github/workflows/ci.yml) executa verificações Python e TypeScript, Pytest, imagens Docker, migrações PostgreSQL, testes de integração e navegador com Playwright, restauração e inventário da revisão. A implantação é uma etapa separada. |

## Serviços e redes

### Ambiente local

A configuração de [Docker Compose](../docker-compose.yml) publica as portas de desenvolvimento somente no endereço de loopback do host. O navegador acessa tanto as páginas quanto a API. Dentro da rede Docker os serviços se comunicam pelo nome do serviço e pela porta interna.

| Serviço | Endereço padrão no host | Redes | Estado ou função |
|---|---|---|---|
| `frontend` | `127.0.0.1:3000` | `external` | Serve o Next.js. A verificação lê `/login`. |
| `backend` | `127.0.0.1:8000` | `external`, `internal` | Atende a API e os anexos autenticados. A verificação lê `/ready`. |
| `db` | `127.0.0.1:5435` → `db:5432` | `internal`, `db_tools` | Mantém o banco no volume `postgres_data`. |
| `migrate` | Sem porta publicada | `internal` | Usa a imagem da API para executar `alembic upgrade head` e encerra ao terminar. |
| `redis` | Sem porta publicada | `internal` | Atende em `redis:6379`. Os contadores são voláteis. |

A rede `internal` é isolada. A rede `db_tools` dá suporte ao acesso local ao PostgreSQL. Ajuste `WEB_PORT`, `API_PORT` e `DB_PORT` para mudar as portas do host. As URLs públicas da API e dos arquivos entram na compilação do frontend. Mantenha o mesmo nome de host nas URLs e confira as origens permitidas.

Na inicialização, o Compose aguarda o PostgreSQL antes de migrar. A API depende do término bem-sucedido da migração e do Redis saudável. A API prepara o armazenamento e o catálogo de biomarcadores antes de atender. O frontend aguarda a prontidão da API. Use [o roteiro de implantação](operacao.md) para conferir os serviços.

### Produção e cópias

A [sobreposição de produção](../compose.production.yml) publica somente as portas 80 e 443 do Caddy. O [proxy](../ops/Caddyfile) encaminha `/api/*`, `/uploads/*`, `/health` e `/ready` ao backend e as páginas ao frontend. O Caddy alcança a API pela rede `proxy` e o Next.js pela rede `public`. PostgreSQL e Redis ficam apenas em `internal`.

O [armazenamento](../backend/app/services/storage.py) usa por padrão o volume `uploads_data` em `/app/uploads`. Uma instalação pode configurar S3, Cloudflare R2 ou serviço compatível. O [perfil de backup](../compose.backup.yml) usa Restic para o banco, as chaves e os anexos **locais**. O contêiner `restore-test` restaura sem rede em instância descartável. Para objetos remotos, planeje a cópia e a recuperação junto ao provedor. Consulte [recuperação](recuperacao.md) e [rotação de chaves](rotacao.md).

## Como interpretar a auditoria de 2026

O inventário 4.0 citava Next.js 16.2.9, FastAPI 0.115.5, SDK OpenAI 1.57.0 com timeout de 30 segundos e duas repetições, e “Edge Middleware”. A tabela atual identifica as versões usadas pelo projeto e o arquivo `proxy.ts`. A contagem de 26 testes correspondia à etapa 3.2. A abertura da auditoria registrou 36 na 3.3 e 108 na 4.0. Consulte a execução da CI da revisão que será instalada para conferir os resultados atuais.

A topologia antiga mostrava somente frontend, API e banco. O Compose atual separa migração e limite de requisições e admite proxy HTTPS e cópias opcionais. A pendência histórica sobre água e sono no dia UTC é tratada pelo envio do dia civil do navegador. Clientes que omitem a data ainda dependem do relógio do servidor em diversas rotas.
