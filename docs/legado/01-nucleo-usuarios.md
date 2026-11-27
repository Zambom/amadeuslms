# Inventário de regras de negócio: núcleo e usuários (Amadeus LMS, Django 1.11)

Escopo: `amadeus/`, `users/`, `security/`, `themes/`, `mailsender/`, `api/`, `environment_creation/`, `utils/`. Migrations e locale ignorados (exceto quando um seed de migration define um valor padrão do sistema; nesses casos isso está indicado). Os caminhos são relativos a `/home/user/repos/amadeuslms`.

Convenção de papéis no código: **não existe papel armazenado**. O papel é derivado em cada contexto:
- **admin** = `User.is_staff=True`;
- **coordenador** = usuário em `Category.coordinators`;
- **professor** = usuário em `Subject.professor`;
- **estudante** = usuário em `Subject.students`.

Um mesmo usuário pode acumular vários papéis em espaços diferentes. Também existe o **suporte** (`User.is_support`), que é um único usuário designado.

---

## amadeus

### Propósito
É o projeto Django: settings, roteamento raiz, funções centrais de permissão, context processors globais (tema e contadores de notificação), handlers de erro, roteamento de websocket e templatetags compartilhadas.

### Modelo de dados
Não tem modelos próprios. Depende dos singletons `themes.Themes(id=1)`, `security.Security(id=1)` e `mailsender.MailSender(id=1)`.

| modelo | campos relevantes | relações |
|---|---|---|
| (nenhum) | - | Lê `Category.coordinators`, `Subject.professor/students/category`, `Resource.visible/all_students/students/groups/topic.repository` |

### Regras de negócio
1. Os papéis `Student`, `Professor`, `Coordinator` e `SystemAdmin` são declarados sem nenhuma permissão (`amadeus/roles.py:15-28`). Nenhum código chama `assign_role`, então na prática o controle de acesso não usa django-role-permissions.
2. **Analytics/dashboards**: tem acesso quem é `is_staff` ou coordenador de pelo menos uma categoria (`amadeus/permissions.py:26-33`). No menu, o admin vai para `dashboards:view_manager_dashboard` e o coordenador vai para `dashboards:view_categories` (`amadeus/templates/base.html:427-432`).
3. **Permissão de categoria** (editar/excluir categoria, criar/replicar assunto): vale para `is_staff` ou para coordenador daquela categoria (`amadeus/permissions.py:45-52`).
4. **Gestão de categoria**: `is_staff` sempre tem. O coordenador da categoria só tem se `Security.deny_category_edition=False` (`amadeus/permissions.py:55-65`).
5. **Permissão de assunto** (editar/excluir assunto, criar tópico): vale para `is_staff`, professor do assunto ou coordenador da categoria do assunto (`amadeus/permissions.py:76-86`).
6. **Gestão de assunto**: `is_staff` sempre tem. O professor só tem se `Security.deny_subject_edition=False`. O coordenador da categoria tem sempre, sem depender da flag (`amadeus/permissions.py:89-102`).
7. **Ver assunto**: vale para quem tem a permissão da regra 5 ou é estudante do assunto (`amadeus/permissions.py:111-118`).
8. **Estudante na categoria**: verdadeiro se o usuário é estudante de algum assunto com aquele `category__slug` (`amadeus/permissions.py:126-131`).
9. **Acesso a recurso**: quem tem a permissão da regra 5 no assunto do recurso sempre acessa. Os demais só acessam se `resource.visible` **ou** `resource.topic.repository`, e além disso uma destas condições: (a) `resource.all_students` e o usuário é estudante do assunto; (b) o usuário está em `resource.students`; (c) o usuário participa de um grupo vinculado ao recurso (`amadeus/permissions.py:140-156`).
10. A página raiz `/` redireciona para `subjects:home` se o usuário está autenticado e para `users:login` caso contrário (`amadeus/views.py:18-22`).
11. Os erros 404, 403, 500 e 400 redirecionam todos para a tela de login. Nenhuma página de erro é exibida (`amadeus/views.py:25-38`, `amadeus/urls.py:67-70`).
12. O context processor `theme` carrega `Themes.objects.get(id=1)` em toda requisição e expõe `contrast_cookie=True` se o cookie `contrast_check` existir (`amadeus/context_processors.py:22-33`).
13. `notifications_count` conta as `Notification` do usuário com `viewed=False` e `creation_date` igual a hoje (`amadeus/context_processors.py:35-45`).
14. `mural_notifications_count`: quem tem permissão de analytics (admin/coordenador) conta todas as `MuralVisualizations` não vistas. Os demais contam só as que **não** são de post de assunto (`post__subjectpost__isnull=True`) (`amadeus/context_processors.py:47-60`).
15. `chat_notifications_count` conta as `ChatVisualizations` não vistas do usuário (`amadeus/context_processors.py:62-72`).
16. Os badges de contagem mostram `+99` acima de 99 e ficam ocultos quando o valor é 0 (`amadeus/templates/base.html:410,416,422-423`).
17. O menu de configurações (Designar suporte, Usuários, Categorias, Notícias, Mail Sender, Segurança, Tema, Webconferência, Elastic, Criação em massa) só aparece para `is_staff` (`amadeus/templates/base.html:223-252,288-303`).
18. O botão "falar com suporte" aparece para todo usuário que não é o suporte. Se não há suporte designado, o JS avisa "The responsible for the support has not being assigned yet." (`amadeus/templatetags/permissions_tags.py:21-28`, `amadeus/templates/base.html:436-438`).
19. Paginação: com até 6 páginas, mostra todas. Acima disso, mostra uma janela de 6 páginas em torno da atual (de n-4 a n+1, ajustada nas bordas), preservando os demais parâmetros GET (`amadeus/templatetags/pagination.py:17-58`).
20. Sessão: aviso de expiração após 3300 s de inatividade, expiração após 3600 s e encerramento ao fechar o navegador (`amadeus/settings.py:148-150`, `amadeus/templates/base.html:543`).
21. Login por e-mail: `LOGIN_URL=users:login`, `LOGIN_REDIRECT_URL=subjects:home`, `AUTH_USER_MODEL=users.User`, backend `ModelBackend`, que recusa usuários `is_active=False` (`amadeus/settings.py:224-230`).
22. Login externo por token: qualquer GET anônimo com `?token=<AccessToken OAuth2>` autentica a sessão como o dono do token. Esse middleware é global (`amadeus/settings.py:103`, `subjects/middleware.py:22-32`).
23. Idiomas `pt-br` (padrão) e `en`, fuso `America/Recife`, `USE_TZ=True`. Os formatos de data `%d/%m/%y` e `%m/%d/%y` são aceitos na entrada (`amadeus/settings.py:175-188,265-266`).
24. Limite global de upload: `MAX_UPLOAD_SIZE` de 10 MB (`amadeus/settings.py:291`).
25. API REST: autenticação padrão apenas por OAuth2 bearer. As permissões padrão são `AllowAny`, `IsAuthenticated` e `DjangoModelPermissionsOrAnonReadOnly` combinadas em AND, com paginação de 10 itens (`amadeus/settings.py:270-281`). Escopos OAuth2: `read` e `write` (`amadeus/settings.py:287`).
26. O upload de anexos do Summernote exige autenticação (`amadeus/settings.py:336`).
27. E-mail padrão: SMTP `smtp.gmail.com:587` com TLS e remetente `amadeusteste@gmail.com`. É usado quando o MailSender ainda está com o host de exemplo (`amadeus/settings.py:253-260`).
28. Tarefas cron: `notifications.cron.notification_cron` diariamente às 05:30 e `goals.cron.setgoals_cron` diariamente às 00:00 (`amadeus/settings.py:206-211`).
29. Websocket (channels 1.x): `websocket.connect` vai para `mural.consumers.ws_add` e `websocket.receive` vai para `ws_message` (`amadeus/routing.py:16-19`). A camada de canal é em memória (`amadeus/local_settings.py:22-27`).
30. Os arquivos de mídia só são servidos pelo Django quando `DEBUG=True` (`amadeus/urls.py:64-65`).

