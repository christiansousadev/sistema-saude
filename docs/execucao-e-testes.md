# Execução local e testes

[Documentação](../README.md#documentação) · [Configuração](ambiente.md) · [Banco de dados](banco-de-dados.md) · [Operação em produção](operacao.md)

## Subir uma instalação nova

Execute os comandos na raiz do repositório com Docker Compose v2. Uma instalação existente exige preservar a configuração, o nome do projeto e os volumes. Antes de atualizá-la, consulte [operação](operacao.md) e [recuperação](recuperacao.md).

1. Em um diretório novo, copie [`.env.example`](../.env.example) para `.env`. Gere valores diferentes para `POSTGRES_PASSWORD`, `SECRET_KEY` e `ENCRYPTION_KEY`. O [guia de ambiente](ambiente.md) detalha padrões e formatos.
2. Mantenha as URLs públicas e a origem permitida no mesmo host. Os padrões usam `localhost`. Uma mudança em `NEXT_PUBLIC_*` exige reconstruir a interface.
3. Valide o Compose sem exibir configurações sensíveis. Construa a imagem da API antes de usar o serviço de migração.

```sh
docker compose config --quiet
docker compose build backend frontend
docker compose up -d --wait --wait-timeout 450
docker compose ps -a
docker compose exec -T backend alembic check
```

A auditoria 4.0 usava `docker compose up --build`. A sequência acima separa o build porque `migrate` reutiliza a imagem do backend e encerra com código zero após a atualização. Na listagem, confirme que `db`, `redis`, `backend` e `frontend` estão saudáveis.

Abra [a interface](http://localhost:3000/login), confira [a prontidão](http://localhost:8000/ready) e consulte [os contratos da API](http://localhost:8000/docs) no ambiente de desenvolvimento. Faça cadastro, login, recarga e saída com dados fictícios. Use `docker compose stop` para parar a instalação preservando os volumes.

| Sintoma | Primeira verificação |
|---|---|
| A aplicação não inicia | Leia `docker compose logs --tail 60 migrate backend` em terminal privado. Confira a revisão e a conectividade com o PostgreSQL. |
| A API responde, mas `/ready` indica 503 | Confira revisão, catálogo, tabela de tarefas e Redis. Veja [operação](operacao.md). |
| A sessão some ao recarregar ou a foto não abre | Verifique host, protocolo, origem permitida e URLs usadas no build. Evite misturar `localhost` e `127.0.0.1`. |
| Falha no reconhecimento de imagem | Verifique o Tesseract e o idioma português na imagem do backend. Revise o conteúdo extraído com o documento original. |

## Primeiro superadministrador

O cadastro cria uma conta comum com `is_superadmin = False`. O perfil administrativo permite listar contas e gerenciar configurações de IA. O acesso aos anexos continua restrito ao titular. A referência é o [controle de acesso da API](../backend/app/core/deps.py).

Na implantação inicial, o operador autorizado cadastra a conta, confirma a identidade do titular e verifica que está conectado ao banco correto. Para acessar o banco do Compose local, abra um terminal interativo.

```sh
docker compose exec db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Em `psql`, confirme o ambiente e consulte somente a conta pretendida. Os valores são informados de forma interativa para evitar um e-mail real no script.

```sql
SELECT current_database(), current_user;
\prompt 'E-mail cadastrado do operador: ' email_operador
SELECT id, is_active, is_superadmin
FROM users
WHERE email = :'email_operador';
```

Prossiga apenas se o resultado identificar uma conta ativa e autorizada. O comando abaixo limita a promoção ao primeiro superadministrador e exige que o ID corresponda ao e-mail conferido.

```sql
\prompt 'ID conferido do operador: ' id_operador
BEGIN;
UPDATE users
SET is_superadmin = TRUE
WHERE id = :'id_operador'::integer
  AND email = :'email_operador'
  AND is_active
  AND NOT is_superadmin
  AND NOT EXISTS (SELECT 1 FROM users WHERE is_superadmin)
RETURNING id, is_superadmin;
```

Confirme com `COMMIT;` somente se aparecer uma linha com o ID esperado e `is_superadmin` verdadeiro. Se o resultado divergir, execute `ROLLBACK;`. Saia com `\q`. Faça novo login, abra `/admin` e confirme que a conta comum continua sem acesso à listagem administrativa. Guarde um registro da autorização e configure o [segundo fator e o código de recuperação](sessoes.md).

## Testes do backend

Use Python 3.12 em um ambiente virtual limpo. Fora do Docker, instale a biblioteca de sistema `libmagic` no Linux ou macOS para identificar o tipo dos anexos. No Windows, a lista de dependências inclui `python-magic-bin`. Para executar o OCR de imagens localmente, instale o Tesseract com o idioma português (`por`). A [imagem da API](../backend/Dockerfile) já inclui esses componentes.

Execute os comandos a seguir em `backend` com o ambiente virtual ativo.

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest tests/ -v
ruff check --select E9,F63,F7,F82 app scripts tests
```

A suíte usa [configuração própria](../backend/tests/conftest.py), SQLite em memória e arquivos temporários. Para investigar uma regressão, passe o caminho de um teste específico. As verificações de PostgreSQL e Redis ficam no ensaio integrado.

| Área | Onde começar |
|---|---|
| Sessão, revogação, convites e recuperação | [Ciclo de sessão](../backend/tests/test_session_lifecycle.py) e [segurança](../backend/tests/test_security_hardening.py) |
| Chaves, origem e prontidão | [Rotação](../backend/tests/test_key_rotation.py) e [política de execução](../backend/tests/test_runtime_policy.py) |
| Upload, armazenamento e exportação | [Validação](../backend/tests/test_upload_validation.py), [backends de arquivos](../backend/tests/test_storage_backends.py), [migração](../backend/tests/test_migrate_uploads.py) e [operações](../backend/tests/test_operations.py) |
| Exames, classificação e índice | [Integridade](../backend/tests/test_clinical_integrity.py), [catálogo](../backend/tests/test_clinical_catalog.py) e [pontuação](../backend/tests/test_vitality_score.py) |
| Extração e fornecedores de IA | [Integrações simuladas](../backend/tests/test_ai_integrations.py) |

## Build e navegador

Use Node.js 22 e execute os comandos a seguir em `frontend`.

```sh
npm ci
npm run typecheck
npm run build
npx playwright install chromium
```

O comando `npm ci` usa as versões do [package-lock.json](../frontend/package-lock.json). O build normal usa Turbopack. Se o processo do PostCSS exceder o tempo de espera no Windows, confira a memória e o espaço em disco disponíveis. Para testar a mesma árvore com Webpack, execute `npm run build -- --webpack`. O [Dockerfile](../frontend/Dockerfile) prepara os módulos nativos opcionais exigidos pelo Alpine antes de compilar sem rede.

## Ensaio integrado e CI

Use uma instalação descartável com dados sintéticos e projeto Compose exclusivo. [O workflow](../.github/workflows/ci.yml) contém a sequência completa para uma cópia nova. Defina as variáveis no ambiente do processo que executa os testes **antes do build e da subida**. O cliente HTTP e o Playwright precisam receber os endereços efetivamente compilados na interface.

| Parâmetro de teste | Valor usado na CI |
|---|---|
| `POSTGRES_DB` / `POSTGRES_USER` | `saude_qa` / `qa_only` |
| `E2E_BASE_URL` / `ALLOWED_ORIGINS` | `http://127.0.0.1:3000` / `["http://127.0.0.1:3000"]` |
| `E2E_API_URL` e `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000/api/v1` |
| `NEXT_PUBLIC_STORAGE_URL` | `http://127.0.0.1:8000/uploads` |
| `APP_ENV` | `development` |

O [ensaio HTTP](../backend/scripts/smoke.py) lê `POSTGRES_DB=saude_qa` e `E2E_API_URL` no ambiente do próprio processo Python. Exporte essas variáveis no terminal que executa os testes. O `.env` lido pelo Compose só configura a composição. A URL do ensaio deve usar `localhost` ou `127.0.0.1` e terminar em `/api/v1`. Mantenha o mesmo host para todas as URLs e para o CORS.

Depois de subir o ambiente descartável, volte à raiz e execute os testes com o ambiente Python ativo.

```sh
docker compose exec -T backend python -m scripts.check_qa
python backend/scripts/smoke.py
npm --prefix frontend run test:e2e
```

- [Banco e cotas](../backend/scripts/check_qa.py) testa exclusão em cascata em transação revertida e dois consumidores do mesmo Redis.
- [Fluxos HTTP](../backend/scripts/smoke.py) cria dados de teste, renova a sessão, simula concorrência e repetição de água, confere os três ângulos de foto, o laudo, o ZIP e a revogação.
- [Cenários de navegador](../frontend/e2e/) cobrem duas abas, PIN, foco, revisão de exame, relatório, impressão, datas em Fortaleza e Tóquio, hidratação, perda de rede e retomada em tela pequena.
- [Recuperação](recuperacao.md) explica a cópia e a restauração de teste com a rede desativada.

A CI executa em push e pull request e publica o contrato OpenAPI, inventários de dependências e imagens e a revisão Git. Ela testa a reversão do banco **somente na base vazia** e descarta os volumes de QA ao final. Esses passos destrutivos pertencem ao ambiente temporário. Veja os [critérios de auditoria](auditoria.md) e os [resultados por versão](historico.md).
