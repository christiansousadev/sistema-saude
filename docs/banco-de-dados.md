# Banco de dados e migrações

[Documentação](../README.md#documentação) · [Operação](operacao.md) · [Recuperação](recuperacao.md) · [Sessões](sessoes.md)

Na v4.1.0, a revisão esperada do PostgreSQL é `e1f2a3b4c5d6`. O serviço `migrate` do [Docker Compose](../docker-compose.yml) executa `alembic upgrade head` antes de liberar a inicialização do backend. O endpoint [`/ready`](../backend/app/main.py) compara a revisão registrada em `alembic_version` com o identificador esperado pela aplicação.

## Conferir a revisão sem aplicar mudanças

Execute na raiz do projeto com o backend e o banco já em execução. Use os mesmos arquivos Compose e o mesmo projeto da instância que deseja consultar.

```sh
docker compose exec -T backend alembic current
docker compose exec -T backend alembic heads
docker compose exec -T backend alembic history --verbose
docker compose exec -T backend alembic check
```

- `current` mostra a revisão gravada no banco conectado. `heads` lista as revisões finais disponíveis na imagem do backend. Para esta versão, espere o mesmo identificador nos dois comandos e apenas uma ponta na cadeia.
- `history --verbose` mostra as dependências e os arquivos das revisões. Se houver divergência, confirme o banco de destino e a versão da imagem, depois consulte `docker compose logs migrate`.
- `check` compara o esquema atual com os metadados dos modelos e informa se a geração automática detectaria mudanças. A integridade dos dados, a leitura dos anexos e a recuperação de chaves precisam de verificações próprias.

## Histórico das migrações

A ordem abaixo segue `down_revision` em cada arquivo. A primeira revisão parte de uma base vazia. Cada uma das demais aponta para a revisão da linha anterior.

### Apêndice B da auditoria até a v4.0.0

| Versão | Revisão | Arquivo | Mudança |
| --- | --- | --- | --- |
| v1.0.0 | `a3f1e2d4c890` | [0001_initial_schema.py](../backend/alembic/versions/0001_initial_schema.py) | Cria `users`, `api_configurations`, `physical_evolutions` e `clinical_tests`. |
| v1.1.0 | `65da138a46ec` | [65da138a46ec_add_superadmin_and_custom_prompts.py](../backend/alembic/versions/65da138a46ec_add_superadmin_and_custom_prompts.py) | Adiciona `users.is_superadmin` e prompts personalizados para evolução física e exames. |
| v2.1.0 | `b7f3c9a12e45` | [b7f3c9a12e45_audit_v2_updated_at_indexes.py](../backend/alembic/versions/b7f3c9a12e45_audit_v2_updated_at_indexes.py) | Adiciona `updated_at` (M-5) e índices em `recorded_at` (M-6) a evoluções físicas e exames. Permite `api_configurations.model_name` nulo para o modo local (B-8). |
| v3.0.0 | `c9e4d1f2a837` | [c9e4d1f2a837_audit_v2_3_refresh_tokens.py](../backend/alembic/versions/c9e4d1f2a837_audit_v2_3_refresh_tokens.py) | Cria `refresh_tokens` para rotação por família de tokens (M-5a). |
| v3.3.0 | `d4f8e1a7b9c2` | [d4f8e1a7b9c2_v3_3_health_features_and_2fa.py](../backend/alembic/versions/d4f8e1a7b9c2_v3_3_health_features_and_2fa.py) | Cria `daily_habits`, `medications` e `doctor_share_tokens`. Adiciona `waist_cm`, `hip_cm` e `chest_cm` às evoluções físicas e campos de segundo fator TOTP às contas. |
| v4.0.0 | `e5a1c3b7d9f0` | [e5a1c3b7d9f0_v3_5_biomarker_catalog.py](../backend/alembic/versions/e5a1c3b7d9f0_v3_5_biomarker_catalog.py) | Cria `biomarker_catalog` e `biomarker_results`, indexa resultados por usuário, marcador e data e adiciona `users.sex`. |
| v4.0.0 | `f6b2d4c8e0a1` | [f6b2d4c8e0a1_v3_6_nutrition.py](../backend/alembic/versions/f6b2d4c8e0a1_v3_6_nutrition.py) | Cria `nutrition_goals`, `meal_favorites` e `meal_entries`. |
| v4.0.0 | `a7c3e5f9b1d2` | [a7c3e5f9b1d2_v3_7_training.py](../backend/alembic/versions/a7c3e5f9b1d2_v3_7_training.py) | Cria `exercises`, `workout_sessions` e `workout_sets`. |
| v4.0.0 | `b8d4f6a0c2e3` | [b8d4f6a0c2e3_v3_8_vitality_score_and_sleep.py](../backend/alembic/versions/b8d4f6a0c2e3_v3_8_vitality_score_and_sleep.py) | Preenche `daily_habits.sleep_minutes` com `ROUND(sleep_hours * 60)` quando há horas registradas. Cria `health_score_snapshots` com pontuação, cobertura, componentes e versão do algoritmo. |

**Como interpretar os identificadores.** O M-5 do apêndice e da revisão `b7f3c9a12e45` corresponde ao M-5b na lista de melhorias da auditoria. O M-5a trata da renovação de sessões, lançada na v3.0.0 apesar de `v2_3` no nome do arquivo. As etapas internas v3.5, v3.6, v3.7 e v3.8 foram publicadas em conjunto na v4.0.0.

### Revisões adicionais da v4.1.0

| Revisão | Arquivo | Mudança |
| --- | --- | --- |
| `c9d0e1f2a3b4` | [c9d0e1f2a3b4_session_recovery_and_shares.py](../backend/alembic/versions/c9d0e1f2a3b4_session_recovery_and_shares.py) | Cifra os segredos TOTP existentes, inclui ativação pendente com expiração, hash do código de recuperação e `session_version`. Substitui tokens de renovação e de convites médicos por hashes e registra falhas e bloqueio do PIN. |
| `d0e1f2a3b4c5` | [d0e1f2a3b4c5_ai_provider.py](../backend/alembic/versions/d0e1f2a3b4c5_ai_provider.py) | Adiciona `provider_id` sem inferir autorização pela URL antiga. Entre configurações ativas de cada usuário, mantém a mais recente por `updated_at`, com desempate pelo maior `id`. Cria índice único parcial para impedir duas configurações ativas. |
| `e1f2a3b4c5d6` | [e1f2a3b4c5d6_jobs_and_requests.py](../backend/alembic/versions/e1f2a3b4c5d6_jobs_and_requests.py) | Adiciona `request_id` a evoluções físicas, exames e refeições, e `local_date` a evoluções físicas. Cria `water_events` e a fila `pending_jobs` com índice por `available_at` e `id`. |

## Mapa lógico das tabelas

Os [modelos SQLAlchemy](../backend/app/db/models.py) descrevem 19 tabelas de aplicação. O Alembic mantém `alembic_version` separadamente. Nas tabelas com proprietário, `user_id` referencia `users.id`.

| Área | Tabelas e relações |
| --- | --- |
| Conta e acesso | `users` guarda o perfil e o estado de autenticação. Uma conta pode ter vários registros de renovação em `refresh_tokens`, agrupados por `family_id`, e vários convites em `doctor_share_tokens`. |
| Provedor de IA | `api_configurations` permite várias configurações por conta e no máximo uma ativa. |
| Evolução e exames | `physical_evolutions` e `clinical_tests` guardam históricos independentes por conta e referências aos anexos. |
| Biomarcadores | Cada linha de `biomarker_results` pertence a uma conta e a um exame em `clinical_tests`. Quando preenchido, `analyte_code` referencia a coluna `code` de `biomarker_catalog`. |
| Rotina | `daily_habits` e `health_score_snapshots` admitem um registro por conta e data em cada tabela. `medications` registra os medicamentos da conta. `water_events` identifica cada lançamento pela chave composta `(user_id, request_id)`. |
| Alimentação | `nutrition_goals` admite uma meta por conta. `meal_entries` pode apontar para `meal_favorites`. Ao excluir um favorito, o banco mantém o lançamento com `favorite_id` nulo. |
| Treinos | `workout_sessions` pertence à conta. Cada série em `workout_sets` liga uma sessão a um exercício de `exercises`. Exercícios compartilhados têm `user_id` nulo. |
| Processamento | `pending_jobs` guarda tipo, alvo textual, escopo do provedor, tentativas e horário de disponibilidade. O alvo não tem chave estrangeira. |

Em `physical_evolutions`, `clinical_tests` e `meal_entries`, `request_id` é opcional. Quando informado, o par `(user_id, request_id)` é único dentro de cada tabela. Essa restrição permite identificar reenvios da mesma operação sem exigir identificadores para os registros antigos.

## Atualização e recuperação

1. **Antes da atualização**, registre a revisão do banco e a versão das imagens. Verifique uma cópia restaurável do banco, dos anexos e das chaves correspondentes. O [guia de recuperação](recuperacao.md) distingue o armazenamento local do S3.
2. **Ao passar para a v4.1.0**, use uma conexão ativa e as chaves da aplicação para migrar os segredos TOTP existentes. A revisão `c9d0e1f2a3b4` os cifra em lotes de até 200 e recusa a conversão offline se houver segredos. Confira o [fluxo de sessões e convites](sessoes.md) e confirme o provedor de IA das configurações antigas antes de retomar os envios.
3. **Em caso de falha**, preserve os registros do serviço de migração e confirme a revisão efetivamente aplicada. Evite editar `alembic_version` manualmente. A reversão de `c9d0e1f2a3b4` é bloqueada se houver segundo fator ativo ou hash de recuperação. Mesmo quando permitida, apaga os tokens de renovação e desativa os convites. Reverter `e1f2a3b4c5d6` também elimina a fila e os eventos de água.
4. **Para recuperar a versão anterior**, restaure a cópia compatível em ambiente isolado, mantenha a fila sem chamadas externas e confira a revisão com a imagem correspondente. Valide a prontidão, a leitura dos anexos, o acesso com conta de teste e a [leitura dos dados protegidos](rotacao.md) antes de liberar o tráfego.