### Fluxos/telas principais
- `/` faz o redirecionamento inicial. `base.html` é o layout com menus condicionados por papel, os contadores de notificação, alto contraste e troca de idioma.
- `/admin/` (Django admin), `/api-docs/`, `/o/` (OAuth2), `/summernote/`, `/session_security/`, `/i18n/`.

### Integrações e tarefas agendadas
- Cron (django-crontab) conforme a regra 28. Em produção, os jobs são disparados por `jobs.sh` via `manage.py crontab run <hash>`.
- O Channels/websocket entrega presença, chat e mural.
- OAuth2 provider e Swagger.

### Observações para a reescrita
- `SECRET_KEY` hardcoded (`amadeus/settings.py:31`) e senha SMTP do Gmail no código (`amadeus/settings.py:259-260`). Há um comentário com a senha de superuser `admin/amadeus2358` (`amadeus/settings.py:158`). Uma migration cria o usuário admin `admin@amadeus.com` com senha `admin` (`users/migrations/0006_auto_20201001_2032.py:11-15`).
- `ALLOWED_HOSTS=["*"]` (`amadeus/settings.py:217`), o que combinado com `build_absolute_uri` no reset de senha permite envenenamento do link pelo Host header.
- Templates com `"debug": True` (`amadeus/settings.py:133`). A URL `__debug__/` fica sempre montada (`amadeus/urls.py:61`).
- O login por `?token=` (regra 22) não verifica expiração do token, `is_active` nem o modo manutenção. Na prática é um bypass de autenticação para quem tiver qualquer token, inclusive vencido.
- Os handlers de erro mandam tudo para o login e escondem falhas reais, como 500 em importação.
- `notifies` compara um `DateField` com `datetime.now()` ingênuo (`amadeus/context_processors.py:41`, `notifications/models.py:38`). Também não está claro se o badge deveria contar só as notificações de hoje.
- Os singletons `Themes/Security/MailSender` são buscados com `get(id=1)`. Se a linha não existir, todo request quebra. A reescrita deve tratá-los como configuração com default.
- A camada de channels em memória não funciona com mais de um processo. Existe `asgi-redis` nos requisitos, mas não é usado.
- Typo `has_category_manage_permissiosn` (`amadeus/permissions.py:55`). Os papéis do `roles.py` são código morto.
- `DjangoModelPermissionsOrAnonReadOnly` está nas permissões padrão, mas nada atribui permissões de modelo. O efeito real dessas permissões padrão é ambíguo.

---

## users

### Propósito
Modelo de usuário customizado (login por e-mail), autenticação web, auto-cadastro, recuperação/troca de senha, perfil, CRUD de usuários pelo admin, designação do usuário de suporte e broadcast de presença (online/offline).

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `User` (AbstractBaseUser + PermissionsMixin) | `email` EmailField **unique**, regex `^[\w.@+-]+$` (USERNAME_FIELD); `username` Char(100) obrigatório (é o **primeiro nome**); `last_name` Char(100) obrigatório; `social_name` Char(100) null/blank; `description` Text blank; `image` ImageField `users/` null, validador de content-type jpeg/png; `date_created` auto_now_add; `last_update` auto_now; `show_email` Int null, choices 1 = todos, 2 = colegas, 3 = ninguém, default 1; `is_support` bool default False; `is_staff` bool default False (rótulo "Administrator"); `is_active` bool default True; `is_superuser`/`groups`/`user_permissions` (PermissionsMixin) | M2M reversas: `Category.coordinators` (`coordinators`), `Subject.professor` (`professors`), `Subject.students` (`subject_student`), grupos, logs (por `user_id`, sem FK) |

Referências: `users/models.py:40-122`.

