# Referência da API HTTP

[Documentação](../README.md#documentação) · [Arquitetura](arquitetura.md) · [Sessões e convites](sessoes.md)

O item 1.4 da auditoria descrevia o núcleo da API. Esta referência cobre as **80 operações em 64 caminhos** declaradas pela aplicação 4.1.0. O [roteador da API](../backend/app/api/router.py) aplica `/api/v1` aos [14 módulos da versão](../backend/app/api/v1/router.py). A [aplicação FastAPI](../backend/app/main.py) atende mais três caminhos diretamente.

Em desenvolvimento, abra [Swagger UI](http://localhost:8000/docs), [ReDoc](http://localhost:8000/redoc) ou o [esquema OpenAPI](http://localhost:8000/openapi.json) na porta configurada. Esses recursos ficam desativados em produção. A contagem exclui a documentação automática do framework e as requisições `OPTIONS` do CORS. Os [esquemas Pydantic](../backend/app/schemas) detalham tipos, campos e validações.

## Como usar as tabelas

- **Usuário** exige conta ativa e sessão válida. A [dependência de autenticação](../backend/app/core/deps.py) lê primeiro o cookie `ss_access_token` e aceita `Authorization: Bearer <JWT>` na ausência desse cookie. Cada usuário acessa os próprios registros e os catálogos disponíveis para sua conta. **Admin** exige também `is_superadmin`.
- **Pública** dispensa sessão. As demais indicações de acesso identificam a credencial ou condição particular de cada operação.
- **Por minuto** é o limite por endereço IP e operação definido pelos decoradores do [SlowAPI](../backend/app/core/limiter.py). O traço indica ausência de limite explícito nessa rota. O Compose usa o Redis para compartilhar os contadores.
- Envie credenciais nas requisições do navegador. Em produção, operações de escrita com cookies exigem `Origin` presente em `ALLOWED_ORIGINS`. Respeite as barras finais dos caminhos. Use JSON para os corpos, com a exceção dos formulários de medições e exames.
- Use datas civis no formato `AAAA-MM-DD`. Envie o dia do usuário nos campos indicados para evitar divergência na virada do dia. Informe o fuso nos instantes como `recorded_at`.
- Nas listas paginadas, `skip` começa em 0 e `limit` aceita de 1 a 100. A tabela indica o tamanho de página padrão. Exclusões bem-sucedidas por `DELETE` retornam 204 sem corpo.

## Conta e sessão

[Implementação de autenticação](../backend/app/api/endpoints/auth.py) · [Campos de entrada e saída](../backend/app/schemas/auth.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| POST | `/api/v1/auth/register` | Pública | 10 | Cria a conta com nome, e-mail e senha. Aceita altura e data de nascimento. Retorna 201 ou 409 para e-mail já cadastrado. |
| POST | `/api/v1/auth/login` | Pública | 10 | Recebe `email`, `password` e, quando habilitado, `totp_code`. Retorna 403 com `totp_required` se faltar o código e 401 se ele estiver incorreto. Emite os cookies da sessão. |
| POST | `/api/v1/auth/refresh` | Cookie de renovação | 60 | Troca `ss_refresh_token` e renova o acesso. O reuso de uma credencial consumida revoga a família da sessão. |
| POST | `/api/v1/auth/logout` | Cookies opcionais | — | Revoga a família identificada e limpa os cookies. Em caso de falha ao encerrar a sessão, pode responder 503. |
| GET | `/api/v1/auth/me` | Usuário | — | Consulta perfil, privilégios e situação do segundo fator. |
| PATCH | `/api/v1/auth/profile` | Usuário | — | Atualiza nome, sexo, altura ou data de nascimento. |
| POST | `/api/v1/auth/2fa/setup` | Usuário | 5 | Exige reautenticação. Gera `secret` e `otpauth_url` para uma configuração pendente por dez minutos. |
| POST | `/api/v1/auth/2fa/cancel` | Usuário | — | Descarta a configuração pendente e preserva o segundo fator ativo. Retorna 204. |
| POST | `/api/v1/auth/2fa/verify` | Usuário | 10 | Confirma o campo `code` de seis dígitos, ativa TOTP e entrega um código de recuperação. |
| POST | `/api/v1/auth/2fa/disable` | Usuário | 5 | Exige reautenticação. Desativa TOTP e invalida o código de recuperação. |
| POST | `/api/v1/auth/recovery/code` | Usuário | 5 | Exige reautenticação. Substitui o código de recuperação e devolve o novo valor uma única vez. |
| POST | `/api/v1/auth/recovery/reset` | Código de recuperação | 5 | Recebe `email`, `recovery_code` e `new_password`. Consome o código, troca a senha, desativa TOTP e revoga sessões e convites. |

O acesso dura 15 minutos e a credencial de renovação dura sete dias. A reautenticação usa a senha e o TOTP ativo, quando houver. Confirmar ou desativar o segundo fator invalida as sessões anteriores e emite uma nova para o navegador atual.

## Medições e exames

Os dois formulários de criação usam `multipart/form-data` com `recorded_at` obrigatório. Ambos aceitam `notes` e `request_id`. Para repetir uma operação após interrupção de rede, reenvie o mesmo UUID no campo `request_id`. Use um UUID novo para cada lançamento. A mesma convenção vale para o incremento de água e a criação de refeição.

Os [limites de recebimento](../backend/app/services/storage.py) são de 10 MiB por arquivo e, na [configuração padrão](../backend/app/config.py), 32 MiB por requisição, 25 milhões de pixels por imagem e 30 páginas por PDF. Uma criação com processamento em segundo plano pode retornar 201 com análise pendente. Consulte o detalhe pelo ID até a conclusão.

### Evolução física

[Implementação de medições](../backend/app/api/endpoints/physical.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| POST | `/api/v1/physical/` | Usuário | 15 | Registra medidas, `local_date` e até três fotos JPEG, PNG ou WebP. A foto frontal `photo` inicia a análise. `photo_back` e `photo_side` complementam a comparação. |
| GET | `/api/v1/physical/` | Usuário | — | Lista as medições, 20 por página. |
| GET | `/api/v1/physical/{record_id}` | Usuário | — | Consulta medidas, caminhos de fotos e resultado da análise de um registro. |
| DELETE | `/api/v1/physical/{record_id}` | Usuário | — | Exclui a medição e agenda a remoção dos anexos. |

### Exames, revisões e biomarcadores

[Implementação clínica](../backend/app/api/endpoints/clinical.py) · [Esquema da revisão](../backend/app/schemas/clinical.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| POST | `/api/v1/clinical/` | Usuário | 15 | Cria um rascunho manual ou recebe `file` em PDF, JPEG ou PNG. Com arquivo e UUID agenda a extração. Sem UUID, processa o arquivo na requisição. |
| GET | `/api/v1/clinical/` | Usuário | — | Lista 20 exames por página. Aceita `q` de até 120 caracteres, inclusive nomes alternativos, `validated_only` e `state` entre `todos`, `alertas`, `normais` e `pendentes`. |
| GET | `/api/v1/clinical/biomarkers/catalog` | Usuário | — | Lista especialidades, códigos, nomes equivalentes, unidades e referências. Aceita `specialty`. |
| GET | `/api/v1/clinical/panels` | Usuário | — | Agrupa resultados por especialidade com totais, classificação e variações. Aceita `specialty`. |
| GET | `/api/v1/clinical/biomarkers/timeline` | Usuário | — | Entrega séries de medições por marcador e data. Aceita `specialty`. |
| GET | `/api/v1/clinical/{record_id}` | Usuário | — | Devolve dados extraídos, arquivo associado, `revision` e `is_validated`. |
| GET | `/api/v1/clinical/{record_id}/revisions` | Usuário | — | Recupera o histórico de revisões do exame. |
| PATCH | `/api/v1/clinical/{record_id}/data` | Usuário | — | Confirma ou corrige os marcadores em `extracted_data`. Aceita notas, `expected_revision` e remoções explícitas em `removed_indices`. |
| DELETE | `/api/v1/clinical/{record_id}` | Usuário | — | Exclui o exame e agenda a remoção do arquivo. |

Ao editar, recupere a revisão corrente, preserve o `source_index` dos marcadores existentes e envie `expected_revision` com o valor lido. Se houver conflito 409, releia o exame e confira as alterações antes de salvar. Os painéis e séries históricas usam resultados confirmados.

## Hábitos e medicamentos

[Hábitos](../backend/app/api/endpoints/habits.py) · [Medicamentos](../backend/app/api/endpoints/medications.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| GET | `/api/v1/habits/daily/today` | Usuário | — | Lê o dia de `target_date`. Na ausência de registro devolve valores iniciais com `id=0`, sem gravar. |
| PUT | `/api/v1/habits/daily` | Usuário | — | Grava os campos enviados para `date`, incluindo água, meta, sono em horas ou minutos, qualidade, energia, treino e notas. |
| POST | `/api/v1/habits/water/increment` | Usuário | — | Soma `increment_ml` a `date`, de 50 a 2.000 mL, padrão de 250. Reusar `request_id` com outra data ou quantidade gera 409. |
| POST | `/api/v1/habits/water/set` | Usuário | — | Define `amount_ml` para `date` e opcionalmente a meta em `goal_ml`. |
| POST | `/api/v1/habits/water/reset` | Usuário | — | Zera a água na data indicada pelo parâmetro de consulta `target_date`. |
| GET | `/api/v1/habits/water/history` | Usuário | — | Retorna série, média e dias com meta atingida. Aceita `end_date` e `days` de 1 a 60, padrão 7. |
| GET | `/api/v1/medications` | Usuário | — | Lista 50 itens por página. `active_only=true` restringe aos ativos. |
| POST | `/api/v1/medications` | Usuário | — | Cadastra medicamento ou suplemento com dose, frequência e período de uso. Retorna 201. |
| GET | `/api/v1/medications/{med_id}` | Usuário | — | Consulta os dados de um item. |
| PUT | `/api/v1/medications/{med_id}` | Usuário | — | Atualiza os campos enviados. `is_active` permite pausar ou reativar o item. |
| DELETE | `/api/v1/medications/{med_id}` | Usuário | — | Remove o item do cadastro. |

## Nutrição

[Implementação](../backend/app/api/endpoints/nutrition.py) · [Contratos de nutrição](../backend/app/schemas/nutrition.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| GET | `/api/v1/nutrition/profile` | Usuário | — | Calcula metabolismo basal, gasto diário e metas sugeridas. Aceita `activity_level` com padrão `light`, `sex`, `age` e `weight_kg`. |
| GET | `/api/v1/nutrition/goals` | Usuário | — | Consulta a meta atual ou devolve `null` quando ausente. |
| PUT | `/api/v1/nutrition/goals` | Usuário | — | Cria ou substitui a meta calculada ou personalizada. O sexo informado pode atualizar o perfil. |
| DELETE | `/api/v1/nutrition/goals` | Usuário | — | Remove a meta. |
| GET | `/api/v1/nutrition/meals` | Usuário | — | Lista refeições do dia indicado por `date`, totais e saldo quando há meta. |
| POST | `/api/v1/nutrition/meals` | Usuário | — | Cria a refeição, aceita `request_id` e `local_date`. Com `favorite_name`, salva também um favorito na mesma transação. Retorna 201. |
| PATCH | `/api/v1/nutrition/meals/{meal_id}` | Usuário | — | Corrige descrição, tipo, calorias ou macronutrientes. |
| DELETE | `/api/v1/nutrition/meals/{meal_id}` | Usuário | — | Exclui o lançamento. |
| GET | `/api/v1/nutrition/summary` | Usuário | — | Consolida média, totais e adesão até `end_date`. Aceita `days` de 1 a 90, padrão 7. |
| GET | `/api/v1/nutrition/favorites` | Usuário | — | Lista favoritos com a contagem de usos. |
| POST | `/api/v1/nutrition/favorites` | Usuário | — | Salva um modelo de refeição. Retorna 201. |
| POST | `/api/v1/nutrition/favorites/{favorite_id}/log` | Usuário | — | Cria uma refeição a partir do favorito. Aceita `local_date` e `meal_type`. Retorna 201. |
| DELETE | `/api/v1/nutrition/favorites/{favorite_id}` | Usuário | — | Exclui o favorito. |

## Treinos e Vitality Score

[Treinos](../backend/app/api/endpoints/training.py) · [Pontuação](../backend/app/api/endpoints/score.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| GET | `/api/v1/training/exercises` | Usuário | — | Lista exercícios do catálogo e os criados pelo titular. |
| POST | `/api/v1/training/exercises` | Usuário | — | Cadastra exercício com nome e grupo muscular. Retorna 201. |
| GET | `/api/v1/training/sessions` | Usuário | — | Lista 20 sessões por página. |
| POST | `/api/v1/training/sessions` | Usuário | — | Cria uma sessão com data local, modalidade, duração, esforço e séries. Retorna 201. |
| GET | `/api/v1/training/sessions/{session_id}` | Usuário | — | Consulta exercícios, séries e volume de uma sessão. |
| DELETE | `/api/v1/training/sessions/{session_id}` | Usuário | — | Remove a sessão. |
| GET | `/api/v1/training/summary` | Usuário | — | Agrupa volume por semana e grupo muscular. Aceita `today` e `weeks` de 1 a 52, padrão 8. |
| GET | `/api/v1/training/correlation` | Usuário | — | Relaciona volume de treino, peso e massa muscular. Indica se há dados suficientes. Aceita `today` e `weeks` de 4 a 52, padrão 12. |
| GET | `/api/v1/score/today` | Usuário | — | Calcula a pontuação de `date`. Só tenta salvar quando a data coincide com o dia atual do servidor. Outras datas geram simulações. |
| GET | `/api/v1/score/history` | Usuário | — | Até `end_date`, reutiliza resultados anteriores ao dia atual do servidor e da mesma versão do algoritmo. Recalcula os demais. Aceita `days` de 7 a 180, padrão 30. |

## Relatórios, convites e exportação

[Resumo](../backend/app/api/endpoints/reports.py) · [Convites](../backend/app/api/endpoints/doctor_share.py) · [Exportação](../backend/app/api/endpoints/export.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| GET | `/api/v1/reports/summary` | Usuário | — | Retorna o relatório consolidado em JSON. A interface monta o documento para impressão ou PDF. |
| POST | `/api/v1/doctor-share/generate` | Usuário | 10 | Cria um convite e devolve `token` e `share_url` uma única vez, com status 201. |
| GET | `/api/v1/doctor-share/tokens` | Usuário | — | Lista destinatários, validade, estado, presença de PIN e contagem de acessos. |
| POST | `/api/v1/doctor-share/tokens/{token_id}/revoke` | Usuário | — | Desativa o convite pelo ID e retorna os metadados atualizados. |
| POST | `/api/v1/public/reports/share/check` | Convite | 60 | Recebe `token`, verifica a disponibilidade e responde com `requires_pin`. |
| POST | `/api/v1/public/reports/share/unlock` | Convite | 15 | Recebe `token` e, quando solicitado, `pin`. Devolve `session` e `expires_at`. |
| POST | `/api/v1/public/reports/share/view` | Sessão de leitura | 30 | Recebe `session`, verifica novamente o convite, entrega o resumo e incrementa o contador. |
| GET | `/api/v1/export/patient-data` | Usuário | 5 | Baixa ZIP com JSON, CSV e inventário dos anexos. Use `include_files=true` para incluir originais. O pacote identifica arquivos indisponíveis. |

Defina `expires_in_hours` de 1 a 720 horas, com padrão de 48, e um PIN de quatro a oito dígitos. Para dispensar o PIN, o titular precisa enviar `allow_without_pin=true`. O endereço gerado tem a forma `/share/r#<token>`. O navegador lê o fragmento e usa o corpo JSON nas três operações públicas, na ordem `check`, `unlock`, `view`. Cinco erros de PIN bloqueiam a tentativa por 15 minutos. A sessão com escopo `doctor_report` vale até cinco minutos ou até o vencimento do convite, o que ocorrer primeiro. Um convite expirado gera 410 e um convite revogado ou indisponível gera 404.

## Assistente, provedores e administração

[Assistente](../backend/app/api/endpoints/assistant.py) · [Configuração](../backend/app/api/endpoints/config.py) · [Administração](../backend/app/api/endpoints/admin.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| POST | `/api/v1/assistant/chat` | Usuário | 15 | Recebe `message` de até 2.000 caracteres e até seis mensagens em `conversation_history`. Responde com texto e contexto utilizado. |
| GET | `/api/v1/assistant/executive-summary` | Usuário | 15 | Gera síntese do histórico com destaques e plano de ação. |
| GET | `/api/v1/assistant/doctor-questions` | Usuário | 15 | Sugere perguntas para consulta e identifica marcadores fora da faixa. |
| GET | `/api/v1/config/providers` | Usuário | — | Lista os provedores disponíveis na instalação. |
| GET | `/api/v1/config/active` | Usuário | — | Retorna a configuração ativa ou `null`. |
| POST | `/api/v1/config/` | Usuário | — | Cria ou substitui a configuração de IA. A seleção local remove a chave remota. Retorna 201. |
| DELETE | `/api/v1/config/{config_id}` | Usuário | — | Exclui a configuração do titular. |
| GET | `/api/v1/admin/users/` | Admin | — | Lista contas, 100 por página. |
| GET | `/api/v1/admin/users/{user_id}/config` | Admin | — | Consulta a configuração de IA da conta indicada ou devolve `null`. |
| POST | `/api/v1/admin/users/{user_id}/config` | Admin | — | Salva a configuração de IA da conta indicada. |

Os resultados do assistente identificam o mecanismo em `engine` e podem indicar em `fallback_reason` o motivo do uso de regras locais. As respostas de configuração informam `has_api_key` e `requires_review` e preservam o sigilo da chave.

## Infraestrutura e arquivos privados

[Implementação na aplicação FastAPI](../backend/app/main.py)

| Método | Caminho | Acesso | Por minuto | Comportamento |
|---|---|---|---|---|
| GET | `/health` | Pública | — | Verifica se o processo responde. Retorna `{"status":"ok"}`. |
| GET | `/ready` | Pública | — | Retorna `{"status":"ready"}` quando as dependências verificadas estão disponíveis ou 503 com `{"status":"unavailable"}`. |
| GET | `/uploads/{subfolder:path}/{filename}` | Titular | — | Exige sessão válida e confere a propriedade do anexo. Retorna o conteúdo ou um redirecionamento 307 para URL assinada. |

A prontidão consulta a revisão do Alembic no PostgreSQL (`e1f2a3b4c5d6` nesta versão), o catálogo preenchido, a tabela de tarefas e o armazenamento externo de limites quando configurado. Para os anexos, `subfolder` inclui o tipo e o ID do titular, como em `/uploads/physical/7/foto.png`. O privilégio administrativo mantém essa restrição. Arquivos com exclusão pendente retornam 404. O prazo padrão da URL assinada é de 120 segundos.

## Diagnóstico

As respostas incluem `Cache-Control: no-store`, `X-Request-ID` e `X-Response-Time-MS`. Use `X-Request-ID` para localizar uma falha nos registros do servidor. O campo `request_id` no corpo identifica um lançamento que pode ser repetido com segurança nas operações que aceitam esse campo.

- **401 e 403** indicam, conforme a rota, credencial inválida ou ausente, TOTP necessário, conta inativa, permissão insuficiente ou origem recusada. Confira o campo `detail`.
- **404 e 409** podem indicar registro indisponível para a conta ou conflito de gravação, respectivamente.
- **413, 415 e 422** orientam a revisar tamanho da requisição, formato enviado e validação dos campos.
- **429** indica limite de chamadas ou bloqueio temporário de PIN. Aguarde antes de tentar novamente.

## Diferenças em relação à auditoria 4.0

A tabela antiga listava 24 operações e usava `{id}` como descrição genérica dos identificadores. O catálogo atual explicita os nomes definidos no código e inclui os demais módulos. O cadastro e a renovação de sessão passaram a constar com limites de 10 e 60 chamadas por minuto. O limite de 30 segundos citado para o chat corresponde ao cliente anterior. A [arquitetura](arquitetura.md) registra a configuração de rede atual.

A tabela antiga ainda exibia `/uploads/{subfolder}/{filename}`, que omitia o segundo segmento da pasta. A correção B-16 já constava da abertura da auditoria 4.0. A verificação Docker do backend usa `/ready`, enquanto `/health` continua disponível. Referências históricas a convites com o token no caminho deixaram de representar a API. A versão atual usa as três operações POST de leitura de relatório descritas acima.
