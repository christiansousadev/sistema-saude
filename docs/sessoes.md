# Sessões, recuperação e compartilhamento

[Documentação](../README.md#documentação) · [Segurança](seguranca.md) · [API](api.md) · [Rotação de chaves](rotacao.md)

## Como a revogação funciona

Cada login cria uma família independente de renovações. O acesso dura 15 minutos e a renovação vale por sete dias a partir da última emissão. A API verifica a existência de uma renovação ativa na família e a versão da sessão da conta ao autorizar cada nova requisição. **A revogação de uma família invalida imediatamente os acessos vinculados**, mesmo antes do vencimento previsto no token. Uma operação já autorizada pode terminar.

A renovação consome o identificador anterior e guarda seu resumo SHA-256 para reconhecer reutilização. Reapresentar o identificador consumido durante sua validade revoga a família afetada. Outros logins permanecem ativos. A saída também revoga a família no banco antes de apagar os cookies. Se o banco falhar, a tela informa que a sessão pode estar ativa e oferece nova tentativa.

O navegador envia a renovação pelo cookie HTTPOnly de caminho `/api/v1/auth`. O aplicativo usa um indicador de validade legível, `ss_session_exp`, para antecipar a renovação antes de enviar dados. Em navegadores com Web Locks, abas da mesma origem coordenam a troca. Sem Web Locks a coordenação é restrita a cada aba. Renovações simultâneas podem então exigir novo login. O cliente nunca repete automaticamente uma gravação que tenha falhado.

Na instalação web, use o mesmo host para a aplicação e a API, configure a origem exata em `ALLOWED_ORIGINS` e mantenha HTTPS em produção. O indicador de validade e o cookie de acesso precisam chegar ao servidor web e ao navegador no mesmo host. Portas diferentes podem ser usadas no desenvolvimento.

## Segundo fator e acesso perdido

Em **Configurações → Autenticação em duas etapas**, confirme sua senha e, quando ativado, o código do autenticador atual. Escaneie o QR e valide um código do novo dispositivo em até dez minutos. Cancelar ou deixar expirar a configuração preserva o autenticador anterior. A confirmação e a desativação encerram as outras sessões.

Guarde o código de recuperação de uso único fora do dispositivo. Ele aparece ao confirmar o segundo fator ou ao solicitar **Gerar código de recuperação**. Cada nova emissão invalida o anterior. Desativar o segundo fator também invalida o código.

Se perder o acesso, escolha **Recuperar acesso com meu código** na tela de login e informe e-mail, código e nova senha. A operação consome o código, encerra todas as sessões, desativa o segundo fator e revoga os convites médicos. Após entrar, configure o segundo fator e guarde o novo código. Sem um código previamente salvo, a recuperação automática fica indisponível.

## Convites médicos

Links novos usam o formato `/share/r#<identificador>`. O fragmento fica no navegador. A página envia o identificador e o PIN somente no corpo das requisições. Copie o link durante a criação e envie o PIN por outro canal. A listagem posterior permite revogar o convite. Liberar o link sem PIN exige confirmação explícita e permite acesso a quem estiver de posse do link.

Cinco tentativas incorretas bloqueiam o convite por 15 minutos. A sessão de leitura dura até cinco minutos ou até o vencimento do convite, o que ocorrer primeiro. A API verifica a validade, a revogação e a atividade do titular a cada consulta. A página aberta verifica o convite a cada 30 segundos e ao retomar a visualização. Uma revogação impede novas consultas. Os arquivos e impressões que já saíram do sistema continuam sob responsabilidade de quem os recebeu.

## Implantação e compatibilidade

Use uma janela de manutenção e um backup protegido anterior à migração. Execute as migrações Alembic com conexão ao PostgreSQL e a mesma configuração de chaves da API. A revisão `c9d0e1f2a3b4` cifra os segredos TOTP legados, substitui identificadores recuperáveis por resumos e adiciona os campos de controle. Quando já existem segredos TOTP, é necessária a execução online. Consulte também o [procedimento de rotação](rotacao.md).

Tokens de acesso antigos sem família continuam aceitos até expirar se a versão da conta permanecer inicial. Sair com um acesso legado sem família identificável encerra todas as sessões da conta. Na renovação ou no login, o cookie de caminho antigo é removido. Links antigos em `/share/<identificador>` continuam legíveis. Esse formato expõe o identificador no caminho da primeira requisição. Omitir caminhos sensíveis dos logs de acesso e substituir convites antigos reduz essa exposição.

O downgrade recusa restaurar o formato antigo quando há segundo fator ativo ou código de recuperação. Nesses casos use o backup anterior para uma reversão planejada. Nos demais casos o downgrade descarta renovações, invalida convites e remove os campos da revisão.