### Regras de negócio
1. A autenticação é por e-mail (`USERNAME_FIELD="email"`). `REQUIRED_FIELDS` são `username` e `last_name` (`users/models.py:88-89`).
2. Nome exibido: `social_name` se preenchido, senão `username + " " + last_name` (`users/models.py:97-98`). `get_full_name` e `fullname` ignoram o nome social (`users/models.py:41-42,100-101`).
3. Imagem do usuário: se não existir no disco, usa `static/img/no_image.jpg` (`users/models.py:106-112`).
4. Validações de imagem: content-type só jpeg/png (`users/models.py:26-37`) e tamanho máximo de 10 MB (`users/forms.py:33,51-63`).
5. A imagem é recortada pelas coordenadas x/y/width/height enviadas pelo cliente e redimensionada para 200x200. Depois disso, enquanto o arquivo passar de 1 MB, é reduzida 10% a cada iteração (`users/forms.py:118-149`, `utils/image.py:8-19`).
6. Validação de e-mail nos formulários: `validate_email` mais a regex `[\w.%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,4}`, que limita o TLD a 2-4 letras (`users/forms.py:35-49`).
7. Senha: obrigatória na criação. Confirmação (`password2`) precisa ser igual (`users/forms.py:65-93`). Os `AUTH_PASSWORD_VALIDATORS` **não são aplicados** e `MIN_PASS_LENGTH=8` não é usado (`users/forms.py:32`).
8. **Login web**: aceita POST com `email` e `password`. Credenciais inválidas mostram "E-mail or password are incorrect." e preservam o e-mail digitado (`users/views.py:694-728`).
9. **Modo manutenção**: com `Security.maintence=True`, só `is_staff` consegue logar. Os demais veem "System under maintenance. Try again later" (`users/views.py:700,724-725`).
10. Depois do login, redireciona para `?next=` se presente, senão para `home`. Um usuário já autenticado que acessa o login é redirecionado para `home` (`users/views.py:718-723,729-730`).
11. No login, envia o evento websocket `user_status` "Online" para o grupo `user-<id>` de **todos** os outros usuários (`users/views.py:703-716`).
12. O login gera Log `component=user, action=access, resource=system` quando há usuário autenticado ao final (`users/views.py:686`, `log/decorators.py:27-55`).
13. **Logout** (GET): encerra a sessão, envia `user_status` "Offline" para todos e registra Log `user/logout/system`. Redireciona para `users:login` (`users/views.py:735-767`, `users/urls.py:19`).
14. **Expiração de sessão**: quando a inatividade passa de `SESSION_SECURITY_EXPIRE_AFTER` (3600 s), registra Log `user/logout/system` com `context={'condition':'session_expire'}` e envia "Offline" para todos (`users/middleware.py:32-69`).
15. **Auto-cadastro** (`/users/signup/`): bloqueado (redireciona ao login) quando `Security.allow_register=True`. O nome do campo é enganoso: ele significa "não permitir auto-cadastro" (`users/views.py:501-507`, `security/models.py:18-20`).
16. Campos do cadastro: email, username, last_name, social_name, image, show_email e senha com confirmação. Não há verificação de e-mail, login automático nem log. Mensagem: "User successfully registered!", com redirecionamento para o login (`users/forms.py:96-171`, `users/views.py:481-499`).
17. Na tela de login, o botão "Sign Up" só aparece se o auto-cadastro estiver permitido. "Esqueci minha senha" aparece sempre (`users/templates/users/login.html:77-95,115-126,153-156`).
18. **Esqueci a senha**: se o e-mail não existe, mostra "No user is associated with this email address" (`users/views.py:599`). Se existe, gera uid base64 e token com `default_token_generator` e envia o e-mail com o link absoluto `users:reset_password_confirm` (`users/views.py:521-598`).
19. Envio do e-mail de reset: se `MailSender.latest("id").hostname == "example.com"`, usa o SMTP de `settings` (`send_mail`, de `DEFAULT_FROM_EMAIL`). Caso contrário, usa o SMTP configurado no MailSender, com TLS quando `crypto` é 3 ou 4 (`users/views.py:557-588`).
20. **Confirmar reset**: o token precisa ser válido para o usuário. Exige nova senha com confirmação. Sucesso mostra "Password reset successfully."; token inválido mostra "The reset password link is no longer valid." (`users/views.py:617-643`).
21. **Trocar senha** (logado): exige a senha atual correta e a nova senha com confirmação. Mantém a sessão (`update_session_auth_hash`) e registra Log `user/change_password/user` (`users/forms.py:337-377`, `users/views.py:358-401`).
22. **Editar perfil**: campos email, username, last_name, social_name, description, show_email e image. Registra Log `user/edit_profile/user` (`users/forms.py:174-253`, `users/views.py:442-478`).
23. No perfil, `username` e `last_name` aparecem somente leitura (`users/forms.py:250-251`). `email` e `social_name` aparecem somente leitura porque os kwargs `change_email`/`change_socialname` têm default `True` e a view de edição não os repassa. Assim, as flags `deny_email_change`/`deny_socialname_change` **não têm efeito** (`users/forms.py:184-205`, `users/views.py:417-428` está em uma DetailView e nunca é chamado). O `readonly` é só no HTML.
24. **Gerenciar usuários** (somente `is_staff`): lista paginada de 10 em 10, ordenada por `social_name, username`, excluindo o próprio admin (`users/views.py:63-80`).
25. Busca de usuários (somente `is_staff`): `icontains` em username, last_name, social_name e email, excluindo o próprio admin. Busca vazia redireciona para a lista (`users/views.py:90-125`).
26. **Criar usuário** (somente `is_staff`): pode definir `is_staff` e `is_active`, e a senha é obrigatória. Registra Log `user/create/user` com `user_id`, `user_name` e `user_email` (`users/forms.py:256-334`, `users/views.py:136-174`).
27. **Editar usuário** (somente `is_staff`, identificado pelo e-mail na URL): senha em branco mantém a atual (`users/forms.py:68-69,82-83,309-310`). Registra Log `user/update/user` (`users/views.py:184-234`).
28. **Excluir usuário pelo admin** (`/users/delete/<email>/`): um não-staff é redirecionado para `subjects:home` (`users/views.py:258-265`).
29. **Excluir a própria conta** (`/users/remove_account/`): qualquer usuário logado (`users/urls.py:43`, `users/views.py:267-275`).
30. Bloqueio de exclusão: não exclui se o usuário for `is_staff`, coordenador de alguma categoria, professor de algum assunto **ou** estudante de algum assunto. Nesse caso mostra a mensagem de dependência (`users/utils.py:17-36`, `users/views.py:299-302`).
31. Na exclusão efetiva, apaga também o arquivo de imagem do disco. O admin volta para `users:manage` e a autoexclusão vai para `users:login` (`users/views.py:308-321`).
32. Toda tentativa de exclusão registra Log `user/delete/user` (pelo admin) ou `user/remove_account/user` (autoexclusão), com `context.dependencies` true ou false (`users/views.py:280-329`).
33. **Designar suporte** (somente `is_staff`): zera `is_support` em todos e marca apenas o selecionado, de modo que existe no máximo um suporte. O formulário vem preenchido com o suporte atual (`users/views.py:646-677`).
34. O usuário de suporte é exibido com o prefixo "[Support]" no chat, e `chat:support` abre conversa com o primeiro `is_support` (`chat/views.py:709`, `chat/templates/chat/talk.html:27`).
35. Rótulos de papel no perfil/lista: nomes das categorias coordenadas, dos assuntos como professor e dos assuntos como estudante, ou "Is not a ..." (`users/templatetags/profile_verifies.py:21-46`).
36. O Django admin registra `User` com `list_display` username, social_name, email, is_staff e is_active, e busca por username, social_name e email (`users/admin.py:19-25`).
37. `show_email` (1 = todos, 2 = colegas, 3 = ninguém) é gravado, mas **não é aplicado** em nenhuma view ou template deste escopo (grep: só aparece em forms e serializers).
38. Serializer de backup e restauração (usado por outros apps): se o e-mail já existe, reaproveita o usuário existente. Se não existe, cria um novo com todos os campos do backup (`fields='__all__'`). Também extrai a imagem do ZIP e renomeia para `users/img_<timestamp>.<ext>` (`users/serializers.py:25-70`).
39. `UserSerializer` (API) expõe username, email, image_url, datas, last_name, social_name, is_staff, is_active e `unseen_msgs`, que é a contagem de mensagens de chat não vistas entre o solicitante e o usuário (`users/serializers.py:73-93`).

