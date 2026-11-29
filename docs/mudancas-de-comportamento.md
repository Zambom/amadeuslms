# Mudanças de comportamento em relação à v1

Lista das regras da v1 que a reescrita **não** reproduz literalmente. Cada item
aponta a regra do inventário, o novo comportamento e o motivo. Itens marcados
"Pendente" aguardam aprovação do time; se forem recusados, o comportamento da
v1 é restaurado.

## Etapa 1 - Usuários e autenticação

| # | v1 (inventário 01, `users`) | v2 | Motivo | Status |
|---|---|---|---|---|
| 1 | Qualquer senha não vazia era aceita (regra 7) | Validadores de senha do Django: mínimo 8 caracteres, não numérica, não comum, não parecida com os dados do usuário | Segurança | Pendente |
| 2 | "Esqueci a senha" informava que o e-mail não existe (regra 18) | Mensagem neutra, sem revelar se o e-mail está cadastrado | Evita enumeração de contas | Pendente |
| 3 | Logout por GET (regra 13) | Logout só por POST (botão no menu) | Exigência do Django 5 e proteção contra CSRF | Pendente |
| 4 | `?next=` aceitava qualquer URL (observações) | Só redireciona para o próprio domínio | Evita open redirect | Pendente |
| 5 | E-mail validado com TLD de 2 a 4 letras (regra 6) | Validação padrão de e-mail | Permite domínios como `.digital` e `.online` | Pendente |
| 6 | E-mail diferenciava maiúsculas na unicidade | E-mail gravado em minúsculas e único sem diferenciar maiúsculas | Evita contas duplicadas | Pendente |
| 7 | Foto recortada pelas coordenadas enviadas pelo navegador (regra 5) | Recorte central automático para 200x200 (JPEG); o recorte manual volta junto com a nova tela de perfil | Simplificação temporária | Pendente |
| 8 | `deny_email_change`/`deny_socialname_change` não tinham efeito; campos travados só no HTML (regra 23) | Configurações `accounts.allow_email_change`/`accounts.allow_social_name_change` aplicadas no servidor (tela e API). Padrão: travado, igual ao efeito prático da v1 | Corrige bug | Pendente |
| 9 | Excluir a própria conta não pedia senha (regra 29) | Exige confirmação de senha | Segurança | Pendente |
| 10 | Modo manutenção bloqueava apenas login web (regra 9) | Bloqueia também a emissão de token da API (resposta 503) | Consistência | Pendente |
| 11 | Mensagens em inglês traduzidas por arquivos `.po` | Textos-fonte em português; inglês via tradução | Idioma principal do produto | Pendente |
| 12 | Expiração de sessão com aviso por `django-session-security`: aviso após 3300 s de inatividade, expiração após 3600 s, encerramento ao fechar o navegador (regra 20) | Mantida a regra da v1, sem a biblioteca: middleware próprio + aviso em tela, com os mesmos tempos (agora ajustáveis em Configurações) e encerramento ao fechar o navegador | A proposta de expirar sem aviso foi recusada: o aviso é regra de negócio | Recusado em 28/11/2026; regra da v1 restaurada |

## Etapa 2 - Auditoria (log de ações)

Inventário 05, app `log`, e inventário 01, regras de log de `users`.

| # | v1 | v2 | Motivo | Status |
|---|---|---|---|---|
| 18 | Todo log era espelhado de forma síncrona no Elasticsearch (regra 1) | Só PostgreSQL, com colunas promovidas e indexadas (`subject_id`, `category_id`, `topic_id`, `resource_id`, `resource_type`) | Objetivo da reescrita | Aprovado em 27/11/2026 |
| 19 | O log era alterado depois de criado para fechar o tempo de permanência (regras 4 e 5) | Registro somente inserção; o tempo de permanência terá evento ou coluna própria na etapa 5 | Evita corrida (`latest('id')`) e mantém a trilha confiável | Aprovado em 28/11/2026 |
| 20 | API `/logs/` permitia a qualquer usuário autenticado listar, criar, alterar e apagar logs (regra 9) | `/api/v1/audit-logs/` só leitura e só para administradores | Segurança | Aprovado em 28/11/2026 |
| 21 | Gravar um log de recurso marcava pendências como cumpridas, com bugs de `NameError` e `MultipleObjectsReturned` (regras 6 a 8) | O registro não tem efeito colateral; a conclusão de pendências vira regra explícita na etapa 6 | Separar auditoria de regra de negócio | Aprovado em 28/11/2026 |
| 22 | Eventos sem usuário (cron de notificações) eram atribuídos ao primeiro usuário do banco (05, `notifications` regra 6) | Eventos de sistema ficam sem usuário | Corrige atribuição falsa | Aprovado em 28/11/2026 |
| 23 | Expiração de sessão gravava `user/logout/system` com `condition=session_expire` (01, regra 14) | Evento próprio `user/session_expired/system`, gravado pelo fluxo de expiração que substitui o item 12 | Distingue logout voluntário de expiração | Aprovado em 28/11/2026 |
| 24 | Usuário identificado por texto (`user`, `user_id` sem FK, `user_email`) | Chave estrangeira com `SET_NULL`, mais cópia do e-mail e do nome; o histórico continua após a exclusão do usuário | Integridade e consultas por usuário | Aprovado em 28/11/2026 |
| 25 | Logs guardados para sempre | Continua o padrão (`audit.retention_days = 0`); o admin pode definir um prazo, aplicado pelo comando `purge_audit_logs` | Controle de volume e de dados pessoais | Aprovado em 28/11/2026 |

