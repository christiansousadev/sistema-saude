# Sistema Saúde

O Sistema Saúde reúne exames, medidas físicas e hábitos em um histórico pessoal. Você pode importar um laudo, revisar os valores extraídos, comparar resultados ao longo do tempo e preparar um relatório para a consulta.

[Instalação local](#instalação-local) · [Funcionalidades](#funcionalidades) · [Desenvolvimento e testes](#desenvolvimento-e-testes) · [Documentação](#documentação) · [API 4.1.0](docs/api.md)

O processamento de arquivos funciona localmente, sem chave de IA. A imagem da API inclui reconhecimento de texto (OCR) em português. Provedores externos são opcionais e dependem de configuração, autorização de envio e suporte do modelo ao tipo de arquivo.

> Revise os dados extraídos antes de confirmá-los. Tendências, estimativas e pontuações não estabelecem diagnóstico.

## Funcionalidades

| Área | O que você pode fazer |
|---|---|
| Exames e relatórios | Importar PDF ou imagem, inserir resultados manualmente, revisar rascunhos e consultar versões anteriores. Comparar biomarcadores com unidades compatíveis, filtrar por especialidade e imprimir o relatório. |
| Evolução física | Acompanhar peso, composição e circunferências. Comparar fotos de frente, costas e perfil. A análise pode terminar após o cadastro. |
| Hábitos e medicamentos | Registrar hidratação, sono e medicamentos. Os lembretes locais exigem permissão do navegador, dispositivo compatível e aplicação aberta. |
| Alimentação e treinos | Estimar gasto energético, definir metas, registrar refeições e favoritos, acompanhar macronutrientes e relacionar o volume semanal de treino às medidas físicas. |
| Vitalidade e assistente | Consultar a contribuição de cada área e a cobertura dos dados na pontuação. Dias sem registro salvo podem ser recalculados com as metas atuais. O assistente de IA é opcional. |
| Conta e privacidade | Ativar autenticação em duas etapas, guardar um código de recuperação e revogar sessões. Compartilhar um relatório por convite temporário revogável com PIN e exportar os dados em ZIP, com anexos opcionais e inventário. |
| Navegação | Usar o menu de comandos com `Ctrl+K` ou `Cmd+K`, navegar pelo teclado e instalar a aplicação como PWA. Sem conexão, a página de indisponibilidade preserva a privacidade dos registros. |

## Instalação local

Use Git e Docker com Compose v2 atualizado. Os passos abaixo são para uma **instalação nova**. Se já houver dados, preserve o `.env` e os volumes e siga o [roteiro de atualização](docs/operacao.md).

### 1. Obtenha o projeto

```sh
git clone https://github.com/christiansousadev/sistema-saude.git
cd sistema-saude
```

### 2. Configure o ambiente

Copie [`.env.example`](.env.example) para `.env` na raiz. No PowerShell, use `Copy-Item .env.example .env`. No Linux ou macOS, use `cp .env.example .env`.

Substitua `POSTGRES_PASSWORD`, `SECRET_KEY` e `ENCRYPTION_KEY` por **três valores diferentes**. Execute o comando abaixo uma vez por valor em um terminal privado. Guarde os segredos fora do Git.

```sh
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_hex(32))"
```

Mantenha `localhost` nas URLs locais. Se mudar o endereço ou as portas, ajuste `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_STORAGE_URL` e `ALLOWED_ORIGINS` em conjunto e reconstrua o frontend. Os cookies e as imagens privadas dependem do mesmo host. Consulte a [referência de configuração](docs/ambiente.md).

### 3. Inicie os serviços

Execute na raiz do projeto. O serviço `migrate` reutiliza a imagem do backend para atualizar o banco antes de a API iniciar.

```sh
docker compose config --quiet
docker compose build backend frontend
docker compose up -d --wait --wait-timeout 450
docker compose ps -a
docker compose exec -T backend alembic check
```

O resultado esperado é `migrate` encerrado com código `0` e os serviços `db`, `redis`, `backend` e `frontend` saudáveis. A [verificação de prontidão](http://localhost:8000/ready) deve retornar `{"status":"ready"}`.

### 4. Experimente com dados fictícios

1. Abra [localhost:3000/login](http://localhost:3000/login) e selecione **Criar conta**. O cadastro cria uma conta comum. Para administrar a instalação, veja [como criar o primeiro superadministrador](docs/execucao-e-testes.md#primeiro-superadministrador).
2. Em **Clínico → Novo exame**, escolha um laudo fictício em PDF ou imagem, informe a data e selecione **Enviar e extrair dados**.
3. Revise valores, unidades e intervalos de referência antes de confirmar. Abra **Relatório** para conferir os resultados e visualizar a impressão.

Em desenvolvimento, explore a API pelo [Swagger UI](http://localhost:8000/docs). O PostgreSQL aceita conexões locais em `127.0.0.1:5435` e o Redis fica na rede interna. A documentação interativa fica desativada em produção.

Se a inicialização falhar, consulte `docker compose logs --tail 60 migrate backend` em terminal privado. Para parar os serviços preservando os dados, use `docker compose stop`.

## Desenvolvimento e testes

| Componente | Tecnologias | Código |
|---|---|---|
| Interface | Node.js 22, Next.js 16, React 19, TypeScript e Tailwind CSS | [Páginas](frontend/src/app/), [componentes](frontend/src/components/) e [serviços](frontend/src/lib/) |
| API | Python 3.12, FastAPI e SQLAlchemy | [Rotas](backend/app/api/endpoints/), [validação](backend/app/schemas/), [serviços](backend/app/services/) e [persistência](backend/app/db/) |
| Dados | PostgreSQL 16, Alembic e Redis | [Migrações](backend/alembic/versions/) e [scripts operacionais](backend/scripts/) |
| Infraestrutura | Docker Compose, Caddy e Restic | [Ambiente local](docker-compose.yml), [produção](compose.production.yml), [backup](compose.backup.yml) e [operação](ops/) |

O [guia de execução e testes](docs/execucao-e-testes.md) detalha os pré-requisitos locais, os comandos do Pytest, a verificação de tipos, o build e os testes de navegador com Playwright.

A [integração contínua](.github/workflows/ci.yml) verifica a aplicação, as imagens, as migrações e a restauração em ambiente temporário. Também gera o contrato OpenAPI e inventários por revisão. Para reproduzir os [testes integrados](docs/execucao-e-testes.md#ensaio-integrado-e-ci), use uma instalação descartável com banco `saude_qa` e um projeto Compose exclusivo. Os procedimentos de reversão e descarte de volumes da CI apagam dados.

## Documentação

| Objetivo | Guias |
|---|---|
| Configurar e testar | [Ambiente](docs/ambiente.md) · [Execução local e testes](docs/execucao-e-testes.md) |
| Entender o funcionamento e integrar clientes | [Arquitetura](docs/arquitetura.md) · [Referência da API](docs/api.md) |
| Desenvolver funcionalidades | [Frontend](docs/frontend.md) · [Backend](docs/backend.md) · [Banco de dados e migrações](docs/banco-de-dados.md) |
| Proteger contas e dados | [Segurança](docs/seguranca.md) · [Sessões, recuperação de conta e convites](docs/sessoes.md) · [Rotação de chaves](docs/rotacao.md) |
| Implantar, atualizar e restaurar | [Operação e implantação](docs/operacao.md) · [Backup e restauração](docs/recuperacao.md) |
| Consultar a auditoria e as entregas | [Auditoria e checklist](docs/auditoria.md) · [Histórico](docs/historico.md) · [Arquivos por versão](docs/arquivos-por-versao.md) |

Para produção, configure HTTPS e teste a restauração antes de receber dados reais. Os anexos ficam em volume local por padrão e o acesso é restrito ao titular. Usar S3 ou Cloudflare R2 exige migrar os objetos e validar sua recuperação separadamente.

## Licença

O repositório ainda não inclui um arquivo de licença.