### Fluxos/telas principais
- Login, logout, cadastro, esqueci a senha e nova senha.
- Perfil, edição de perfil (com crop de imagem), troca de senha e excluir conta.
- Admin: lista e busca de usuários, criar, editar, excluir e designar suporte.

### Integrações e tarefas agendadas
- E-mail de reset de senha (SMTP via MailSender ou settings).
- Websocket channels: presença online/offline via `Group("user-<id>")`.
- `UserViewSet` (DRF) em `/api/usersapi/`.
- Logs (`log.Log`) em create, update, delete, remove_account, change_password, edit_profile, access, logout e expiração de sessão.

### Observações para a reescrita
- **Open redirect** pelo parâmetro `next` no login (`users/views.py:718-721`).
- **Logout via GET** sem CSRF (`users/urls.py:19`).
- **Enumeração de e-mails** no "esqueci a senha" (`users/views.py:599`).
- O link de reset usa o Host da requisição, e `ALLOWED_HOSTS='*'` está ativo.
- As flags `deny_email_change`/`deny_socialname_change` não funcionam. Os campos "readonly" (email, nome e sobrenome) podem ser alterados por POST forjado (`users/forms.py:193-205,250-251`). Trocar o e-mail muda o login.
- Política de senha inexistente: validators do Django não são chamados e qualquer senha não vazia é aceita.
- A regex de e-mail com TLD de 2-4 letras impede cadastrar e-mails `.online`/`.digital` e também editar/excluir esses usuários pela URL (`users/urls.py:30,35`).
- `has_dependencies` torna praticamente impossível excluir usuário ativo, inclusive outro admin. Não existe desativação em massa. A regra real é "só exclui usuário sem vínculo".
- `log_context = {}` é atributo de classe mutável e compartilhado entre requisições, então dados de um log vazam para o próximo (`users/views.py:145,193,248`).
- Os `clean_*` devolvem `ValueError` (a classe) como valor em vez de lançar `ValidationError`. Funciona por efeito colateral de `_errors` e é frágil.
- `UserForm` é usado no Django admin, mas lá não há campos de senha coerentes (`users/admin.py:22`).
- Broadcast de presença O(N) para todos os usuários do sistema a cada login, logout ou expiração.
- `UserViewSet` define `permissions_classes` (com typo), então valem os defaults globais. O ModelViewSet de usuários fica exposto com CRUD (`users/views.py:771-775`).
- O `UserBackupSerializer` com `fields='__all__'` permite que a restauração de backup crie usuários com `is_staff`/`is_superuser`/`password` vindos do arquivo.
- Crop com coordenadas do cliente sem validação e `os.remove` de caminhos derivados.
- `Profile.get_form_kwargs` é código morto e chama `super(UpdateView, ...)` (`users/views.py:417-428`).
- `show_email` é uma regra de privacidade declarada e não implementada.

---

## security