Eventos novos, que a v1 não registrava: cadastro (`user/signup/user`), redefinição de
senha por e-mail (`user/reset_password/user`), designação de suporte
(`user/make_support/user`) e alteração de configurações (`core/update/settings`, com
valor anterior e novo, e segredos mascarados). Login e edição de perfil pela API levam
`channel: api` no contexto.

## Etapa 3 - Papéis e permissões

Desenho em [arquitetura.md](arquitetura.md#papéis-e-permissões).

| # | v1 (inventário) | v2 | Motivo | Status |
|---|---|---|---|---|
| 13 | Regras de acesso fixas em `amadeus/permissions.py`; papéis derivados de `is_staff` e dos M2M de categoria e disciplina (01, convenção de papéis; 02, glossário de permissões) | Papéis configuráveis com escopo e permissões do catálogo. Os papéis padrão reproduzem as regras da v1 | Permite criar papéis como tutor, monitor e secretaria sem mudar código | Aprovado em 28/11/2026 |
| 14 | `Security.deny_category_edition` impedia o coordenador de editar, excluir e replicar categoria; `Security.deny_subject_edition` impedia o professor de gerir a disciplina (01, `security` regras 5 e 6) | As flags deixam de existir. O mesmo efeito se obtém tirando as permissões de categoria do papel Coordenador ou `subjects.edit`/`subjects.delete` do papel Professor. Padrão igual à v1 com as flags desligadas, e o coordenador continua não sendo afetado pela restrição do professor | Uma única forma de restringir acesso, em vez de flags por caso | Aprovado em 28/11/2026 |
| 15 | No máximo um usuário de suporte (`is_support`), escolhido em "Designar suporte"; o pedido de suporte ia para o primeiro `is_support` numa conversa 1:1 (01, regras 33 e 34; 05, chat regra 12) | Suporte é a permissão `support.attend`, concedida pelo papel padrão Suporte, com vários atendentes. Os pedidos vão para uma caixa compartilhada que qualquer atendente responde (implementada na etapa 8) | Atendimento não depende de uma única pessoa; o papel pode receber permissões de atendimento sem virar administrador | Aprovado em 28/11/2026 |
| 16 | `is_staff` era o administrador do sistema (01, convenção de papéis) | Administrador é um papel de escopo sistema. `is_superuser` fica como acesso de emergência (só via `createsuperuser`, passa por cima de tudo); `is_staff` só libera o Django admin | Separa a conta de recuperação do papel configurável | Aprovado em 28/11/2026 |
| 17 | Exclusão de usuário bloqueada se ele fosse admin, coordenador, professor ou estudante (01, regra 30); o suporte não bloqueava | Bloqueada se o usuário tiver qualquer vínculo de papel, inclusive Suporte e papéis criados pelo admin | Consequência de os vínculos serem genéricos; evita apagar alguém com responsabilidade atribuída | Aprovado em 28/11/2026 |
| 26 | Só o usuário escolhido como suporte recebia os pedidos; o admin (`is_staff`) não (01, regras 33 e 34) | `support.attend` é permissão de designação: só conta quem tem um papel que a concede de forma explícita. O papel Administrador ("concede todas") e o superusuário não entram na fila automaticamente; um administrador que deva atender recebe também o papel Suporte | Sem isso, todo administrador receberia os pedidos de suporte, ao contrário da v1 | Aprovado em 29/11/2026 |
