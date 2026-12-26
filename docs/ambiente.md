# Configuração do ambiente

[Documentação](../README.md#documentação) · [Execução local](execucao-e-testes.md) · [Operação](operacao.md) · [Rotação](rotacao.md)

Esta referência amplia o apêndice A da auditoria 4.0. Os valores vêm de [`.env.example`](../.env.example), da [configuração da API](../backend/app/config.py) e dos arquivos do Compose. A tabela distingue o que o aplicativo assume do que o contêiner recebe. Para mudar um valor fixo no YAML, ajuste o serviço ou use uma sobreposição do Compose.

Em uma instalação nova, copie `.env.example` para `.env` e substitua os valores de exemplo. Para cada senha ou chave nova, gere **um valor independente** em um terminal privado.

```sh
python -c "import secrets; print(secrets.token_hex(32))"
```

O comando gera 32 bytes aleatórios em 64 caracteres hexadecimais. Guarde os segredos em local protegido e mantenha cópia recuperável fora do servidor. Em uma instalação existente, siga o [procedimento de rotação](rotacao.md) antes de substituir qualquer chave de dados. Evite publicar o `.env`, o resultado do comando e a configuração expandida pelo Compose.

## Aplicação, sessão e origens

| Variável | Padrão ou exigência | Uso |
|---|---|---|
| `APP_ENV` | `development` | Aceita `development`, `test` e `production`. A produção valida os segredos e as origens e desativa a documentação interativa. |
| `SECRET_KEY` | Obrigatória | Chave HMAC das sessões. Em produção, mínimo de 32 caracteres, independente da senha do banco e da chave de dados. |
| `ALGORITHM` | `HS256` | Único algoritmo JWT aceito nesta revisão. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Parâmetro legado. O [fluxo com renovação](sessoes.md) usa acesso de 15 minutos e renovação de 7 dias. |
| `ENCRYPTION_KEY` | Obrigatória em produção | Protege dados cifrados, inclusive segredos de IA e TOTP. Em desenvolvimento, se ausente, a aplicação usa `SECRET_KEY`. |
| `PREVIOUS_ENCRYPTION_KEYS` | `[]` | Lista JSON de chaves anteriores para leitura durante a transição. Em produção, as chaves de dados também exigem pelo menos 32 caracteres. |
| `ALLOWED_ORIGINS` | `["http://localhost:3000"]` no exemplo | Lista JSON do CORS. Preencha no Compose. Produção exige origens HTTPS explícitas, sem caminho, barra final, credenciais, consulta, fragmento ou curinga. |
| `RATE_LIMIT_STORAGE_URI` | `memory://` na API direta | O [Compose](../docker-compose.yml) configura `redis://redis:6379/0`. Em produção, use Redis compartilhado com `redis://` ou `rediss://`. |

## Banco e conexões

| Variável | Exemplo ou padrão | Uso |
|---|---|---|
| `POSTGRES_USER` | `saude_user` | Usuário obrigatório do banco no Compose. |
| `POSTGRES_PASSWORD` | Gerar antes da primeira subida | Senha obrigatória. O Compose interpola o valor na URL de conexão. O formato hexadecimal evita caracteres reservados nessa URL. |
| `POSTGRES_DB` | `sistema_saude` | Banco da aplicação. Reserve `saude_qa` para os ensaios descartáveis. |
| `DATABASE_URL` | Obrigatória na API | O Compose monta a URL PostgreSQL com as três variáveis anteriores e o destino `db:5432`. Na execução direta, forneça a URL completa com o endereço alcançável pelo processo. |
| `DB_POOL_SIZE` | `5` | Capacidade persistente por processo da API. Mínimo 1. |
| `DB_MAX_OVERFLOW` | `10` | Conexões extras temporárias por processo. Zero desliga o excedente. |
| `DB_POOL_TIMEOUT` | `10` segundos | Espera por uma conexão livre. O apêndice 4.0 indicava 30 segundos. |
| `DB_POOL_RECYCLE` | `1800` segundos | Idade a partir da qual a conexão é renovada ao ser retirada do pool. |

Para dois processos com os padrões, a aplicação pode chegar a `2 × (5 + 10) = 30` conexões. Reserve capacidade extra para migração, backup e administração. Alterar as variáveis de inicialização do PostgreSQL em um volume existente não altera automaticamente a conta e a senha já gravadas. Veja [banco de dados](banco-de-dados.md).

## Processamento de documentos e de IA

| Variável | Padrão | Uso |
|---|---|---|
| `MAX_REQUEST_BYTES` | `33554432` | Teto de 32 MiB para o corpo inteiro, inclusive campos e separadores de formulário. A [validação de arquivos](../backend/app/services/storage.py) também aplica 10 MiB por arquivo. |
| `MAX_IMAGE_PIXELS` | `25000000` | Limite de pixels da imagem descomprimida. |
| `MAX_PDF_PAGES` | `30` | Limite de páginas por PDF. |
| `JOB_WORKER` | `true` | Liga o consumidor periódico da [fila persistente](../backend/app/services/jobs.py). Ao desligá-lo, garanta que outra instância consuma as pendências e retome as falhas. |
| `MAX_PENDING_JOBS` | `10` | Máximo de análises pendentes por titular e tipo. Ao atingir o limite a API responde 429. |
| `AI_ALLOWED_ORIGINS` | `[]` | Lista JSON de URLs base HTTPS, incluindo o caminho da API. Vazia, disponibiliza o catálogo integrado para seleção. Preenchida, limita os provedores remotos aos destinos indicados. |
| `AI_LOCAL_ORIGINS` | `[]` | Lista JSON de URLs base de serviços próprios confiáveis. Aceita HTTP ou HTTPS. Mantenha destinos locais separados dos remotos. |

Sem configuração de IA ativa, o processamento permanece local. Disponibilizar um endereço no [catálogo do servidor](../backend/app/services/ai_providers.py) e autorizar o envio de dados são decisões distintas. Confira o provedor, o modelo, a finalidade e a permissão de tratamento antes de ativar a integração.

## Anexos e armazenamento de objetos

| Variável | Padrão ou exigência | Uso |
|---|---|---|
| `UPLOAD_DIR` | `uploads` na API direta | O Compose fixa `/app/uploads` e monta o volume de anexos. |
| `STORAGE_BACKEND` | `local` | `local` grava em disco. `s3` usa AWS S3, Cloudflare R2 ou serviço compatível como MinIO. |
| `S3_BUCKET` | Obrigatória com `s3` | Nome do bucket privado. |
| `S3_ENDPOINT_URL` | Vazia | Vazia usa o destino da AWS. Para R2 ou MinIO, informe o endereço do serviço. Em produção use HTTPS. |
| `S3_REGION` | `auto` | Útil no R2. Na AWS, use a região real do bucket. |
| `S3_ACCESS_KEY_ID` | Conforme provedor | Identificador da credencial explícita. Sem o par explícito, o SDK precisa encontrar credenciais no ambiente de execução. |
| `S3_SECRET_ACCESS_KEY` | Conforme provedor | Segredo da credencial explícita. Configure junto com o identificador. |
| `S3_KEY_PREFIX` | Vazio | Prefixo opcional dos objetos. Mantenha o mesmo prefixo na gravação, migração e leitura. |
| `S3_PRESIGN_EXPIRE_SECONDS` | `120` | Validade da URL assinada entregue após autorização em `/uploads`. Faixa de 1 a 600 segundos. |

A troca de destino exige copiar e conferir os objetos existentes. Consulte [operação](operacao.md) e a [política de recuperação de anexos](recuperacao.md) antes de mudar o modo de armazenamento.

## Portas, build e ambientes auxiliares

| Variável | Valor local ou origem | Uso |
|---|---|---|
| `DB_PORT` | `5435` | Porta do PostgreSQL no host local. Entre serviços use 5432. |
| `API_PORT` | `8000` | Porta da API publicada no loopback do host. |
| `WEB_PORT` | `3000` | Porta do frontend publicada no loopback do host. |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` | URL pública compilada no frontend. |
| `NEXT_PUBLIC_STORAGE_URL` | `http://localhost:8000/uploads` | Base pública para fotos e documentos protegidos. |
| `DOMAIN` | Obrigatória no [Compose de produção](../compose.production.yml) | Nome DNS sem protocolo nem caminho. A sobreposição deriva as URLs públicas e a origem HTTPS e configura o Caddy. |
| `RESTIC_PASSWORD` | Obrigatória no [Compose de backup](../compose.backup.yml) | Senha exclusiva do cofre, com pelo menos 32 caracteres. Preserve uma cópia separada. |
| `BACKUP_DIR` | Volume `snapshots` | Para suportar perda do host, aponte para um caminho absoluto em mídia protegida externa e teste a restauração. |
| `COMPOSE_PROJECT_NAME` | Projeto da instalação | Identifica contêineres, redes e volumes. Preserve o nome nas atualizações. Em QA escolha outro nome. |
| `COMPOSE_ENV_FILES` | `.env.example` na CI | A CI usa o arquivo de exemplo junto com valores próprios fornecidos ao processo. |
| `E2E_BASE_URL` | Interface do ensaio | URL de navegação do Playwright, com a mesma origem permitida no CORS. |
| `E2E_API_URL` | API do ensaio com `/api/v1` | Usada nos testes de navegador e no ensaio HTTP. Defina explicitamente as duas URLs de QA. |

Mantenha o mesmo host nas URLs públicas e na origem do navegador. Para mudar portas locais, ajuste as URLs correspondentes e reconstrua a interface com `docker compose build frontend`. Valores `NEXT_PUBLIC_*` ficam visíveis no navegador. Use `docker compose config --quiet` para validar a composição sem imprimir segredos. Em produção inclua as mesmas sobreposições usadas na [implantação](operacao.md).