### Propósito
Singleton de configuração de segurança global, editável apenas pelo admin.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Security` (singleton id=1, criado por migration de dados) | `allow_register` bool default False (rótulo "Não permitir auto-cadastro"); `maintence` bool default False; `deny_category_edition` bool default **True**; `deny_subject_edition` bool default **True**; `deny_email_change` bool default True; `deny_socialname_change` bool default True | nenhuma |

Referências: `security/models.py:17-38`.

### Regras de negócio
1. Só `is_staff` logado edita. A tela sempre edita `Security(id=1)` e após salvar redireciona para `subjects:home` com "Security settings updated successfully!" (`security/views.py:24-41`).
2. Todos os 6 campos são editáveis no formulário (`security/forms.py:19-29`).
3. `allow_register=True` desativa o auto-cadastro web e esconde o botão "Sign Up" (`users/views.py:504`, `users/templates/users/login.html:77`). A API `/api/users/register` **ignora** a flag (`api/views.py:193-202`).
4. `maintence=True`: no login web e no token mobile, só `is_staff` consegue entrar (`users/views.py:700`, `api/views.py:88`). Sessões já abertas continuam válidas e o login por `?token=` ignora a flag.
5. `deny_category_edition=True` impede o coordenador de editar, remover ou replicar categoria. O admin não é afetado (`amadeus/permissions.py:60-63`, `categories/views.py:110,197,270`).
6. `deny_subject_edition=True` impede o **professor** de gerir o assunto. O coordenador da categoria e o admin não são afetados (`amadeus/permissions.py:93-99`).
7. `deny_email_change` e `deny_socialname_change` **não têm efeito real** (ver users, regra 23).
8. Valores iniciais do seed: `allow_register=False` e `maintence=False` (`security/migrations/0002_auto_20170110_1807.py:15`).

### Fluxos/telas principais
- `/security/`: formulário único de flags.

### Integrações e tarefas agendadas
- Nenhuma. As flags são lidas por users, api, categories e permissions.

### Observações para a reescrita
- Nomes invertidos ou enganosos (`allow_register` significa negar) e typo `maintence`.
- O modo manutenção não derruba sessões nem bloqueia a API (exceto `/api/token`) nem o login por token GET.
- Não há log de alteração de configuração.
- Duas flags estão quebradas (regra 7).

---

## themes

### Propósito
Singleton de identidade visual: título, favicon, logos, nota de rodapé e paleta CSS. Também registra em log o clique em alto contraste.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Themes` (singleton id=1) | `title` Char(200) default "Projeto Amadeus"; `favicon`, `small_logo`, `large_logo`, `high_contrast_logo` ImageField `themes/` null/blank, validador jpeg/png; `footer_note` Text blank; `css_style` Char(50) default "green", choices green/contrast/red/red_green/black/blue | nenhuma |

Referências: `themes/models.py:26-40`.

### Regras de negócio
1. Só `is_staff` acessa `/themes/`, `/themes/basic_elements` e `/themes/css_selector`. Ao salvar redireciona para `subjects:home` com "Theme settings updated successfully!" (`themes/views.py:27-107`).
2. "Elementos básicos" edita título, favicon, os três logos e a nota de rodapé. Cada imagem tem limite de 10 MB (`themes/forms.py:20-79`).
3. "Seletor CSS" edita apenas `css_style` (radio) (`themes/forms.py:81-88`). O CSS carregado é `css/themes/<css_style>.css` (`amadeus/templates/base.html:100`).
4. Se o cookie `contrast_check` existe, o CSS `contrast.css` sobrepõe o tema. O cookie é ligado e desligado por JS no cliente (`amadeus/templates/base.html:97-98,366-386`, `amadeus/context_processors.py:28-31`).
5. `/themes/contrast` registra o Log `contrast/click/contrast` (só para usuário autenticado) e redireciona para o `HTTP_REFERER` (`themes/views.py:110-113`).
6. Fallbacks estáticos quando o arquivo não existe: favicon `img/favicon_amadeus.png`, logo pequena `img/logo_pequena_amadeus.png`, logo grande `img/logo_grande_amadeus.png` e alto contraste `img/alto_contraste_logo_amadeus.png` (`themes/models.py:42-72`).
7. O título do tema compõe o `<title>` de todas as páginas e o cabeçalho (`amadeus/templates/base.html:20,159-160`).
8. A nota de rodapé aparece no login apenas se não for vazia nem `<p><br></p>`, e é renderizada **sem escape** (`users/templates/users/login.html:214-219`).

### Fluxos/telas principais
- Índice de tema, elementos básicos (upload) e seletor de cores.

### Integrações e tarefas agendadas
- Nenhuma.

### Observações para a reescrita
- `themes/forms.py` usa `_` sem importar, então qualquer imagem acima de 10 MB gera NameError (500). A mensagem diz 2 MB, mas o limite é 10 MB (`themes/forms.py:21,29`).
- `themes/models.py:24` usa `ValidationError` sem importar. Além disso, o validador só roda se `path.isfile(value.name)`, o que na prática quase nunca acontece. Assim, não há validação real do tipo das logos.
- `footer_note` sem escape é XSS armazenado (vindo de admin).
- `Contrast` sem `Referer` faz `HttpResponseRedirect(None)`.
- A escolha `css_style="contrast"` coexiste com o cookie de contraste, e a regra é redundante.

---

## mailsender

### Propósito
Singleton de configuração SMTP usado no envio de e-mail do sistema (neste escopo, só o reset de senha).

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `MailSender` (singleton id=1) | `description` Char(200); `hostname` Char(200); `port` Int; `username` Char(200); `password` Char(256) **texto puro**; `crypto` Int, choices 1 = Não, 2 = SSL, 3 = TLS, 4 = "TLS, se possível" | nenhuma |

Referências: `mailsender/models.py:17-30`.

