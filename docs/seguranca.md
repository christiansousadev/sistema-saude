# Segurança e controle de acesso

[Documentação](../README.md#documentação) · [Sessões e convites](sessoes.md) · [Rotação de chaves](rotacao.md) · [Operação](operacao.md)

Este guia cobre as seções 2 a 4 da auditoria interna de 12/11/2026. A primeira parte descreve o código da versão 4.1.0. As tabelas finais preservam as correções registradas até a versão 4.0.0. Para confirmar os controles de uma instalação, consulte a configuração efetiva e os registros de implantação daquele ambiente.

## Autenticação e autorização

O [login](../backend/app/api/endpoints/auth.py) emite um JWT assinado com HS256 e uma credencial opaca de renovação. A configuração exige `SECRET_KEY` no ambiente ou no arquivo de ambiente. A aplicação não fornece valor padrão para esse segredo. Os cookies de acesso e renovação usam `HttpOnly`, `SameSite=Lax` e, em produção, `Secure`.

| Cookie | Finalidade | Validade e alcance |
|---|---|---|
| `ss_access_token` | JWT de acesso | 15 minutos, caminho `/`. O login define a duração explicitamente. O valor geral de `ACCESS_TOKEN_EXPIRE_MINUTES` não altera esse prazo. |
| `ss_refresh_token` | Renovação vinculada à família criada no login | Sete dias a cada emissão, caminho `/api/v1/auth`. O banco guarda um resumo SHA-256 do identificador. |
| `ss_session_exp` | Indicador de expiração legível pela interface | Acompanha o prazo do acesso. Não concede permissão por si só. |

Ao renovar, o servidor marca o registro anterior como revogado e emite o sucessor. O resumo anterior permanece disponível para detectar reutilização durante sua validade. Se isso ocorrer, a API revoga a família inteira, incluindo o sucessor. O processamento periódico limpa os registros expirados. Consulte [sessões e convites](sessoes.md) para os efeitos da saída, as sessões legadas, o segundo fator TOTP, a recuperação de conta e a leitura médica temporária.

### Onde cada decisão é tomada

1. O [proxy do Next.js](../frontend/src/proxy.ts) verifica a presença do cookie de acesso e o indicador de validade antes de renderizar `/dashboard`, `/physical`, `/clinical`, `/nutrition`, `/training`, `/score`, `/reports`, `/settings` e `/admin`. Quando necessário, envia a pessoa ao login com o destino em `redirect`. Na volta, [safeDestination](../frontend/src/lib/auth.ts) restringe o destino às rotas internas previstas e usa `/dashboard` se ele for inválido.
2. A [API](../backend/app/core/deps.py) usa `CurrentUser`, definido por `Depends(get_current_user)`. O cookie de acesso tem prioridade sobre o cabeçalho `Authorization: Bearer`. A função `resolve_user_from_token` verifica o JWT, a identidade, a versão da sessão e, quando há família, a existência de renovação ativa. A falta de credenciais válidas resulta em HTTP 401. Uma conta inativa (`is_active=False`) com sessão ainda identificável recebe HTTP 403.
3. A dependência `CurrentSuperadmin` exige também `is_superadmin`. As consultas de dados pessoais devem combinar o identificador do recurso com o `user_id` do titular autenticado. Isso evita que a troca de um identificador na requisição dê acesso aos dados de outra conta, risco conhecido como IDOR.
4. A [rota de anexos](../backend/app/main.py) chama o mesmo resolvedor de sessão e verifica o proprietário separadamente. A função de superadministrador não concede leitura das fotos e laudos de outros titulares.

## Senhas, credenciais e cifragem

O [esquema de autenticação](../backend/app/schemas/auth.py) exige pelo menos oito caracteres, uma maiúscula de A a Z e um algarismo de 0 a 9. O limite é de 72 bytes em UTF-8. O [módulo de segurança](../backend/app/core/security.py) usa bcrypt nativo, gera um salt com `bcrypt.gensalt()`, grava o resultado de `bcrypt.hashpw()` e verifica a senha com `bcrypt.checkpw()`.

Para credenciais de IA e segredos TOTP, o sistema deriva chaves Fernet de 32 bytes com HKDF-SHA256, separando as duas finalidades. Em produção, `ENCRYPTION_KEY` deve ser distinta de `SECRET_KEY`. O leitor admite chaves anteriores e trata a compatibilidade dos registros legados conforme o [procedimento de rotação](rotacao.md). Se uma credencial cifrada for ilegível, `decrypt_api_key` devolve `None` e a leitura normal registra o evento `protected_value_unavailable`, sem reutilizar o conteúdo como texto puro.

O titular e a administração usam o mesmo [formulário de IA](../frontend/src/components/settings/AiSettings.tsx). O [serviço de configuração](../backend/app/services/ai_configuration.py) devolve indicadores como `has_api_key` e `requires_review`. O valor salvo, inclusive cifrado, fica fora da resposta e do campo de edição. A interface mostra uma orientação no campo vazio.

- Para manter uma credencial legível, deixe o campo vazio e mantenha o provedor e o endereço atuais.
- Ao trocar de provedor ou de endereço externo, informe uma nova credencial. O servidor confere o destino e o modelo no [catálogo de provedores](../backend/app/services/ai_providers.py).
- Ao salvar o modo de processamento local, a aplicação remove a credencial da configuração ativa. Prefira esse modo quando o envio externo de conteúdo não estiver autorizado.

## Origens, limites e registros

A [configuração de produção](../backend/app/config.py) exige origens HTTPS exatas em `ALLOWED_ORIGINS`. O CORS aceita credenciais nessas origens. Para operações de escrita, a [política de requisições](../backend/app/core/operations.py) também recusa origens não permitidas. Em produção, uma escrita com cookies sem cabeçalho `Origin` recebe HTTP 403. Use o mesmo host para interface e API.

O [limitador centralizado](../backend/app/core/limiter.py) usa o endereço IP observado pelo servidor. O módulo separado evita importações circulares. No Compose, o Redis compartilha os contadores entre processos. A API responde com HTTP 429 quando uma cota é excedida.

| Operação sob `/api/v1` | Limite por IP e por rota |
|---|---|
| `POST /auth/login` e `POST /auth/register` | 10 por minuto |
| `POST /auth/refresh` | 60 por minuto |
| `POST /assistant/chat`, `POST /clinical/` e `POST /physical/` | 15 por minuto |

O [Compose de produção](../compose.production.yml) publica apenas as portas 80 e 443 do Caddy. Banco e Redis ficam na rede interna. Ao mudar o proxy, confira os endereços de encaminhamento confiáveis e as cotas vistas por clientes distintos. Para investigar falhas, correlacione o `X-Request-ID` com o modelo da rota e o código de resposta. Evite registrar URLs completas, credenciais, cookies, PINs e conteúdo dos laudos. Consulte o [guia operacional](operacao.md) para os procedimentos de implantação e incidentes.

## Recebimento e leitura de anexos

O [serviço de armazenamento](../backend/app/services/storage.py) valida a extensão aceita pelo módulo, lê blocos de 1 MiB e interrompe a leitura acima de 10 MiB por arquivo. Confere o tipo MIME pelos bytes do conteúdo com `python-magic` e valida a estrutura do arquivo. Os limites padrão são 32 MiB por requisição, 25 milhões de pixels por imagem, um único quadro e 30 páginas por PDF.

| Resposta | Interpretação no fluxo de anexos |
|---|---|
| HTTP 400 | O caminho ou o nome do arquivo não obedece ao formato permitido. |
| HTTP 401 ou 403 | A sessão está ausente ou inválida, a conta está inativa ou o arquivo pertence a outro titular. |
| HTTP 404 | O objeto está ausente ou tem uma exclusão pendente. |
| HTTP 413 | Algum limite de tamanho, resolução, quadros ou páginas foi ultrapassado. |
| HTTP 415 | A extensão é proibida, a assinatura MIME diverge ou o arquivo é inválido ou protegido. |
| HTTP 422 | O leitor identificou um PDF sem páginas. |
| HTTP 500 | A importação de `python-magic` falhou ou houve outro erro interno. Confira a instalação da dependência e da biblioteca nativa antes de repetir. |

Em `GET /uploads/{subfolder:path}/{filename}`, a subpasta deve conter exatamente `<tipo>/<user_id>`, com identificador numérico. A API rejeita caminhos com `..`, compara o titular e bloqueia objetos em exclusão. O armazenamento local entrega o arquivo diretamente. Em S3, a API pode responder com HTTP 307 para uma URL assinada, válida por 120 segundos por padrão. Quem já recebeu a URL pode usá-la até expirar. A resposta da rota usa `Cache-Control: no-store` e o [service worker](../frontend/public/sw.js) exclui os anexos do cache.

## Histórico de falhas críticas

As versões abaixo reproduzem o registro histórico da auditoria. A confirmação de uma rotação ou de uma configuração de produção depende da evidência do ambiente correspondente.

| ID | Versão | Correção registrada |
|---|---|---|
| C-1 | 2.1.0 | O registro relata a troca de uma `SECRET_KEY` comprometida no `.env`, com geração via `secrets.token_hex(32)`. O histórico não comprova qual chave está em uso hoje. |
| C-2 | 2.1.0 | O [Compose](../docker-compose.yml) passou a definir uma rede com `internal: true`. Atualmente o ambiente local também oferece acesso ao banco pelo loopback. |
| C-3 | 2.1.0 | A aplicação passou a exigir autenticação em `/uploads`. Na versão 3.2.0, a rota adotou o resolvedor comum de sessão. A 4.0.0 corrigiu o reconhecimento dos três segmentos do caminho e a verificação do proprietário. |
| C-4 | 2.1.0 | O login passou a aceitar até dez tentativas por IP por minuto. |
| C-5 | 3.2.0 | A função aninhada `_check_rate` recebia um novo decorador a cada requisição. Uma chamada chegou a incrementar o contador até 11 vezes. A correção aplicou o decorador do SlowAPI diretamente à função `login()`, com a instância compartilhada de `app/core/limiter.py`. |

## Histórico de segurança

| ID | Versão | Correção registrada e evolução |
|---|---|---|
| S-1 | 2.2.0 | O JWT saiu do `localStorage` e passou para cookie `HttpOnly`. A versão 3.0.0 introduziu rotação de renovações e acesso de 15 minutos, antes de 24 horas. |
| S-2 | 2.1.0 | O CORS passou a restringir as origens aceitas pela API. |
| S-3 | 2.1.0 | A derivação HKDF-SHA256 substituiu o preenchimento com zeros na preparação da chave Fernet. |
| S-4 | 2.1.0 | A validação com `python-magic` passou a conferir o conteúdo do arquivo. |
| S-5 | 2.1.0 | A validação passou a exigir comprimento mínimo, letra maiúscula e algarismo. |
| S-6 | 2.1.0 | Uma falha de decifragem deixou de permitir o uso da credencial como texto puro. |
| S-7 | 3.2.0 | O antigo `frontend/src/middleware.ts` incluiu `/reports` na verificação anterior à renderização. No Next.js 16 essa lógica está em `frontend/src/proxy.ts`. |
| S-8 | 3.2.0 | A página de configurações do titular adotou a indicação de chave salva já usada em `/admin/users/[id]`, retirando a credencial armazenada do valor inicial do campo. |
| S-9 | 3.2.0 | A leitura integral com `file.file.read()` deu lugar a blocos e corte antecipado. A auditoria agrupava falhas de MIME em HTTP 415. A versão 4.1 distingue conteúdo incompatível (415) de dependência ausente (500). Ambas interrompem o envio. |

## Testes relacionados

- [Autorização e limites](../backend/tests/test_security_hardening.py) e [ciclo de sessão](../backend/tests/test_session_lifecycle.py) verificam isolamento entre contas, acesso administrativo, reutilização da renovação e revogação do sucessor.
- [Armazenamento](../backend/tests/test_storage_backends.py) cobre propriedade, caminhos, separação das permissões administrativas e URLs assinadas.
- [Política de execução](../backend/tests/test_runtime_policy.py), [integrações de IA](../backend/tests/test_ai_integrations.py) e [rotação](../backend/tests/test_key_rotation.py) cobrem configurações, registros, destinos e leitura de credenciais.
