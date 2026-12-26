# Desenvolvimento do backend

[Documentação](../README.md#documentação) · [Interface](frontend.md) · [Arquitetura](arquitetura.md) · [Execução e testes](execucao-e-testes.md)

Este guia acompanha a versão 4.1. As tabelas ao final preservam as entregas registradas entre as versões 2.1 e 4.0. Para alterar uma rotina, confira primeiro o fluxo atual e os testes que exercitam a regra.

## Alterar um recurso da API

1. Localize o manipulador em [endpoints](../backend/app/api/endpoints). A [aplicação FastAPI](../backend/app/main.py) registra os roteadores e as políticas comuns. Reutilize as [dependências de autenticação](../backend/app/core/deps.py) e filtre os registros pelo titular antes de consultar, alterar ou remover.
2. Atualize os [contratos Pydantic](../backend/app/schemas), inclusive a resposta e os campos opcionais de registros antigos. Confira os [tipos da interface](../frontend/src/types/index.ts) e os [clientes HTTP](../frontend/src/lib/services).
3. Para alterações persistentes, revise os [modelos SQLAlchemy](../backend/app/db/models.py) e as [migrações Alembic](../backend/alembic/versions). Confira também a exportação de dados e a exclusão da conta. Consulte o [guia do banco](banco-de-dados.md).
4. Teste tanto a resposta imediata quanto a releitura com outra sessão de banco. Inclua dados de duas contas para verificar o isolamento, um registro antigo e uma falha durante a gravação.

O [pool de conexões](../backend/app/db/session.py) usa os padrões da [configuração](../backend/app/config.py). Cada processo mantém até 5 conexões no pool (`DB_POOL_SIZE`), admite 10 extras (`DB_MAX_OVERFLOW`), espera até 10 segundos por conexão (`DB_POOL_TIMEOUT`) e recicla conexões com 1.800 segundos de uso (`DB_POOL_RECYCLE`). Ao multiplicar processos ou réplicas, reserve capacidade para migrações e operações administrativas no PostgreSQL.

## Do envio do exame à confirmação

O [roteador clínico](../backend/app/api/endpoints/clinical.py) e o [serviço de revisão](../backend/app/services/clinical_review.py) compartilham a preparação dos resultados e a leitura de laudos antigos.

1. Em `POST /api/v1/clinical/`, envie `recorded_at` e um UUID em `request_id`. Reutilize a mesma chave ao repetir a mesma operação. O servidor procura o par titular e chave antes de gravar. Com arquivo e chave, cria um rascunho com `is_validated=false`, marca a extração como `pending` e grava a tarefa na mesma transação. Clientes antigos que enviam arquivo sem a chave aguardam a extração na própria requisição.
2. A extração preenche o rascunho. Ao atualizar por `PATCH /api/v1/clinical/{id}/data`, use [ClinicalDataUpdate](../backend/app/schemas/clinical.py). O objeto `extracted_data` exige `engine` (`llm`, `local_cv` ou `manual`), `status` e de 1 a 500 marcadores para confirmação. Informe nome e valor. O esquema aceita resultados textuais e preserva campos adicionais do extrator.
3. Mantenha `source_index` nas linhas existentes e indique remoções em `removed_indices`. Envie a revisão lida em `expected_revision`. A atualização bloqueia a linha e verifica a revisão informada. Em conflito, recarregue o exame para conferir as mudanças antes de reenviar.
4. A confirmação sincroniza os resultados para os painéis. Ao incluir um analito no [catálogo](../backend/app/services/biomarker_catalog.py), verifique nomes alternativos, especialidade, unidade, referência e polaridade. Confira a [série histórica](../backend/app/services/biomarker_trends.py) e o [resumo consolidado](../backend/app/services/medical_summary.py) com resultados confirmados e rascunhos.

Na listagem de exames, `skip` começa em zero e `limit` aceita de 1 a 100, com padrão 20. O parâmetro `validated_only` restringe a consulta a laudos confirmados. Com texto em `q` ou filtro específico de `state`, a API percorre o histórico em lotes de 50 e aplica o filtro antes de compor a página e o total. A busca inclui os nomes alternativos do catálogo.

| Estado | Regra |
|---|---|
| `todos` | Aceita todos os exames que satisfazem os outros filtros. |
| `pendentes` | Exame ainda sem confirmação. |
| `alertas` | Exame confirmado com ao menos um marcador alto ou baixo. |
| `normais` | Exame confirmado com marcadores e todos classificados como normais. Um valor sem classificação não satisfaz o filtro. |

## Processamento em segundo plano

O [serviço de tarefas](../backend/app/services/jobs.py) persiste trabalhos de extração, análise da foto frontal e exclusão em `PendingJob`. O despacho imediato por `BackgroundTasks` complementa a varredura periódica quando `JOB_WORKER` está habilitado.

- Cada despacho processa até cinco tarefas. A seleção usa `FOR UPDATE SKIP LOCKED`. Uma tarefa reservada volta a ficar disponível após dez minutos se a execução for interrompida. Mantenha o processamento seguro para repetições.
- A fila limita análises por titular e tipo com `MAX_PENDING_JOBS`. Ao atingir esse limite, a criação devolve HTTP 429. Depois de três tentativas com erro, a tarefa de análise para e o registro ainda pendente recebe `failed`. Exclusões continuam com intervalo crescente de até uma hora.
- A [seleção do motor](../backend/app/services/ai_factory.py) compara a configuração ativa com a do enfileiramento. Mudanças de configuração, provedor, URL ou modelo impedem o envio ao novo destino. A rotação isolada da chave preserva o destino. Falhas do provedor também levam ao processamento local. Se a leitura local falhar, a resposta indica revisão manual.
- A [extração local](../backend/app/services/cv_service.py) aproveita texto de PDFs e usa Tesseract em português para OCR. Ao mexer na imagem do backend, confira o idioma `por`, os limites de páginas e pixels e o tempo disponível por leitura.
- O [cliente de IA](../backend/app/services/llm_service.py) da versão 4.1 usa `httpx.Timeout(14.0, connect=4.0)` e `max_retries=0`. O cliente HTTP desabilita redirecionamentos e configuração por variáveis do ambiente. As tentativas da fila e as do cliente são independentes.

## Arquivos privados e exportação

O [serviço de armazenamento](../backend/app/services/storage.py) compara a extensão com o MIME detectado no conteúdo por `python-magic`. Confira os limites por arquivo (10 MiB), por requisição (`MAX_REQUEST_BYTES`), por imagem (`MAX_IMAGE_PIXELS`) e por PDF (`MAX_PDF_PAGES`). Em caso de falha após salvar um arquivo, o manipulador deve desfazer a transação e solicitar a remoção do objeto.

A [rota de anexos](../backend/app/main.py) recebe `/uploads/<tipo>/<user_id>/<arquivo>`. O acesso requer sessão do titular, inclusive para administradores. Uma exclusão enfileirada já impede a leitura. O servidor entrega o arquivo local ou emite um redirecionamento 307 para uma URL temporária do S3. As respostas usam `Cache-Control: no-store`.

Para validar a [exportação](../backend/app/api/endpoints/export.py), crie uma medição com foto, um exame com `exam_type` e um registro sem anexo. Compare o ZIP de `GET /api/v1/export/patient-data` com o de `?include_files=true`. Verifique as tabelas em CSV e os dados estruturados de `detalhes.jsonl`. Ao solicitar os originais, confira em `inventario.json` o total de ausências e a marca `indisponivel` nos anexos que faltarem. Trate o pacote como informação privada. O ZIP não tem criptografia própria.

## Registros diários e cálculos

| Rotina | O que conferir ao alterar |
|---|---|
| [Hábitos](../backend/app/api/endpoints/habits.py) | Passe o dia local em `date` nas gravações e em `target_date` na consulta diária. Sem data, o servidor usa `date.today()`. Em UTC, isso podia deslocar água e sono para o dia seguinte após as 21h em Fortaleza na versão 4.0. Ao repetir a gravação de água com a mesma chave, confira o total e o evento `WaterEvent`. |
| [Nutrição](../backend/app/api/endpoints/nutrition.py) | Ao salvar uma refeição também como favorita, confira se as duas gravações são confirmadas ou desfeitas juntas. |
| [Treinos](../backend/app/services/training_analytics.py) | Confira as fronteiras da semana com `local_date` e com dados antigos que dependem da data de registro. |
| [Vitalidade](../backend/app/services/vitality_score.py) | O cálculo só tenta gravar a pontuação quando o dia consultado coincide com `date.today()` do servidor. O histórico reutiliza registros de dias anteriores com a mesma versão do algoritmo e recalcula os demais. Compare o resultado ao alterar uma meta e na virada do dia UTC. |

## Histórico técnico do backend

Os identificadores seguem a numeração da auditoria. O [histórico da interface](frontend.md) contém as demais entregas. As versões abaixo registram o contexto das mudanças, inclusive configurações que evoluíram depois.

### Persistência, sessão e contratos

| ID | Versão | Mudança documentada |
|---|---|---|
| B-9 | v2.1.0 | As consultas paginadas passaram a ter limite máximo de itens por página. |
| B-10 | v2.1.0 | Corrigida a ausência de `updated_at` em `PhysicalEvolution` e `ClinicalTest`. |
| M-5b | v2.1.0 | A inclusão de `updated_at` nos dois modelos também foi registrada como melhoria de rastreabilidade. |
| M-6 | v2.1.0 | Criação de índice em `recorded_at` para consultas por data. |
| M-8 | v2.3.0 | Tipagem do JSONB de extração com `ExtractedDataSchema` na resposta clínica. |
| B-7 | v3.0.0 | O pool de banco subdimensionado passou a aceitar configuração de tamanho, conexões extras, espera e reciclagem. |
| M-5a | v3.0.0 | A renovação passou a trocar o refresh token a cada uso. Veja o [fluxo atual de sessões](sessoes.md). |
| B-11 | v3.2.0 | O PATCH de dados clínicos podia salvar JSON incompleto e falhar com HTTP 500 ao serializar a resposta. `ClinicalDataUpdate` passou a exigir `engine` e `status` antes da persistência. |

### Extração, arquivos e relatórios

| ID | Versão | Mudança documentada |
|---|---|---|
| B-8 | v2.1.0 | A obrigatoriedade de `model_name` passou a considerar o motor selecionado, permitindo a configuração local sem modelo externo. |
| M-7 | v2.1.0 | Inclusão da validação do tipo MIME dos arquivos enviados. |
| M-9 | v2.3.0 | A extração assíncrona passou a usar `BackgroundTasks`. Hoje há também uma fila persistente no banco. |
| M-16 | v3.1.0 | Introdução do motor de tendências dos biomarcadores. |
| B-12 | v3.2.0 | O cliente OpenAI em `llm_service.py` e no [assistente](../backend/app/api/endpoints/assistant.py) passou a usar `timeout=30.0` e `max_retries=2` para limitar a espera das requisições. A configuração atual está na seção de processamento. |
| M-21 | v3.2.0 | Inclusão de `pytesseract` nas [dependências](../backend/requirements.txt) e dos pacotes `tesseract-ocr` e `tesseract-ocr-por` na [imagem de execução](../backend/Dockerfile), habilitando OCR local em imagens de exames. |
| B-16 | v4.0.0 | O padrão `/uploads/{subfolder}/{filename}` esperava dois segmentos e devolvia 404 para fotos e laudos com três. A correção adotou `{subfolder:path}` e passou a exigir exatamente tipo e titular na subpasta, impedindo caminhos sem verificação de propriedade. Cobertura em [test_storage_backends.py](../backend/tests/test_storage_backends.py). |
| B-17 | v4.0.0 | A exportação LGPD tentava ler as colunas inexistentes `PhysicalEvolution.visceral_fat` e `ClinicalTest.title`. As referências foram removidas e o nome do exame passou a vir de `extracted_data.exam_type`. O teste com conta vazia não detectava a falha. [test_vitality_score.py](../backend/tests/test_vitality_score.py) passou a cobrir registros preenchidos. |

### Integração contínua e testes de regressão

| ID | Versão | Mudança documentada |
|---|---|---|
| M-14 | v3.1.0 | Introdução do pipeline de CI/CD em GitHub Actions. O [fluxo atual de integração contínua](../.github/workflows/ci.yml) executa verificações sem publicar a aplicação. |
| M-22 | v3.2.0 | Sete casos ampliaram a suíte de 19 para 26 testes. A auditoria registrou 26 aprovações em 26 testes nessa versão. |

Os sete casos da versão 3.2 foram distribuídos entre [test_upload_validation.py](../backend/tests/test_upload_validation.py) e [test_security_hardening.py](../backend/tests/test_security_hardening.py).

| Arquivo de teste | Cenário | Resposta esperada |
|---|---|---|
| `test_upload_validation.py` | Extensão não permitida | HTTP 415 |
| `test_upload_validation.py` | MIME detectado no conteúdo incompatível com a extensão do arquivo | HTTP 415 |
| `test_upload_validation.py` | Rejeição antecipada de arquivo acima de 10 MiB | HTTP 413 |
| `test_security_hardening.py` | Excesso de requisições | HTTP 429 |
| `test_security_hardening.py` | Reuso do refresh token substituído e invalidação da família | HTTP 401 |
| `test_security_hardening.py` | Tentativa de consultar o registro físico de outra conta por identificador (IDOR) | HTTP 404 |
| `test_security_hardening.py` | Acesso a `/api/v1/admin/users/` com conta comum e com superadministrador | HTTP 403 e 200, respectivamente |

## Atualizar dependências

Em `backend`, declare as dependências de execução em [requirements.in](../backend/requirements.in) e as ferramentas de teste em [requirements-dev.in](../backend/requirements-dev.in). O arquivo de desenvolvimento inclui o de execução. Ao mudar uma dependência, revise as entradas e gere as duas listas de versões com `uv`.

```sh
uv pip compile --universal --python-version 3.12 requirements.in -o requirements.txt
uv pip compile --universal --python-version 3.12 -c requirements.txt requirements-dev.in -o requirements-dev.txt
```

Confira as mudanças em [requirements.txt](../backend/requirements.txt) e [requirements-dev.txt](../backend/requirements-dev.txt). Instale os pacotes em um ambiente virtual limpo e verifique o build da imagem e os testes antes de entregar a mudança.

## Reproduzir os testes

Prepare o ambiente isolado conforme [execução e testes](execucao-e-testes.md). Em `backend`, execute os grupos pertinentes à mudança e depois a suíte completa.

```sh
python -m pytest -q tests/test_upload_validation.py tests/test_security_hardening.py
python -m pytest -q tests/test_storage_backends.py tests/test_vitality_score.py
python -m pytest -q tests/test_clinical_integrity.py tests/test_ai_integrations.py tests/test_operations.py
python -m pytest tests/ -v
```