### Regras de negócio
1. Só `is_staff` edita, sempre o registro id=1. Ao salvar redireciona para `subjects:home` com "Mail Sender configuration updated successfully!" (`mailsender/views.py:25-42`).
2. Todos os campos são obrigatórios no formulário. A senha é exibida preenchida (`PasswordInput(render_value=True)`) (`mailsender/forms.py:19-26`).
3. Seed inicial: `hostname="example.com"`, port 25, usuário e senha "example", crypto 1 (`mailsender/migrations/0002_auto_20170106_1653.py:15`).
4. `hostname == "example.com"` funciona como sentinela de "não configurado": o envio usa o SMTP de `settings.py` (`users/views.py:559-566`).
5. `crypto` 3 ou 4 ativa `use_tls=True`. `crypto` 1 ou 2 envia sem TLS, e a opção SSL **não é implementada** (`users/views.py:568-579`).
6. O remetente é sempre `DEFAULT_FROM_EMAIL` de settings. Não há campo "from" (`users/views.py:581-586`).

### Fluxos/telas principais
- `/mailsender/`: formulário único.

### Integrações e tarefas agendadas
- SMTP. Não há botão de teste de envio.

### Observações para a reescrita
- Senha SMTP guardada em texto puro e devolvida ao navegador.
- A view de edição usa `get(id=1)`, mas o envio usa `latest("id")`, uma inconsistência se houver mais de uma linha.
- A opção SSL é enganosa (regra 5).
- O reset de senha usa `fail_silently=False` sem tratamento, então uma falha de SMTP vira 500 e acaba redirecionada para o login.

---

## api

### Propósito
API REST (DRF + OAuth2) para o app mobile "amadeus-droid": token, login, cadastro, dispositivos FCM, assuntos, participantes, chat, mural e pendências. Também envia push notifications via FCM.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| (nenhum próprio; `api/models.py` vazio) | Usa `oauth2_provider.Application` (nome `"amadeus-droid"`), `fcm_django.FCMDevice` (name, registration_id, type, user, active) | `User`, `Subject`, `TalkMessages`, `Conversation`, `ChatVisualizations`, `ChatFavorites`, `SubjectPost`, `Comment`, `MuralVisualizations`, `MuralFavorites`, `Notification`, `Log` |

### Regras de negócio
1. Rotas: `/api/logs`, `/api/usersapi`, `/api/users`, `/api/mural`, `/api/subjects`, `/api/participants`, `/api/chat` (routers DRF), `/api/token`, `/api/pendencies` e `/api/docs/` (`api/urls.py:29-45`).
2. Todas as respostas usam o envelope JSON `{data, message, type, title, success, number, extra}` (por exemplo `api/views.py:119-124`).
3. **`POST /api/token`** (csrf_exempt, sem DRF): recebe `email` e `password` no JSON e autentica. Em modo manutenção só `is_staff` passa. Exige uma `Application` OAuth chamada `amadeus-droid` e repassa um grant `password` para `http://localhost:8008/o/token/` (URL hardcoded). Em qualquer falha devolve corpo vazio ou "Error" (`api/views.py:71-131`).
4. **`POST /api/users/login`** (`AllowAny`): procura o usuário só pelo `email`, **sem senha**, devolve os dados serializados e registra Log `mobile/access/system` (`api/views.py:151-189`).
5. **`POST /api/users/register`** (`AllowAny`): usa `RegisterUserForm` (mesmas validações do web) e ignora `Security.allow_register` (`api/views.py:191-226`).
6. **`POST /api/users/register_device`** (autenticado): cria um `FCMDevice` (name "phone", type "android") para o usuário do `email` no corpo e desativa outros devices com o mesmo `registration_id` (`api/views.py:228-265`).
7. **`POST /api/users/logout`** (autenticado): apaga o FCMDevice (`registration_id` + email), faz logout e registra Log `mobile/logout/system` (`api/views.py:267-307`).
8. **`get_subjects`** (autenticado): `is_staff` recebe todos os assuntos ordenados por nome. Os demais recebem os assuntos em que são estudante, professor ou coordenador da categoria (`api/views.py:320-368`).
9. **`GET list_subjects`** (`AllowAny`): lista os assuntos com `external_access=True`, com filtro opcional por janela de inscrição (`subscribe_init`/`subscribe_end`) (`api/views.py:370-411`).
10. **`subscribe`** (autenticado): adiciona o usuário do `email` como estudante do assunto `subject_slug`, sem checar `external_access`, período de inscrição nem identidade (`api/views.py:413-443`).
11. **`get_participants`** (autenticado): devolve estudantes, professores e coordenadores da categoria do assunto, exceto o solicitante, e registra Log `mobile/view/subject_participants` (`api/views.py:459-521`).
12. **`get_messages`** (autenticado): mensagens da conversa entre `email` e `user_two`, da mais recente para a mais antiga, com paginação 1-based (`page`, `page_size`). Marca como vistas as não vistas daquele interlocutor e registra Log `mobile/view/talk` (`api/views.py:541-632`).
13. **`send_message`** (autenticado): cria a `Conversation` se não existir, grava o texto envolto em `<p>` com imagem opcional e assunto opcional (espaço "subject" ou "general"). Em seguida: envia websocket para o destinatário, cria `ChatVisualizations` não vista, dispara push FCM e registra Log `mobile/send/message` (`api/views.py:634-788`).
14. **`favorite_messages`**: com `favor="true"`, cria os favoritos que faltam. Com `"false"`, remove os favoritos dessas mensagens (`api/views.py:790-841`).
15. **`get_posts`** (autenticado): posts do mural do assunto (`only_fav`, `only_mine`), ordenados por `-most_recent`, com paginação 0-based. Na página 0, marca como vistas as visualizações de posts e comentários do assunto. Registra Log `mobile/view/mural` (`api/views.py:853-927`).
16. **`get_comments`**: comentários do post ordenados por `-last_update`, com paginação 0-based. O log é atribuído ao **autor do post**, não ao solicitante (`api/views.py:929-989`).
17. **`create_post`**: cria um `SubjectPost` com `action` vindo do cliente. Para cada usuário retornado por `getSpaceUsers` (admins, professores, coordenadores e estudantes do assunto/recurso): cria `MuralVisualizations`, envia push e websocket. Registra Log `mobile/send/mural` (`api/views.py:991-1102`, `mural/utils.py:19-34`).
18. **`create_comment`**: mesmo padrão do `create_post`, com Log `mobile/send/post_comment` (`api/views.py:1104-1219`).
19. **`favorite`**: `favor="true"` cria `MuralFavorites` (sem checar duplicidade); outro valor remove (`api/views.py:1221-1253`).
20. **`POST /api/pendencies`**: conta as `Notification` do `email` em recursos do assunto, agrupadas por data (desc). Gera Log `mobile/view/subject_pendencies` só se houver sessão (`api/views.py:1256-1303`).
21. Push de chat: só para o **primeiro** FCMDevice do usuário. Título igual ao nome do remetente, corpo com o texto truncado em 30 caracteres, e `click_action=FLUTTER_NOTIFICATION_CLICK` (`api/utils.py:24-70`).
22. Push de mural: apenas payload `data` (title "Mural", body, user_img, type "mural") para o primeiro device (`api/utils.py:73-85`).

