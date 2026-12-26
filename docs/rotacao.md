# Rotação da chave de cifragem

[Documentação](../README.md#documentação) · [Segurança](seguranca.md) · [Backup e restauração](recuperacao.md) · [Sessões](sessoes.md)

O comando percorre as credenciais dos provedores de IA e os segredos de autenticação em duas etapas, inclusive os que aguardam confirmação. Ele preserva as senhas, os códigos de recuperação, os PINs e as sessões. A chave de assinatura dos tokens é administrada separadamente.

## Preparação

1. Confira o destino de `DATABASE_URL` e a versão das migrações. Teste a restauração de um backup protegido em ambiente isolado e confirme que as chaves correspondentes estão disponíveis no cofre.
2. Gere uma nova chave aleatória de alta entropia no gerenciador de segredos. Reserve uma janela de manutenção e suspenda os processos da API e dos trabalhadores que possam ler ou gravar segredos. A aplicação da rotação mantém os registros afetados bloqueados até o fim da transação no PostgreSQL.
3. Configure `ENCRYPTION_KEY` com a nova chave e `PREVIOUS_ENCRYPTION_KEYS` com uma lista JSON contendo a chave de cifragem anterior e outras ainda necessárias. Por exemplo, o formato da lista é `["<chave anterior>","<chave mais antiga>"]`. Injete os valores pelo gerenciador de segredos. Mantenha `SECRET_KEY` estável e distinta da nova chave.
4. Em instalações antigas que usavam a mesma chave para assinatura e cifragem, inclua a chave de cifragem histórica na lista. O leitor de credenciais de IA também reconhece a chave de assinatura atual para os registros legados. Para os autenticadores, a chave histórica precisa estar na lista.

## Execução

Na pasta `backend`, use o mesmo ambiente Python e a mesma configuração da API. Execute a simulação primeiro.

```sh
python -m scripts.rotate_keys --dry-run
```

Omitir as opções também executa uma simulação. O comando conta campos já protegidos pela chave atual, campos que precisam de recifragem e campos inválidos. A simulação tenta recifrar em memória e confirma a leitura com a nova chave. A saída contém apenas contagens e mensagens operacionais.

Se houver campos inválidos, mantenha as chaves antigas e verifique a configuração do cofre antes de repetir. Com a simulação concluída sem erros, aplique e confira novamente.

```sh
python -m scripts.rotate_keys --apply
python -m scripts.rotate_keys --dry-run
```

O processo retorna código zero quando conclui com sucesso. Qualquer campo ilegível cancela a gravação de todos os campos da transação. Se a conexão cair durante a confirmação, repita a simulação para determinar o estado persistido. O comando preserva campos que já abrem com a nova chave, inclusive em execuções repetidas.

## Retorno ao serviço

1. Confirme zero campos inválidos e zero campos em chaves anteriores. Remova as chaves anteriores da configuração ativa definindo `PREVIOUS_ENCRYPTION_KEYS=[]`. Repita a simulação.
2. Atualize todos os processos com a mesma configuração, reinicie a aplicação e valide um login com segundo fator e o acesso ao provedor usando uma conta de teste.
3. Registre a data, a versão da chave no cofre e as contagens. Preserve as chaves antigas no cofre com acesso restrito pelo prazo de retenção dos backups que dependem delas.

Para voltar à chave anterior depois da aplicação, mantenha a janela de manutenção, ponha a chave anterior em `ENCRYPTION_KEY` e a chave nova em `PREVIOUS_ENCRYPTION_KEYS`. Repita o procedimento completo. Em caso de comprometimento, substitua também as credenciais dos provedores e reprovisione os autenticadores expostos.
