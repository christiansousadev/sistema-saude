# Sistema Saúde

Aplicação web para acompanhar exames, medidas físicas, hábitos, medicamentos, alimentação e treinos. A API desta revisão é a **4.1.0**. O histórico clínico é mantido pelo titular e requer revisão humana. As estimativas, tendências e pontuações não estabelecem diagnóstico.

[Operação e implantação](docs/operacao.md) · [Backup e restauração](docs/recuperacao.md) · [Sessões e recuperação de conta](docs/sessoes.md) · [Rotação de chaves](docs/rotacao.md) · [CI](.github/workflows/ci.yml)

## Começar localmente

Use Docker com Compose v2 atualizado. Execute os comandos na raiz. Em uma instalação existente, preserve as variáveis e os volumes atuais e leia [o roteiro de atualização](docs/operacao.md) antes de aplicar migrações.

1. Em uma instalação nova, copie `.env.example` para `.env`. Substitua POSTGRES_PASSWORD, SECRET_KEY e ENCRYPTION_KEY por valores independentes. Para cada um execute `python -c "import secrets; print(secrets.token_hex(32))"` em terminal privado. Não compartilhe o arquivo.
2. Mantenha localhost em todas as URLs do ambiente local. Se usar outro endereço, altere NEXT_PUBLIC_API_URL, NEXT_PUBLIC_STORAGE_URL e ALLOWED_ORIGINS juntos e reconstrua o frontend. Cookies e imagens privadas precisam do mesmo host. Em produção use HTTPS e o arquivo de sobreposição documentado.
3. Construa as imagens antes da primeira subida. O serviço migrate usa a imagem da API e termina depois de atualizar o esquema.

```sh
docker compose config --quiet
docker compose build backend frontend
docker compose up -d --wait --wait-timeout 450
docker compose ps -a
docker compose exec -T backend alembic check
```

Abra [a interface](http://localhost:3000) e crie a conta de teste. A [prontidão](http://localhost:8000/ready) verifica dependências. O [OpenAPI gerado](http://localhost:8000/docs) apresenta os contratos da revisão em desenvolvimento. As telas de documentação ficam desabilitadas em produção. O Postgres é acessível no loopback na porta 5435 no ambiente local. O Redis é interno.

Se ocorrer falha, confira `docker compose logs --tail 60 migrate backend` em terminal privado. Para parar use `docker compose stop`. Não remova os volumes de uma instalação com dados.

## Funcionalidades e limites

| Área | Comportamento |
|---|---|
| Conta e acesso | Cadastro, perfil, autenticação, renovação de sessão, revogação, segundo fator e código de recuperação que o titular precisa guardar antecipadamente. |
| Exames | PDF, imagem ou cadastro manual. OCR local em português na imagem da API. Revise o resultado e confira unidade, intervalo e data antes de confirmar. O histórico guarda revisões e diferencia rascunhos. |
| Análise pessoal | Catálogo de biomarcadores, tendências, painéis por especialidade, relatório para impressão e assistente opcional. Comparações consideram compatibilidade das unidades. O índice indica cobertura disponível. Dias sem snapshot usam metas atuais quando recalculados. |
| Medidas | Peso, composição, circunferências e comparação visual de até três ângulos. Acesso aos anexos restrito ao titular. A tarefa de análise pode terminar depois do cadastro. |
| Hábitos e medicamentos | Hidratação, sono, registros diários e medicação. Lembretes locais dependem de permissão, dispositivo compatível e aplicação em execução. |
| Nutrição | Calculadora de gasto energético, metas, diário de refeições, macronutrientes e favoritos. É possível cadastrar refeição e favorito na mesma gravação. |
| Treinos | Exercícios, sessões e séries, volume semanal e relações com medidas físicas. |
| Compartilhamento | Consulta por convite temporário e PIN revogável. Exporte os próprios dados em ZIP, confira o inventário e escolha incluir anexos quando necessário. |
| Navegação | Menu de comandos, telas responsivas, suporte a teclado e instalação como PWA. Sem rede, a aplicação informa a indisponibilidade. Não mantenha dados de saúde em um dispositivo compartilhado. |

Sem configuração de IA o processamento de arquivos é local. Recursos que exigem modelo externo dependem de configuração, credencial válida, confirmação do destino e capacidades do modelo. Confira o [roteiro de operadores](docs/operacao.md) antes de configurar um serviço externo. O armazenamento padrão usa volume local. A migração para S3 ou R2 é opcional e exige ensaio de recuperação próprio.

## Desenvolvimento e verificação

- O backend usa Python 3.12, FastAPI, SQLAlchemy, Alembic e PostgreSQL 16. Os arquivos `backend/requirements.in` e `backend/requirements-dev.in` declaram dependências. As versões travadas estão nos respectivos arquivos .txt. Para atualizar, revise as entradas e gere ambos com `uv pip compile --universal --python-version 3.12 requirements.in -o requirements.txt` e o equivalente para requirements-dev.in.
- A interface usa Node 22, Next.js, React, TypeScript e Tailwind. Instale pelo `frontend/package-lock.json`. As fontes vêm do pacote Geist. O serviço de produção usa o servidor standalone.
- O workflow valida instalação, teste, montagem de imagens, migrações, integração, navegador e recuperação em ambiente temporário. Gera inventários de pacotes e imagens e o contrato OpenAPI por revisão. Consulte a execução na plataforma para saber o resultado publicado.

Dentro de um ambiente virtual novo, na pasta backend, execute

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q
ruff check --select E9,F63,F7,F82 app scripts tests
```

Na pasta frontend, execute

```sh
npm ci
npm run typecheck
npm run build
npx playwright install chromium
```

Em caso de timeout do processo de CSS no Turbopack no Windows, confira memória e espaço disponíveis. Para conferir a mesma árvore com Webpack, execute `npm run build -- --webpack`. A imagem Docker prepara os binários do Alpine antes da compilação e desliga a rede durante o build do Next.js.

Para integração use uma **instalação descartável** com POSTGRES_DB=saude_qa, COMPOSE_PROJECT_NAME exclusivo, URLs de QA e credenciais geradas. Espelhe o [workflow](.github/workflows/ci.yml). Execute `python backend/scripts/smoke.py` na raiz e `npm --prefix frontend run test:e2e` com E2E_BASE_URL e E2E_API_URL no mesmo host das URLs usadas no build. Os testes criam contas sintéticas. Nunca rode o downgrade ou a remoção dos volumes da CI em uma instalação de usuário.

## Estrutura e governança

O código da API fica em `backend/app`, com rotas em `api/endpoints`, validação em `schemas`, domínio em `services` e persistência em `db`. As migrações ficam em `backend/alembic/versions`, os comandos operacionais em `backend/scripts`. As páginas ficam em `frontend/src/app`, componentes em `frontend/src/components`, serviços e utilitários em `frontend/src/lib`. A infraestrutura está nos arquivos Compose e em `ops`.

Não há licença formal anexada a esta cópia. A menção histórica a MIT precisa ser confirmada pelo titular antes de distribuição.