### Fluxos/telas principais
- App mobile: token, login, register_device, lista de assuntos, participantes, chat, mural e pendências.
- Inscrição externa em assuntos (list_subjects e subscribe).

### Integrações e tarefas agendadas
- OAuth2 (django-oauth-toolkit), FCM (fcm-django/pyfcm), Channels e Swagger.
- `requests` para o próprio endpoint `/o/token/`.

### Observações para a reescrita
- **Crítico: identidade vem do corpo da requisição.** Quase todos os endpoints usam `json_data["email"]` em vez de `request.user`. Qualquer token válido permite ler chats, postar, inscrever ou registrar device em nome de outro usuário (por exemplo `api/views.py:327-329,419-428,548-553,658-668,1011-1019`).
- **Crítico:** `/api/users/login` não exige senha e é `AllowAny` (`api/views.py:152-189`).
- **Crítico:** `/api/pendencies` é uma view Django pura, sem autenticação (`api/views.py:1256`).
- `/api/logs` é um `ModelViewSet` com apenas `IsAuthenticated`, então qualquer usuário autenticado lê, altera e apaga logs de auditoria (`log/views.py:23-26`).
- `/api/usersapi` tem CRUD de usuários com permissões efetivas indefinidas por causa do typo `permissions_classes` (`users/views.py:775`).
- `favorite_messages` com `"false"` apaga os favoritos de **todos** os usuários daquelas mensagens (`api/views.py:826`).
- Em `create_post`/`create_comment`, a variável `user` é sobrescrita pelo loop, então o serializer e o log usam o último destinatário em vez do autor (`api/views.py:1063,1075,1088,1177,1192,1205`).
- `list_subjects` ordena em uma variável com typo (`subects`) e a ordenação nunca é aplicada (`api/views.py:388`).
- Em `register`, a resposta de erro passa um dict para `HttpResponse`, gerando um corpo inválido (`api/views.py:224`).
- `/api/token` tem URL `localhost:8008` hardcoded e `print(user)`.
- Textos de chat e mural vindos do mobile não são sanitizados (`"<p>" + msg_text + "</p>"`) e são renderizados nos templates, o que é XSS (`api/views.py:698`).
- `api/utils.py:48,55` usa `str.join` de forma incorreta: o título e o sufixo "[Photo]" ficam embaralhados (código parcialmente morto: `title` só vai no payload).
- Paginação feita com loop de índices e `count()` a cada iteração, com bases diferentes entre endpoints (1-based no chat, 0-based no mural).
- Sem tratamento de `DoesNotExist`: e-mail ou slug inexistente gera 500.

---

## environment_creation

### Propósito
Importação em massa (planilha XLS/XLSX) de usuários, categorias ("cursos"), assuntos e grupos de estudo, feita pelo admin.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| (nenhum) | Formulário `ExcelImport.excelFile` FileField (aceita xls/xlsx) | Cria `User`, `Category`, `Subject`, `Tag`, `StudentsGroup` |

### Regras de negócio
1. Só `is_staff` logado (`environment_creation/views.py:24-32`). O menu aponta para `/excel/import/` (`amadeus/templates/base.html:252`).
2. Sem arquivo, redireciona de volta. O formato é decidido pela extensão do nome (`.xls` ou `.xlsx`) e a leitura vai até 15 colunas (`environment_creation/views.py:38-46`).
3. Abas obrigatórias: `Usuarios`, `Categorias`, `Assuntos` e `Grupos` (`environment_creation/views.py:48-51`).
4. A ordem de processamento é usuários, categorias, assuntos e grupos. Cada aba só é processada se tiver mais de 1 linha (`environment_creation/views.py:65-77`).
5. Linhas vazias são ignoradas. Linhas cuja coluna 0 é `"#"` (cabeçalho) também são ignoradas. Linhas curtas são completadas com `""` (`environment_creation/views.py:113-122`).
6. As referências entre abas (coordenadores, professores, estudantes, categoria do assunto, assunto do grupo) usam a **posição 1-based** da linha na lista processada da aba referenciada. Linhas com erro ocupam posição como `None`. Múltiplos valores são separados por `;` (`environment_creation/views.py:153-161,256-275,314-327,397-409`).
7. Colunas de **Usuários**: 0 = nº da linha, 1 = email, 2 = nome, 3 = sobrenome, 4 = admin ("sim"). O e-mail é validado pela regex de TLD 2-4. Se o usuário já existe, é reaproveitado **sem atualização**. Usuário novo exige nome e sobrenome, recebe a senha fixa **"amadeus"** e `is_staff` igual a coluna 4 == "sim" (`environment_creation/views.py:109-150`).
8. Colunas de **Categorias**: 1 = nome (obrigatório), 2 = descrição, 3 = visível ("sim"), 4 = coordenadores. A deduplicação é por nome sem acento e sem diferença de caixa. Se a categoria já existe, é reaproveitada sem atualizar os campos, mas os coordenadores são **adicionados** (`environment_creation/views.py:164-204`).
9. Datas do **assunto** (validadas mesmo quando o assunto já existe):
   - início da inscrição (col. 5) >= hoje;
   - fim da inscrição (col. 6) >= início da inscrição;
   - início do assunto (col. 7) **estritamente** posterior ao fim da inscrição;
   - fim do assunto (col. 8) >= início do assunto.

   Referência: `environment_creation/views.py:207-253`.
