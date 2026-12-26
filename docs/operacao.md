# Operação e entrega

[Documentação](../README.md#documentação) · [Ambiente](ambiente.md) · [Banco de dados](banco-de-dados.md) · [Backup e restauração](recuperacao.md)

## Primeira instalação e atualização

Use Docker Compose v2 com suporte a `!reset` e `!override`. Em uma instalação existente, preserve o nome do projeto, o banco e os volumes. Não substitua seu .env pelo exemplo. Compare os nomes das variáveis, valide as chaves antigas com [o roteiro de rotação](rotacao.md) e faça [uma recuperação de teste](recuperacao.md) antes de migrar. Não há acesso administrativo automático no cadastro.

- Gere separadamente SECRET_KEY e ENCRYPTION_KEY. Gere também uma senha de banco aleatória e exclusiva, compatível com a montagem da URL, por exemplo em hexadecimal. Alterar POSTGRES_PASSWORD no Compose não altera uma senha já gravada no Postgres. Não coloque segredos no Git, imagens, argumentos de build nem em saídas de diagnóstico.
- O serviço migrate compartilha a imagem construída para backend. A primeira subida deve construir a imagem antes de rodar migrate. O processo de API não aplica migrações. O cabeçalho esperado da versão 4.1 é `e1f2a3b4c5d6`. Ao criar uma nova migração atualize também o teste da rota /ready. Execute uma implantação por banco de cada vez.
- A mudança de versão pode exigir nova entrada na conta, revisão dos links de compartilhamento e reconfirmação do provedor de IA. Leia [sessões](sessoes.md) antes de migrar. O cadastro local de um código de recuperação é opcional e exige armazenamento pelo titular.
- Em um corte planejado suspenda escritas e processamento, registre a revisão e guarde imagens, segredos, banco e objetos da mesma janela. Com a aplicação anterior parada, execute a construção e migração. O procedimento a seguir usa a configuração de produção. Sem domínio use somente o arquivo principal para desenvolvimento.

```sh
docker compose -f docker-compose.yml -f compose.production.yml config --quiet
docker compose -f docker-compose.yml -f compose.production.yml build backend frontend
docker compose -f docker-compose.yml -f compose.production.yml up -d --wait --wait-timeout 450
docker compose -f docker-compose.yml -f compose.production.yml exec -T backend alembic check
```

Configure DOMAIN como nome DNS sem caminho nem protocolo. Aponte o DNS, libere 80 e 443 para o Caddy e valide a emissão real do certificado. Ele encaminha /api, /uploads, /health e /ready para a API e as páginas para Next.js. A origem da interface e os endereços públicos do build usam o mesmo domínio. A API aceita cabeçalhos de encaminhamento apenas do endereço do proxy na rede dedicada. Verifique conflito da sub-rede 172.30.120.0/29 e ajuste endereço, máscara e FORWARDED_ALLOW_IPS juntos. O painel administrativo continua restrito à aplicação. O Compose de produção remove o mapeamento de portas de Postgres, API e frontend. O Redis fica somente na rede interna. Não exponha os serviços individuais em outro balanceador sem revalidar as origens e os endereços confiáveis.

Use os mesmos arquivos Compose nos comandos seguintes. São mostrados na forma abreviada para desenvolvimento.

```sh
docker compose ps -a
docker compose exec -T backend python -m scripts.operations
docker compose exec -T backend python -m app.services.biomarker_catalog
docker compose exec -T backend python -m scripts.migrate_uploads_to_s3 --local-only
```

O catálogo inicial é pequeno. O comando separado processa históricos por lotes de 100 titulares, com sincronização idempotente. Execute-o fora do pico ao mudar regras e confira as contagens. O pool é por processo. Reserve pelo menos DB_POOL_SIZE + DB_MAX_OVERFLOW por processo, mais conexões para administração, migração e cópia. Meça filas e espera antes de aumentar. O valor padrão é 5 + 10 e o tempo de espera é 10 s.

## Operação diária e incidentes

| Sinal | Resposta |
|---|---|
| /health retorna 200, /ready retorna 503 | Retire a réplica da rotação. Confira banco, versão, catálogo, tabela da fila e Redis. HTTP 503 não identifica a causa publicamente. |
| Erros 429 ou Redis indisponível | Observe cotas e consumo do Redis compartilhado. Ele não contém o histórico de saúde. Reiniciar perde os contadores. |
| `python -m scripts.operations` retorna 1 | Verifique trabalhos atrasados por mais de 10 min, falhas, exclusões com tentativas repetidas e espaço livre abaixo de 10%. Agende essa verificação e configure destino dos alertas no monitor da instalação. |
| `job_failed` | Correlacione job_id, horário e tentativa. Verifique provedor e storage. Após corrigir, use `python -m scripts.operations --retry ID` para uma análise parada e ainda pendente de revisão. |
| `storage_reconciliation_required` | Suspenda mudanças de storage. Inventarie os objetos e compare com o banco. Retenha os objetos extras até confirmar uma cópia e a origem da divergência. |
| Cópia atrasada ou restauração incompleta | Bloqueie o corte. Siga [recuperação](recuperacao.md). Não destrua o último conjunto verificado. |

O worker processa até cinco itens por rodada, consulta a fila a cada cinco segundos e recupera concessões expiradas após dez minutos. Análises com erro têm até três tentativas. Exclusões continuam em espera com intervalo de até uma hora e o acesso ao objeto fica bloqueado. O sistema reaproveita resultados salvos. Uma falha entre chamada externa e gravação pode implicar outra cobrança do provedor. JOB_WORKER controla o processamento periódico. Solicitações de criação também podem acordar o processamento. Não conecte ensaios a destinos externos de produção.

Use status, modelo da rota e X-Request-ID ao investigar. Evite logs de rede com URL completa, corpo, cookies, PIN, chaves, dados de saúde e consultas SQL. Restrinja acesso aos registros internos e defina expiração no coletor e no host. Ative alertas no canal autorizado para 503 prolongado, espaço, fila, erros 5xx, cópia vencida e falhas de recuperação. O repositório não conhece o canal da instalação.

## Provedores e arquivos

Sem configuração ativa, o processamento de exames e fotos permanece local. Mantenha o modo local se não houver autorização para tratar o conteúdo externamente. AI_ALLOWED_ORIGINS e AI_LOCAL_ORIGINS recebem arrays JSON de URLs base exatas, inclusive o caminho do serviço. A lista remota vazia disponibiliza o catálogo integrado para escolha explícita. As URLs adicionais exigem autorização do operador. Somente hosts internos de IA deliberadamente cadastrados como locais podem usar HTTP. O catálogo, os modelos e a capacidade de imagens devem ser conferidos com o contrato do provedor em ambiente sintético. Para Grok consulte a [referência do provedor](https://docs.x.ai/developers/rest-api-reference/inference/chat). Uma falha externa pode resultar em revisão manual ou análise local.

Configure limites de requisição, pixels e páginas conforme memória e volume de uso. As variáveis MAX_REQUEST_BYTES, MAX_IMAGE_PIXELS, MAX_PDF_PAGES e MAX_PENDING_JOBS limitam respectivamente a requisição total, imagens, documentos e trabalhos de análise de cada tipo por titular. Separe exportações e downloads em dispositivos protegidos. O ZIP não é cifrado. A extensão do inventário consta no próprio arquivo. A inclusão dos arquivos é explícita e pode consumir espaço temporário. Confira também os ausentes.

Para migrar com origem local, congele gravações, drene a fila, faça a cópia testada, configure o destino privado e garanta ListBucket sob o prefixo, GetObject e PutObject condicional. Não use credenciais do operador no navegador.

```sh
docker compose exec -T backend python -m scripts.migrate_uploads_to_s3 --local-only
docker compose exec -T backend python -m scripts.migrate_uploads_to_s3 --dry-run
docker compose exec -T backend python -m scripts.migrate_uploads_to_s3
docker compose exec -T backend python -m scripts.migrate_uploads_to_s3 --verify-only
```

Exija referências, contagem e conteúdo iguais. Reverta para local antes de liberar escritas se o ensaio de leitura falhar. Após novas escritas no remoto é necessária reconciliação de volta ao volume antes do retorno. Não apague o volume local como parte da migração.

## Política operacional de dados e reversão

- O worker limpa renovações expiradas e identificadores de água com mais de 90 dias. Confirme a retenção dos históricos de saúde, revisões, links, cópias e logs com o responsável. Nenhuma rotina global apaga históricos de pacientes para cumprir prazo presumido.
- Em solicitações de acesso e exclusão valide a identidade por canal autorizado. Registre apenas a decisão e o identificador interno. Considere derivados, consentimentos, anexos, prestadores externos, exportações fora do sistema e a expiração das cópias. Desativação de conta não equivale a exclusão de todos os dados.
- Registre SHA, digests das imagens, revisão Alembic, resultado da CI, ensaio de restauração, horário, responsável, exceções e aceite. A versão do código está no OpenAPI. Os arquivos travados fixam bibliotecas, enquanto tags base de contêiner podem variar. Arquive as imagens efetivamente homologadas. A CI valida o projeto e não publica em produção.
- Para retorno sem mudança de banco, restaure imagens e configuração compatíveis. Para mudança de esquema, pare escritas, preserve o estado para reconciliação e restaure o conjunto anterior em outro ambiente. A reversão Alembic automática da CI só deve ocorrer no banco descartável vazio. O downgrade com segredos migrados pode ser recusado. Valide login, leitura de laudo, anexo, exportação e sessão antes de retomar o tráfego.
