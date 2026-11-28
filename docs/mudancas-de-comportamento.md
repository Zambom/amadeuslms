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