10. Colunas de **Assuntos**: 1 = nome (obrigatório), 2 = descrição breve, 3 = descrição, 4 = índice da categoria (precisa ser válido), 9 = visível, 10 = professores, 11 = estudantes, 12 = exibir avatar, 13 = tags. A deduplicação é por nome sem acento e categoria. Para assunto existente, professores, estudantes e tags são **adicionados**. Tags inexistentes são criadas (`environment_creation/views.py:278-364`).
11. Colunas de **Grupos**: 1 = nome (obrigatório), 2 = descrição, 3 = índice do assunto (precisa ser válido), 4 = participantes. Um participante só é adicionado se já for estudante do assunto. A deduplicação é por nome sem acento e assunto (`environment_creation/views.py:367-430`).
12. Ao final, sempre mostra "Environment imported successfully!" e lista os erros por aba (linha sem e-mail válido, sem nome, data inválida, categoria ou assunto inválido) (`environment_creation/views.py:79-87`, `environment_creation/templates/environment_creation/upload.html:75-115`).
13. A tela oferece um link para uma planilha-modelo no Google Sheets (`upload.html:46`).

### Fluxos/telas principais
- Upload da planilha e exibição de erros por aba.

### Integrações e tarefas agendadas
- pyexcel-xls e pyexcel-xlsx. Sem e-mail para os usuários criados e sem logs.

### Observações para a reescrita
- **Senha padrão fixa "amadeus"** para todos os usuários importados, sem obrigação de troca nem e-mail de boas-vindas (`environment_creation/views.py:134`).
- A planilha pode criar administradores (coluna 4 = "sim").
- Coluna de referência vazia (por exemplo sem coordenadores) gera `[""]`, e `int(float(""))` lança ValueError, o que dá 500 e redireciona para o login (`environment_creation/views.py:154-156,184`). O mesmo vale para professores, estudantes e participantes. Tags vazias criam uma `Tag` com nome `""`.
- Extensão diferente de xls/xlsx deixa `data` indefinido (NameError). Aba ausente gera KeyError.
- Sem transação: uma falha no meio deixa a importação parcial. A mensagem de sucesso aparece mesmo com erros.
- Em `importGroups`, a condição `if len(group) < 5` completa a linha até 14 colunas (inconsistência inócua).
- Os objetos são criados com `objects.create`, sem passar pelas validações dos formulários de categoria e assunto (slug, regras de datas do app subjects, logs, notificações).
- Referência por posição é frágil: uma linha vazia no meio desloca os índices.

---

## utils

### Propósito
Utilitário de redução de tamanho de imagem.

### Modelo de dados
Nenhum.

### Regras de negócio
1. `image_resize(path)`: enquanto o arquivo passar de 1 MB (`MAX_IMAGE_SIZE=1048576`), redimensiona para 90% da largura e da altura e salva com `quality=100` (`utils/image.py:5-19`).
2. É usado na foto de usuário (`users/forms.py:143,231,308`) e também por `mural/views.py`, `chat/views.py` e `banco_questoes/views.py`.

### Fluxos/telas principais
- Nenhuma.

### Integrações e tarefas agendadas
- Pillow.

### Observações para a reescrita
- Salvar com `quality=100` faz o laço convergir devagar (muitas iterações e recompressões). Para PNG, `quality` é ignorado.
- `Image.ANTIALIAS` está depreciado no Pillow 10 ou superior.

---

## Dependências externas usadas por estes apps
Versões de `requirement_files/requirements.txt`.

- **Django 1.11.29** (auth, admin, sessions, messages, staticfiles, postgres, i18n)
- **psycopg2-binary 2.8.6** e **dj-database-url 0.4.1** (PostgreSQL; `unaccent` usado em environment_creation)
- **django-braces 1.10.0** (`LoginRequiredMixin`, `StaffuserRequiredMixin`)
- **django-role-permissions 1.2.1** (declarado em `amadeus/roles.py`, sem uso efetivo)
- **django-session-security 2.4.0** (expiração por inatividade)
- **channels 1.0.3** e **asgiref 1.0.0** (websocket e presença; camada em memória). asgi-redis 1.0.0 está nos requisitos, mas não é usado.
- **djangorestframework 3.9.1**, **django-rest-swagger 2.1.2**, **django-filter 1.0.4**
- **django-oauth-toolkit 1.0.0** e **oauthlib 2.0.1** (OAuth2 provider, `AccessToken`, `Application`)
- **fcm-django 0.2.11** e **pyfcm 1.3.1** (push mobile)
- **requests 2.24.0** (proxy de token)
- **Pillow 6.2.2** (crop e resize de imagens)
- **django-file-resubmit 0.5.2** (`ResubmitFileWidget`, cache de upload em arquivo)
- **django-widget-tweaks 1.4.1** e **django-bootstrap-breadcrumbs 0.9.2** (templates)
- **django-summernote 0.8.6** (editor rich text)
- **django-crontab 0.7.1** e **django-cron 0.5.0** (agendamentos)
- **whitenoise 3.2.2** (estáticos)
- **django-debug-toolbar 1.11.0** e **django-channels-panel 0.0.5** (instalados em produção, toolbar desligada)
- **pyexcel-xls 0.5.8**, **pyexcel-xlsx 0.5.8** e **pyexcel-io 0.5.20** (importação em massa)
- **django-datatable-view 0.9.0** (em INSTALLED_APPS)
- SMTP externo: Gmail hardcoded em settings, ou o host configurado no MailSender.
- Google Sheets: link da planilha-modelo da importação.
