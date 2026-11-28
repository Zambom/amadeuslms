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
| 12 | Expiração de sessão com aviso por `django-session-security` | Sessão expira após 1 h sem atividade (`SESSION_COOKIE_AGE` + renovação a cada requisição), sem aviso prévio | Remoção de dependência sem manutenção | Pendente |

## Etapa 3 - Papéis e permissões

Desenho em [arquitetura.md](arquitetura.md#papéis-e-permissões).

| # | v1 (inventário) | v2 | Motivo | Status |
|---|---|---|---|---|
| 13 | Regras de acesso fixas em `amadeus/permissions.py`; papéis derivados de `is_staff` e dos M2M de categoria e disciplina (01, convenção de papéis; 02, glossário de permissões) | Papéis configuráveis com escopo e permissões do catálogo. Os papéis padrão reproduzem as regras da v1 | Permite criar papéis como tutor, monitor e secretaria sem mudar código | Aprovado em 28/11/2026 |
| 14 | `Security.deny_category_edition` impedia o coordenador de editar, excluir e replicar categoria; `Security.deny_subject_edition` impedia o professor de gerir a disciplina (01, `security` regras 5 e 6) | As flags deixam de existir. O mesmo efeito se obtém tirando as permissões de categoria do papel Coordenador ou `subjects.edit`/`subjects.delete` do papel Professor. Padrão igual à v1 com as flags desligadas, e o coordenador continua não sendo afetado pela restrição do professor | Uma única forma de restringir acesso, em vez de flags por caso | Aprovado em 28/11/2026 |
| 15 | No máximo um usuário de suporte (`is_support`), escolhido em "Designar suporte"; o pedido de suporte ia para o primeiro `is_support` numa conversa 1:1 (01, regras 33 e 34; 05, chat regra 12) | Suporte é a permissão `support.attend`, concedida pelo papel padrão Suporte, com vários atendentes. Os pedidos vão para uma caixa compartilhada que qualquer atendente responde (implementada na etapa 8) | Atendimento não depende de uma única pessoa; o papel pode receber permissões de atendimento sem virar administrador | Aprovado em 28/11/2026 |
| 16 | `is_staff` era o administrador do sistema (01, convenção de papéis) | Administrador é um papel de escopo sistema. `is_superuser` fica como acesso de emergência (só via `createsuperuser`, passa por cima de tudo); `is_staff` só libera o Django admin | Separa a conta de recuperação do papel configurável | Aprovado em 28/11/2026 |
| 17 | Exclusão de usuário bloqueada se ele fosse admin, coordenador, professor ou estudante (01, regra 30); o suporte não bloqueava | Bloqueada se o usuário tiver qualquer vínculo de papel, inclusive Suporte e papéis criados pelo admin | Consequência de os vínculos serem genéricos; evita apagar alguém com responsabilidade atribuída | Pendente |
