# Recuperação com armazenamento local

[Documentação](../README.md#documentação) · [Operação](operacao.md) · [Rotação de chaves](rotacao.md) · [Banco de dados](banco-de-dados.md)

O perfil opcional usa PostgreSQL 16 e Restic em um volume próprio. Inclui o dump lógico, uploads, SECRET_KEY, ENCRYPTION_KEY e PREVIOUS_ENCRYPTION_KEYS. Trate o cofre e qualquer restauração como dados sensíveis. A senha do Restic deve ficar em um gerenciador separado, recuperável por outro operador. Sem ela a cópia é inutilizável. Guarde também a revisão das imagens e a configuração restante separadamente.

## Preparar e conferir

1. Gere RESTIC_PASSWORD aleatória e exclusiva com pelo menos 32 caracteres e configure BACKUP_DIR apontando para um diretório absoluto em mídia protegida fora do servidor. Sem BACKUP_DIR, o volume local snapshots serve para ensaios e não cobre perda do host. Teste a montagem e monitore se ela continua presente. Não use uma pasta no Git.
2. Reserve memória para o dump e cache. O ensaio precisa ainda de espaço para os uploads restaurados e uma instância temporária do PostgreSQL no tmpfs. Para volumes grandes, use uma máquina isolada e disco temporário criptografado com capacidade previamente medida.
3. Confirme STORAGE_BACKEND=local. A cópia do banco precede a dos objetos. Agende uma janela sem alterações nos anexos, aguarde a fila e confira o resultado da restauração. Alterações simultâneas podem deixar um objeto ausente ou extra. Uma cópia ausente ou não conferida nunca autoriza um corte de versão.

```sh
docker compose -f docker-compose.yml -f compose.backup.yml build backup
docker compose -f docker-compose.yml -f compose.backup.yml run --rm backup once
docker compose -f docker-compose.yml -f compose.backup.yml run --rm restore-test
docker compose -f docker-compose.yml -f compose.backup.yml up -d backup
```

Se a implantação usa compose.production.yml, inclua esse arquivo logo depois do compose principal em todos os comandos. O ciclo faz uma cópia imediata, verifica o repositório e testa a restauração em uma instância local antes de marcá-la como válida e aguardar 23 horas. Falhas mantêm o conjunto com a etiqueta saude-pendente para investigação. O teste separado repete a recuperação em contêiner sem rede. A retenção mantém 30 diárias e 8 semanais, com limpeza limitada à etiqueta e ao host do serviço. Mantenha uma réplica externa imutável, fora das permissões desse serviço. O healthcheck detecta cópias vencidas. Programe o ensaio a cada entrega e semanalmente fora da janela de gravação e prune, com alarme no monitoramento externo para código de saída diferente de zero. O perfil de ensaio usa cofre somente leitura e rede desativada. Ele verifica os arquivos, executa pg_restore em uma instância vazia, valida o inventário de anexos e informa contagens e duração. Não imprime chaves.

**Metas propostas para homologação**. Até 24 horas de perda e até 4 horas de recuperação completa. Valide as metas com o responsável, volume e custos reais. Cronometre desde o acionamento até login, consulta, leitura de credenciais e abertura de anexos. O tempo do ensaio automatizado cobre apenas o subconjunto acima.

## Recuperar em outra instalação

- Interrompa as gravações e preserve a origem. Prepare uma máquina isolada, cofre em leitura, ambiente descartável e destino vazio em disco criptografado. Use os mesmos binários e versões do snapshot escolhido. Liste snapshots pelo Restic, valide a data antes do incidente, ensaie o ID escolhido com o comando `run --rm restore-test verify ID` e restaure-o em diretório novo usando `restic restore ID --target /recuperacao --verify`. Informe repositório e senha em ambiente protegido. Não exiba os arquivos de chaves no terminal.
- Com banco novo vazio e acesso privado, importe `/recuperacao/work/export/db.dump` com `pg_restore --exit-on-error --no-owner --no-privileges -d BANCO_NOVO /recuperacao/work/export/db.dump`. As funções e a senha do usuário do serviço são provisionadas separadamente. Monte uma cópia de `/recuperacao/uploads` em /app/uploads, gravável pelo UID 1001. Reponha secret, encryption e previous.json pelas três variáveis correspondentes usando o gerenciador. Não inicie a fila com chamadas externas em um ensaio.
- Confira a versão Alembic e inicie a revisão compatível. Execute o ensaio de leitura descrito em [rotação](rotacao.md), valide o catálogo, a reconciliação local, a prontidão e o acesso com conta de teste autorizada. Em incidente, invalide sessões e convites restaurados, troque segredos comprometidos e reconcilie remoções posteriores ao snapshot antes de reabrir acesso. Registre incidentes, duração e contagens, nunca dados individuais. Só então direcione tráfego. Mantenha a versão anterior isolada até o aceite e descarte o ambiente temporário de forma segura.

## Armazenamento S3

O perfil local recusa iniciar para S3. Exija cópia consistente do banco, cofre de chaves e versionamento dos objetos com réplica separada no provedor escolhido. Valide restauração por versão em bucket isolado com os mesmos nomes relativos, permissões privadas, política de expiração de links e conferência de conteúdo. Um objeto pré-assinado continua consultável por quem possuir o link até a expiração. Para invalidação imediata, use armazenamento local ou intermediação autenticada sem redirecionamento antes de habilitar esse modo.
