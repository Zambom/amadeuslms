# Inventário 05: Comunicação e Analytics (mural, chat, notifications, log, analytics, dashboards, reports, elastic)

Fonte: `/home/user/repos/amadeuslms` (Django 1.11). Todas as referências `arquivo:linha` são relativas à raiz do repositório. `migrations/` e `locale/` foram ignorados. O documento registra só o que está no código, incluindo bugs e comportamentos estranhos, porque a reescrita precisa decidir se preserva cada um.

Papéis usados abaixo (definidos em `amadeus/permissions.py`):
- **admin/staff**: `user.is_staff`.
- **coordenador**: usuário em `Category.coordinators`.
- **professor**: usuário em `Subject.professor`.
- **estudante**: usuário em `Subject.students`.
- `has_subject_permissions` = staff, professor do assunto ou coordenador da categoria (`amadeus/permissions.py:76-86`).
- `has_subject_view_permissions` = `has_subject_permissions` ou estudante do assunto (`amadeus/permissions.py:111-118`).
- `has_analytics_permissions` = staff ou coordenador de pelo menos uma categoria (`amadeus/permissions.py:26-33`).
- `has_resource_permissions` = `has_subject_permissions`, ou (recurso visível ou tópico repositório) e (all_students + estudante do assunto, aluno listado no recurso, ou participante de grupo do recurso) (`amadeus/permissions.py:140-155`).
- `has_category_permission(user, cat_slug)` = é estudante de algum assunto da categoria (`amadeus/permissions.py:126-131`).

---

## mural

### Propósito
Mural social com posts e comentários em três escopos: Geral (todos os usuários), Categoria e Assunto (opcionalmente ligado a um recurso). Cada post e comentário gera "visualizações pendentes" por destinatário, além de push via websocket e FCM.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Mural` (base, `KnowsChild`) `mural/models.py:42` | `action` (`comment` \| `help`, default `comment`), `post` (texto/HTML), `image` (`posts/`), `create_date`, `last_update` (auto_now), `edited` | `user` FK User (`post_user`) |
| `GeneralPost` `mural/models.py:96` | `space` IntegerField default 0 (não é FK) | herda Mural (multi-table) |
| `CategoryPost` `mural/models.py:115` | índice (`mural_ptr_id`, `space`) | `space` FK Category (`post_category`) |
| `SubjectPost` `mural/models.py:141` | índices (`mural_ptr_id`,`space`) e (`mural_ptr_id`,`resource`,`space`) | `space` FK Subject (`post_subject`); `resource` FK Resource opcional (`post_resource`) |
| `Comment` `mural/models.py:175` | `comment`, `image` (`posts/comments/`), `create_date`, `last_update`, `edited` | `post` FK Mural (`comment_post`); `user` FK User |
| `MuralVisualizations` `mural/models.py:215` | `viewed` bool, `date_viewed` (indexado); índices (`user`,`post`,`comment`) e (`user`,`viewed`) | `post` FK Mural **ou** `comment` FK Comment; `user` FK User |
| `MuralFavorites` `mural/models.py:243` | sem unicidade | `post` FK Mural; `user` FK User |

### Regras de negócio
1. Validação de post: o texto é obrigatório depois de `strip_tags` (HTML vazio é rejeitado). A imagem tem no máximo 10 MB e precisa ser JPEG, PNG ou GIF (`mural/forms.py:26-54`, `mural/models.py:26-39`). O comentário segue as mesmas regras (`mural/forms.py:115-139`).
2. Ao salvar, a imagem anexada a post ou comentário é redimensionada por `utils.image.image_resize` (ex.: `mural/views.py:215-216`, `1827-1828`).
3. **Destinatários de um post/comentário** (`getSpaceUsers`, `mural/utils.py:19-36`), sempre excluindo o autor:
   - Geral: **todos** os usuários (`mural/utils.py:20-21`).
   - Categoria: staff, coordenadores da categoria, professores de assuntos da categoria e estudantes de assuntos da categoria (`mural/utils.py:22-25`).
   - Assunto sem recurso: staff, professores do assunto, coordenadores da categoria do assunto e estudantes do assunto (`mural/utils.py:33-34`).
   - Assunto com recurso: staff, professores, coordenadores, alunos listados no recurso, participantes de grupos do recurso e estudantes do assunto quando `resource.all_students=True` (`mural/utils.py:29-32`).
4. Na **criação de post** (Geral `mural/views.py:208-258`, Categoria `582-643`, Assunto `977-1057`, Recurso `1640-1724`), o sistema faz, para cada destinatário: (a) grava `MuralVisualizations(viewed=False, post=...)` em `bulk_create`; (b) envia push FCM com `sendMuralPushNotification` (`api/utils.py:73-83`, payload `data={"title":"Mural","body":<msg>,"user_img":..., "type":"mural"}`); (c) envia uma mensagem websocket ao grupo `user-<id>` com `{"type":"mural","subtype":"post","paths":[...],"simple_notify":...,"complete":<html>,"container":...,"accordion":bool,"post_type":"general|categories|subjects"}`. Texto da mensagem: "%s has made a post in General" (Geral) ou "%s has made a post in %s" (`mural/views.py:223`, `601-604`, `1010-1013`).
5. Na **criação de comentário** (`mural/views.py:1816-1914`), os destinatários são os de `getSpaceUsers` do post. O sistema grava `MuralVisualizations(comment=...)`, envia push FCM e websocket (`subtype":"comment"`, `post_type` = subclasse, `type_slug`). Texto: "%s has commented in a post" (`mural/views.py:1857`).
6. **Edição** de post ou comentário: marca `edited=True` e envia só websocket (`subtype":"mural_update"`) aos destinatários. Não há push FCM e não há novas visualizações (`mural/views.py:292-331`, `681-723`, `1109-1170`, `1950-2038`).
7. **Exclusão**: envia websocket `subtype":"mural_delete"` aos destinatários e responde com `mural:deleted_post` ou `mural:deleted_comment` (`mural/views.py:370-397`, `762-792`, `1209-1259`, `2075-2151`).
8. **Quem pode editar ou excluir, só na interface**: staff, autor, coordenador da categoria (post de categoria) e professor do assunto ou coordenador da categoria do assunto (post de assunto) (`show_settings` `mural/templatetags/mural_filters.py:78-97`; `show_settings_comment` `99-118`). **As views de Update/Delete não verificam nada disso no servidor**. Basta estar logado e conhecer o `pk` (`mural/views.py:273`, `348`, `662`, `740`, `1076`, `1187`, `1931`, `2053`).
9. **Criação de post em Categoria ou Assunto não tem verificação de permissão no servidor**. Basta o slug da categoria ou do assunto (`mural/views.py:582-591`, `977-986`, `1640-1653`).
10. **Visibilidade de posts de assunto** (`getSubjectPosts`, `mural/utils.py:38-82`): staff vê todos. Os demais veem posts do assunto quando: são coordenadores da categoria; ou professores do assunto; ou o post não tem recurso; ou o recurso tem `all_students=True`, lista o usuário ou tem grupo com ele. A mesma regra vale para `ResourceView` (`mural/views.py:1412-1556`).
11. `SubjectView` exige `has_subject_view_permissions` (`mural/views.py:1274-1280`) e `ResourceView` exige `has_resource_permissions` (`mural/views.py:1394-1401`). Os endpoints AJAX `load_subject_posts` e `load_category_posts` **não exigem login nem permissão** (`mural/views.py:405`, `823`).
12. Posts de categoria não têm filtro de visibilidade além do `space__id` (`mural/views.py:416-450`).
13. Lista de categorias do mural (`CategoryIndex`): staff vê todas. Os demais veem categorias em que são coordenadores, professores de algum assunto ou estudantes de algum assunto, sendo que neste último caso a categoria precisa estar `visible=True` (`mural/views.py:510-531`).
14. Lista de assuntos do mural (`SubjectIndex`): staff vê todos. Os demais veem os assuntos em que são coordenadores da categoria, professores ou estudantes, sendo que neste último caso o assunto precisa estar `visible=True` (`mural/views.py:894-916`).
15. Categorias e assuntos com mensagens não vistas aparecem primeiro: `has_message` é uma subquery `select 1 ... LIMIT 1` sobre `mural_muralvisualizations`, ordenada por `has_message, name` (`mural/views.py:511-531`, `895-916`).
16. **Ordenação dos posts**: `most_recent = greatest(post.last_update, max(comment.last_update))` em ordem DESC (SQL bruto em `.extra`, ex.: `mural/views.py:94-104`, `149`; `mural/utils.py:42`).
17. Paginação: 10 posts por página (`mural/views.py:81`, `470`, `854`). Comentários: 5 por página, por `-last_update` (`mural/views.py:2193-2210`; `mural/templatetags/comments_list.py:28-30`).
18. Filtros de listagem: `favorite` mostra só posts favoritados pelo usuário; `mine` mostra só posts do autor; `showing=<ids>` exclui posts já renderizados por AJAX (`mural/views.py:87-125`, `411-454`).
19. **Marcação de "visto"**: ao abrir o mural Geral sem `page`, todas as visualizações não vistas de posts e comentários gerais do usuário são marcadas `viewed=True, date_viewed=now` (`mural/views.py:127-147`). Ao abrir o acordeão de categoria ou assunto sem `page`, o mesmo acontece para aquele espaço (`mural/views.py:458-468`, `842-852`). `SubjectView` faz o mesmo para o assunto (`mural/views.py:1298-1305`) e `ResourceView` para o recurso (`mural/views.py:1562-1570`).
20. **Contadores de não vistos** (abas): o geral é o count distinct de visualizações não vistas de post ou comentário geral (`mural/views.py:128-137`). O de categoria vem de `getUnseenCategoriesPostsCount` (`mural/utils.py:84-119`): staff conta tudo de categorias; não staff **soma 6 contagens separadas** (coordenador, estudante e professor, cada um para post e para comentário). Isso pode contar duas vezes o mesmo item quando o usuário tem mais de um papel. O de assunto vem de `getUnseenSubjectsPostsCount` (`mural/utils.py:121-145`), que soma 4 contagens (professor e estudante, post e comentário) e **ignora coordenadores**. Esse total **só é calculado para quem tem `has_analytics_permissions`** (`mural/views.py:140-141`, `549-550`, `933-934`).
21. Contador por categoria ou assunto (filtros `unviewed`/`sub_unviewed`): count de visualizações não vistas do usuário naquele espaço (`mural/templatetags/mural_filters.py:66-76`).
22. **Favoritos**: `GET ?action=favorite` cria `MuralFavorites`. Não há checagem de duplicidade, então cliques repetidos geram duplicatas. Qualquer outro valor apaga todos os favoritos do usuário naquele post (`mural/views.py:1778-1790`).
23. Formulário de post de assunto: o campo `resource` lista, para staff, todos os recursos do assunto; para os demais, só recursos com `all_students`, que listam o usuário ou cujo grupo o inclui. Há também a opção vazia (`mural/forms.py:79-94`). Na edição, se o post tem recurso e o `HTTP_REFERER` contém "resource", o formulário usado não tem o campo recurso (`mural/views.py:1096-1101`).
24. `suggest_users` (menções): busca até 5 usuários com `username`, `last_name` ou `social_name` icontains, excluindo o próprio usuário. Não exige login (`mural/views.py:2176-2190`).
25. Status online do autor (`is_online`): pega o último `Log` do usuário no **PostgreSQL**. Se a ação for diferente de `logout` e a idade for menor que `SESSION_SECURITY_EXPIRE_AFTER`, o status é "active"; se for maior, "away"; se não houver log, "" (Offline) (`mural/templatetags/mural_filters.py:128-152`).
26. **Logs gerados** (component `mural`):
    - `view` / `general` com `timestamp_start` (`mural/views.py:159-169`).
    - `view` / `subject` com `subject_*` (`1320-1333`).
    - `view` / `subject` com `subject_*` e `resource_*`, no ResourceView (`1585-1601`).
    - `view` / `category` e `view` / `subject` via AJAX open/close (`795-815`, `1353-1371`).
    - `create_post`, `edit_post`, `delete_post` com resource `general`, `category` ou `subject`. O contexto traz `post_id` e `category_id/name/slug` ou `subject_id/name/slug`, mais `resource_id/name/slug` quando houver.
    - `create_comment`, `edit_comment`, `delete_comment`, cujo resource vem da subclasse do post (`mural/views.py:1884-1905`, `2001-2028`, `2114-2141`).
    - Nas views, o `log_id` vai para `session["log_id"]` e o `TimeSpentMiddleware` fecha o tempo depois.
27. `render_comment` sempre devolve a mensagem "edited", porque `msg` é sobrescrito com `""` antes do `if` (bug, `mural/views.py:2160-2165`).

### Fluxos/telas principais
- `/mural/` Geral (`GeneralIndex`), `/mural/categories/` acordeão por categoria, `/mural/subjects/` acordeão por assunto, `/mural/subject/<slug>/` mural do assunto, `/mural/resource/<slug>/` mural do recurso (`mural/urls.py`).
- Criação, edição e exclusão em modal AJAX. O retorno é o HTML do post via `render_post` (`mural/views.py:1751-1771`).
- Comentários carregados sob demanda (`load_comments`). Há favoritar e filtros "Favoritos"/"Meus".

### Integrações, tempo real e tarefas agendadas
- **Django Channels 1.x**: `amadeus/routing.py` liga `websocket.connect` a `mural.consumers.ws_add`, que adiciona o socket ao grupo `user-<id>` (`mural/consumers.py:19-23`), e `websocket.receive` a `ws_message`, que faz eco (`mural/consumers.py:26-30`). Esse canal único por usuário também é usado por chat.
- **FCM** via `fcm_django` (`api/utils.py:73-83`). O envio vai só para o primeiro `FCMDevice` do usuário.
- Sem cron.

### Observações para a reescrita
- Implementar autorização no servidor para criar, editar e excluir posts e comentários. Hoje ela só existe no template.
- `MuralVisualizations` cresce N linhas por post (N = destinatários, no Geral = todos os usuários). Vale considerar o modelo "last_seen por espaço" ou um fan-out assíncrono. Hoje push e websocket rodam em loop síncrono dentro do request.
- Adicionar unicidade (`user`, `post`) em favoritos.
- O cálculo de não vistos tem contagem dupla e ignora coordenadores no total de assuntos. Decidir a regra correta.

---

## chat

### Propósito
Mensagens diretas 1:1 entre usuários. Cada mensagem pode carregar um contexto de assunto. O app inclui favoritos, contagem de não lidas, push e canal de suporte.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Conversation` `chat/models.py:53` | não tem unicidade do par | `user_one` FK User (iniciador), `user_two` FK User |
| `TalkMessages` `chat/models.py:62` | `text`, `image` (`chat/<epoch>_<nome>`), `create_date` | `talk` FK Conversation; `user` FK User (autor); `subject` FK Subject (opcional, espaço de origem) |
| `ChatVisualizations` `chat/models.py:97` | `viewed`, `date_viewed` (indexado); índice (`message`,`user`) | `message` FK TalkMessages; `user` FK User (destinatário) |
| `ChatFavorites` `chat/models.py:116` | sem unicidade | `message` FK, `user` FK |

### Regras de negócio
1. Validação: o texto é obrigatório após `strip_tags`; a imagem tem até 10 MB e precisa ser JPG, PNG ou GIF. O nome do arquivo recebe o prefixo do timestamp (`chat/forms.py`, `chat/models.py:36-50`).
2. Lista geral de conversas: conversas em que o usuário é `user_one` ou `user_two`, ordenadas pela data da última mensagem DESC, 10 por página (`chat/views.py:65-78`).
3. Conversas no contexto de um assunto: exige `has_subject_view_permissions` (`chat/views.py:252-258`). Lista as conversas do usuário cujo outro participante é staff, estudante, professor do assunto ou coordenador da categoria (`chat/views.py:265-293`).
4. Participantes gerais: **qualquer usuário do sistema**, com busca icontains em `username`, `last_name`, `social_name` e `email`, ordenados por `social_name, username`, excluindo o próprio usuário (`chat/views.py:117-133`). Na prática, qualquer usuário pode mandar mensagem a qualquer outro.
5. Participantes do assunto: staff, estudantes, professores e coordenadores da categoria, com a mesma busca (`chat/views.py:180-205`).
6. Abrir uma conversa (`GetTalk`): localiza a conversa pelo e-mail do outro participante, mostra 20 mensagens por página por `-create_date` e **marca como vistas** todas as `ChatVisualizations` não vistas do usuário naquela conversa (`chat/views.py:375-398`).
7. Enviar mensagem (`SendMessage`):
   - Se `talk_id == -1`, cria uma nova `Conversation(user_one=remetente, user_two=destinatário)`.
   - Senão, busca a conversa por id **sem verificar se o remetente participa dela** (`chat/views.py:473-478`).
   - Se `space_type == "subject"`, grava `message.subject` (`chat/views.py:482-484`).
   - Cria **uma** `ChatVisualizations` para o destinatário (`chat/views.py:519`).
   - Envia websocket a `user-<destinatário>` com `{"type":"chat","subtype":space_type,"space":...,"notify_title":autor,"simple_notify":texto[:30]...,"view_url":...,"complete":<html>,"container":"chat-<autor_id>","last_date":...}` (`chat/views.py:497-515`).
   - Envia push FCM `sendChatPushNotification` (`chat/views.py:517`; `api/utils.py:24-70`): title = nome do autor, body = texto sem tags truncado em 30 caracteres, mais " [Photo]" se houver imagem. Em `data` vão a mensagem serializada, `type:"chat"` e `click_action:"FLUTTER_NOTIFICATION_CLICK"`.
8. O remetente **não** recebe registro de visualização. Não lidas = `ChatVisualizations(user=eu, viewed=False)`.
9. `message_viewed` marca uma mensagem como vista para o usuário corrente e não exige login (`chat/views.py:620-625`).
10. `load_messages` aceita os filtros `favorite`, `mine` e `showing` e pagina 20 mensagens. **Não verifica se o usuário participa da conversa** (`chat/views.py:628-688`).
11. Favoritos funcionam como no mural: `action=favorite` cria (sem unicidade) e o resto apaga (`chat/views.py:605-617`).
12. **Suporte** (`SendSupportMessage`, `chat/views.py:692-774`): o destinatário é o primeiro usuário com `is_support=True` (`users/models.py:84`). A conversa é encontrada ou criada. O texto recebe o prefixo `"## Support request<br /><br />"`. São enviados websocket, push e visualização para o suporte. A resposta é "Your message was sent to our team of support e sould be responded within 48 hours.". Se não existir usuário de suporte, ocorre erro (`support.id` sobre `None`).
13. Contadores: não lidas por conversa = count de `ChatVisualizations(message__talk=conversa, user=eu, viewed=False)` (`chat/templatetags/chat_tags.py:72-78`). Não lidas por assunto = mesmas condições com `message__subject=assunto`, desde que o usuário seja staff, estudante, professor ou coordenador (`chat/templatetags/chat_tags.py:105-121`).
14. Status online: mesma regra do mural, baseada no último `Log` no PostgreSQL. Aqui só existem "Online" e "Offline" (`chat/templatetags/chat_tags.py:27-51`).
15. **Logs** (component `chat`):
    - `view` com resource `general`, `general_participants` (contexto `search_by`), `subject_participants`, `subject`, `profile` (`user_id/name/email`) ou `talk` (`talk_id`, `user_*`).
    - `send` / `message` com `talk_id`, `user_*` e `subject_*` (`chat/views.py:539-560`). O log é criado em `get_success_url`.
    - O suporte loga `support` / `send` / `message` (`chat/views.py:692-695`, `760-766`).
16. O perfil do participante (`ParticipantProfile`) é acessível por e-mail para qualquer usuário logado (`chat/views.py:324-357`).

### Fluxos/telas principais
- `/chat/` lista de conversas; `/chat/participants/`; `/chat/subject/<slug>/`; `/chat/subject/participants/<id>/`.
- `/chat/talk/<email>/` abre o modal de conversa. O envio vai para `send_message/<email>/<talk_id>/<space>/<space_type>/`, que redireciona para `render_message`.
- `/chat/support/` abre o modal de suporte.

### Integrações, tempo real e tarefas agendadas
- Websocket pelo mesmo grupo `user-<id>` do mural (o consumer está em `mural/consumers.py`).
- FCM (`api/utils.py:24-70`).
- O app `api/` (fora deste escopo) expõe `ChatViewset` e usa `chat/serializers.py`.

### Observações para a reescrita
- Garantir que remetente e leitor sejam participantes da conversa e impor unicidade do par de usuários na conversa.
- Definir política de quem pode falar com quem. Hoje é qualquer um com qualquer um.
- Configurar o usuário de suporte de forma explícita e tratar o caso de ele não existir.

---

## notifications

### Propósito
"Pendências": notificações diárias para alunos sobre tarefas (`pendencies.Pendencies`) ainda não realizadas, com níveis de severidade, meta definida pelo aluno, histórico e push diário.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Notification` `notifications/models.py:20` | `level` (1="Type 1-A", 2="Type 1-B", 3="Type 2", 4="Type 3"), `meta` (DateTime da meta do aluno), `viewed`, `creation_date` (Date, auto_now_add, indexado); índice `common_filter_idx` (`user`,`task`,`creation_date`) | `task` FK `pendencies.Pendencies`; `user` FK User |

### Regras de negócio
1. **Geração (cron)** em `set_notifications` (`notifications/utils.py:47-93`). Seleciona as pendências com `begin_date <= hoje` e `resource.visible`, e que atendem a pelo menos uma destas condições: `end_date >= hoje`; `limit_date` não nula e `>= hoje`; `limit_date` nula (`notifications/utils.py:48`). Pela última condição, **pendências sem `limit_date` continuam gerando notificações para sempre**, mesmo depois de `end_date`.
2. Alvos de cada pendência (`get_resource_users`, `notifications/utils.py:29-33`): se `resource.all_students`, todos os estudantes do assunto; senão, alunos listados no recurso e participantes de grupos do recurso.
3. Para cada usuário (`notifications/utils.py:58-74`):
   - Se já existe notificação dessa pendência criada **hoje**, pula.
   - Se a última notificação tem `meta` e `creation_date < hoje < meta.date()`, pula. A meta do aluno silencia as notificações até a data dela.
   - Se a última notificação tinha `meta`, a nova herda essa `meta` e começa no nível 2 (1-B). Caso contrário, começa no nível 1 (1-A).
4. Só notifica quem **não** tem `PendencyDone` daquela pendência. O nível passa a 3 se `now > end_date` e a 4 se `now > limit_date`; o nível 4 prevalece (`notifications/utils.py:76-91`).
5. **Push diário** (`notificate`, `notifications/utils.py:35-45`): para cada usuário com notificações não vistas criadas hoje, envia ao primeiro `FCMDevice` ativo `data={"body": <quantidade>, "type": "pendency"}`.
6. **Agendamento**: `CRON_CLASSES = ["notifications.cron.Notify", ...]` roda a cada 1440 min (`notifications/cron.py:21-36`), e `CRONJOBS` tem `("30 5 * * *", "notifications.cron.notification_cron")` (`amadeus/settings.py:206-210`). As duas rotinas chamam `set_notifications()` e gravam o Log `component="notifications", action="cron", resource="notifications"` atribuído ao **primeiro usuário staff** (`notifications/cron.py:27-47`). O `docker-entrypoint.sh:9` executa `crontab add`.
7. A data da "última atualização" exibida nas telas é o `datetime` do Log mais recente com `action="cron", component="notifications"` (`notifications/views.py:118-123`, `293-298`).
8. Tela geral de pendências (`IndexView`): mostra as notificações **de hoje** do usuário agrupadas por assunto, com `Count`. Opcionalmente filtra pela categoria do slug, mas só se o usuário for estudante de algum assunto daquela categoria (`notifications/views.py:269-286`).
9. Tela do assunto (`SubjectNotifications`): exige `has_subject_view_permissions`. Professores, coordenadores e staff escolhem um estudante (por padrão o primeiro por `social_name, username`) e veem as notificações **de hoje** dele. O estudante vê as próprias, que são **marcadas como vistas** ao abrir. A ordenação é `task__limit_date, task__end_date` (`notifications/views.py:57-100`).
10. Histórico (`SubjectHistory` e `AjaxHistory`): mostra todas as notificações do usuário (ou do estudante selecionado, para professores) no assunto. As colunas ordenáveis vêm de `get_order_by`: `creation_date`, `resource`, `task`, `final_date` (limit e end), `notification` (level), `aware` (viewed) e `obs` (meta) (`notifications/utils.py:95-133`). A busca cobre nome do recurso e ação icontains, `level` (se o termo for dígito) e datas (creation, limit, end ou meta) quando o termo é uma data no formato local (`notifications/views.py:163-203`, `344-371`).
11. `AjaxNotifications` marca como vistas as notificações de hoje do usuário no assunto (`notifications/views.py:317-324`).
12. **Definir meta** (`set_goal`): POST AJAX com `meta` e `id`. A meta precisa ser `>= agora` e `<= subject.end_date`. Não há verificação de que a notificação pertence ao usuário (`notifications/views.py:387-427`). Gera o log `pendencies/set_goal/pendencies` com `notification_id`. A mensagem muda conforme o nível ("new goal" quando o nível é 2).
13. Severidade na interface: níveis 1 e 2 usam `alert-low`, nível 3 `alert-medium` e nível 4 `alert-danger`. Mensagens: 1 e 2 "You still did not realize this task", 3 "This task is late", 4 "You miss this task", com variantes na terceira pessoa para professores (`notifications/templatetags/notification_filters.py:24-56`).
14. **Percentual de conclusão** na tela: `done_percent = 100 - (notificados_hoje * 100 / total_alvos)` (`notifications/templatetags/notification_filters.py:68-76`). Dá divisão por zero se não houver alvos.
15. Observação: no nível 1 com meta aparece "Goal defined...". No nível 2, se a meta já passou aparece "Goal defined", senão "New goal defined" (`notifications/templatetags/notification_filters.py:161-174`).
16. Logs: `pendencies/view/pendencies` (com `view_page`), `pendencies/view_history/pendencies` (com `history_page` e `searched`) e as versões AJAX open/close (`notifications/views.py:125-133`, `248-257`, `429-471`).

### Fluxos/telas principais
- `/notifications/` resumo por assunto, `/notifications/category/<slug>/`, `/notifications/<slug>/`, `/notifications/<slug>/history/`, `/notifications/set_goal/` e as rotas AJAX (`notifications/urls.py`).

### Integrações, tempo real e tarefas agendadas
- `django_cron` e `django_crontab` diários (05:30). FCM. A conclusão de pendências (`PendencyDone`) é gravada como efeito colateral do log, ver app `log`.

### Observações para a reescrita
- Separar "pendência devida" (que pode ser calculada) do "histórico de notificação" (que é persistido). A cada dia é gravada uma linha por aluno e por pendência aberta.
- Corrigir o filtro de pendências sem `limit_date`, a divisão por zero e a falta de verificação de dono em `set_goal`.
- Hoje as duas configurações de cron podem rodar em duplicidade (django_cron e django_crontab).

---

## log

### Propósito
Trilha de auditoria e telemetria de uso: cada ação relevante grava um `Log` no PostgreSQL, que um signal **espelha no Elasticsearch**. O log também mede tempo de permanência (start/end) e serve de gatilho para marcar pendências como cumpridas.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Log` `log/models.py:20` | `component` Text, `action` Text, `resource` Text, `context` JSONB, `user` Char(100) (str do usuário), `user_id` Integer (não é FK), `user_email`, `datetime` (auto_now_add). Índices: (`component`,`action`,`resource`,`user_id`), (`user_id`,`datetime`), (`user_id`) (`log/models.py:34-38`) | sem FK |
| `LogIndex` (ES DocType) `log/search.py:33-43` | índice `log-index`: `component`/`action`/`resource`/`user` Text, `user_id` Long, `datetime` Date, `context` Object | espelho de `Log` |

### Regras de negócio
1. **Indexação síncrona no Elastic**: `post_save` de `Log` chama `instance.indexing()` (`log/signals.py:6-8`), que faz `LogIndex(meta={'id': log.id}, ...).save()` (`log/models.py:43-51`). Isso acontece em **toda** gravação, inclusive em updates como o fechamento de `timestamp_end`, sem try/except. Se o contexto for `''`, vira `{}`.
2. `LogMixin.createLog` (`log/mixins.py:28-53`): só registra usuários autenticados. Os atributos de classe `log_component`, `log_action`, `log_resource` e `log_context` **prevalecem** sobre os argumentos. Grava `user=str(actor)`, `user_id` e `user_email`.
3. `log_decorator(component, action, resource)` (`log/decorators.py:23-89`): registra **depois** da view. Captura o usuário antes da execução (para não perder o logout) ou depois (para pegar o login), e lê o contexto em `request.log_context`.
4. `log_decorator_ajax` (`log/decorators.py:91-144`):
   - `?action=open`: cria um Log vazio, executa a view e atualiza `Log.objects.latest('id')` com `request.log_context`. Isso é sujeito a condição de corrida entre requisições.
   - `?action=close&log_id=X`: grava `context.timestamp_end=<epoch>`.
   - Qualquer outro `action` faz `response` ficar indefinido (UnboundLocalError).
5. **Tempo de permanência** (`TimeSpentMiddleware`, `log/middleware.py:21-62`): em toda requisição que não seja admin, AJAX ou `/uploads/`, (a) fecha o Log de `session['log_id']` gravando `timestamp_end` e (b) fecha **todos** os logs do usuário com `context.timestamp_end == '-1'`. Os campos `timestamp_start` e `timestamp_end` são strings com epoch em segundos.
6. **Conclusão automática de pendências** (`log/mixins.py:55-81`; cópia em `log/decorators.py:57-83`). Quando `component == 'resources'` e o ator não é staff:
   - Pega `context['<resource>_id']`.
   - Busca a última `Pendencies(action=log.action, resource_id=..., resource.visible)` e faz `.get()`.
   - Se o ator está em `resource.students`, ou se o recurso é `all_students` e o ator é estudante do assunto, e ainda não existe `PendencyDone`, cria `PendencyDone(done_date=now)`.
   - `late=False` se não há `begin_date` ou `end_date`, se ainda não começou ou se está dentro de [begin, end]. `late=True` se está depois de `end_date` (até `limit_date`, quando existe).
   - A condição externa `(not end_date or ...) or ... or (not end_date or ...)` é quase sempre verdadeira.
   - **Participantes de grupo não são considerados aqui**, mas são em `get_resource_users`.
7. Bug: em `log_decorator` o código usa a variável `actor`, que não existe (`log/decorators.py:67-72`). Isso gera NameError sempre que um não staff aciona uma view `resources` decorada que tenha pendência correspondente (questionary `answer`, ytvideo `finish`/`watch`, webconference `participate`, h5p `start`/`finish`, bulletin `access_difficulties_modal`).
8. `Pendencies...order_by('-id')` seguido de `.get()` lança `MultipleObjectsReturned` se houver mais de uma pendência com a mesma ação para o mesmo recurso (`log/mixins.py:59-62`).
9. API REST `LogViewSet` (`log/views.py:23-26`, registrada em `api/urls.py:31` como `logs`): `ModelViewSet` com `IsAuthenticated`. **Qualquer usuário autenticado pode listar, criar, alterar e apagar logs.**
10. `bulk_indexing()` (`log/search.py:46-56`) reindexa os logs dos últimos 7 dias (−3 h) no ES local (`Elasticsearch()` padrão). **Nenhum código chama essa função.**
11. Taxonomia observada de `component/action/resource` (via `log_decorator*`):
    - `user/access/system` e `user/logout/system` (login e logout).
    - `subject/view/subject` (AJAX) e `subject/access/...` (`subjects/views.py:147`, `639`).
    - `category/view/category`, `topic/view/topic`.
    - `resources/<view|access|watch|finish|answer|participate|participating|start|create|...>/<tipo>`.
    - `mural/*`, `chat/*`, `support/send/message`, `pendencies/*`, `mobile/view/subject_pendencies`, `contrast/click/contrast`.
    - `General_Dashboard`, `Category_Dashboard`, `Manager Dashboard` e `subject/view/analytics`.
    - `notifications/cron/notifications`.
    - As chaves de contexto seguem o padrão `<entidade>_id/_name/_slug` (`subject_*`, `category_*`, `topic_*`, `<subclasse_recurso>_*`).

### Fluxos/telas principais
- Não há tela própria. Os logs são exibidos nos dashboards (datatable) e consumidos por analytics, dashboards e reports.

### Integrações, tempo real e tarefas agendadas
- Elasticsearch 7.9.1 (`docker-compose.yml:57-58`, `docker-compose.prod.yml:67-68`) com `elasticsearch==7.0.4` e `elasticsearch-dsl==7.0.0` (`requirement_files/requirements.txt:42-43`).
- A conexão ES é criada **no import** de `log/search.py` a partir de `ElasticSearchSettings.objects.get()`. Se houver 0 ou mais de 1 linha, `conn=""` (`log/search.py:23-31`).

### Observações para a reescrita
- Tornar o log append-only. Hoje ele é mutado para fechar o tempo, e isso reindexa no ES. O ideal é guardar `ended_at` em coluna própria ou em um evento separado.
- Promover chaves do JSON para colunas tipadas: `subject_id`, `category_id`, `topic_id`, `resource_id`, `resource_type`. Também `user_id` como FK, e talvez `role` no momento do evento.
- Tirar a conclusão de pendências do caminho do log. Deve ser uma regra de domínio explícita, que inclua grupos.
- Restringir a API de logs.

---

## analytics

### Propósito
Endpoints JSON antigos de estatística geral (tags, assuntos e categorias mais acessados, atividade diária). O app não tem modelos e **só é referenciado por um JS desativado** (`amadeus/static/js/charts/home.js_`, com sufixo `_`), então na prática é código morto.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| (nenhum) `analytics/models.py` vazio | n/a | n/a |

### Regras de negócio
1. **Nenhum endpoint exige login ou permissão**. São funções simples, sem decorators (`analytics/views.py`).
2. `most_used_tags`: para cada Tag, `valor = nº de Subjects com a tag + nº de Resources com a tag`. Retorna o top 50 em ordem decrescente (`analytics/views.py:36-62`).
3. `most_active_users_in_a_month` (`?month=<nome traduzido>&year=`): para cada dia do mês, `count(Log)` com `datetime__date = dia`, filtrado opcionalmente por `context @> {"category_id": X}` (`analytics/views.py:65-99`).
4. `most_accessed_subjects` e `most_accessed_categories`: contam os `Log` com `resource='subject'` (ou `'category'`) agrupados por `context['<resource>_id']`, rotulados com `<resource>_name`, e retornam o top 5. A agregação é feita em Python sobre **todos** os logs, e dá KeyError se faltar a chave no contexto (`analytics/views.py:123-153`).
5. `most_accessed_resource_kind`: apesar do nome, conta **quantos recursos existem** de cada subclasse, não acessos, e retorna o top 5. O mapeamento de nomes não cobre `questionary`, `bulletin` e outros, o que dá KeyError (`analytics/views.py:155-186`).
6. `most_active_users`: top 50 `user_id` por `count(Log)` (`analytics/views.py:188-195`).
7. `get_days_of_the_week_log` (`?date=mm/dd/YYYY`): `count(Log)` em cada um dos 7 dias a partir da data (`analytics/views.py:197-218`).
8. `category_tags`: top 15 tags de uma categoria, contando Subjects e Resources (`analytics/views.py:220-248`).
9. `get_amount_of_comments`: as datas estão fixas no código (20/10/2018 a 20/01/2019). O count usa `Comment.create_date == dia`, que é datetime comparado com meia-noite, então quase sempre dá 0. O ramo de categoria sempre retorna 0 (`analytics/views.py:250-270`).

### Fluxos/telas principais
- Só endpoints: `/analytics/most_used_tags/`, `most_accessed_subjects/`, `most_accessed_categories/`, `most_accessed_resources/`, `most_active_users/`, `amount_active_users_per_day/`, `get_days_of_the_week_log/`, `get_category_tags/`, `get_comments_count/` (`analytics/urls.py`).

### Integrações, tempo real e tarefas agendadas
- Nenhuma. Usa só PostgreSQL e não usa Elastic.

### Observações para a reescrita
- Candidato a descarte. Se alguma métrica for mantida, implementar com `GROUP BY` em SQL e autenticação.

---

## dashboards

### Propósito
Painéis de "Analytics": (a) painel do **estudante** por assunto (Gantt de tarefas, nuvem de tags, 5 indicadores com percentis e avatar falado); (b) painel do **professor** por assunto (recursos mais acessados, alunos mais ativos, heatmap, nuvem); (c) painel **gerencial** geral (staff) e por categoria (coordenador), com heatmap, bolhas de usuários, gráfico de logs, usuários ativos, tabela de acessos, exportação XLS e datatable de logs. A maior parte dos números vem do **Elasticsearch**.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| (sem modelos próprios) | lê `Log` (PG e ES), `Pendencies`, `PendencyDone`, `Subject`, `Resource`, `Tag`, `Category`, `User` | n/a |
| Arquivos gerados | `BASE_DIR/dashboards/sheets/xls/dashboard_reports.xls` (`dashboards/utils.py:1559-1569`); MP3 do avatar via gTTS (`dashboards/avatar.py:16-33`) | n/a |

### Regras de negócio

**Acesso e telas**
1. `GeneralView` (`/dashboards/analytics/`) é só para staff. Os demais são redirecionados para `view_categories` (`dashboards/views.py:109-114`).
2. `GeneralManager` (`/dashboards/general/`) é só para staff, com janela padrão de **7 dias** (`dashboards/views.py:585-599`).
3. `CategoryView` (`/dashboards/categories/`) exige `has_analytics_permissions`. Staff vê todas as categorias; o coordenador vê as suas. A categoria selecionada é a primeira por nome. Janela de 7 dias (`dashboards/views.py:182-257`).
4. `SubjectView`, o painel do estudante (`/dashboards/subjects/<slug>/[<email>]`), exige `has_subject_view_permissions`. Se o usuário tem `has_subject_permissions`, pode escolher o aluno (POST `selected_student`, e-mail na URL, ou por padrão o primeiro estudante; a lista é ordenada por `username`). Senão vê só os próprios dados. POST sem `has_subject_permissions` retorna 403 (`dashboards/views.py:330-448`).
5. `SubjectTeacher` (`/dashboards/subjects/teacher/<slug>/`) exige `has_subject_permissions`, com janela padrão de **30 dias** (`dashboards/views.py:529-570`).
6. **Os endpoints JSON e XLS não têm verificação de login nem de permissão**: `tag_accessess`, `tag_accessess_period`, `other_metrics`, `cloudy_data`, `cloudy_data_period`, `resources_accesses_general`, `most_active_users`, `heatmap_graph`, `general_heatmap_graph`, `most_active_users_general`, `general_logs_chart`, `get_general_active_users`, `get_general_accordion_data`, `get_xls_users_data` e `load_log_data` (`dashboards/views.py:292-302`, `451-831`). Qualquer pessoa que conheça a URL e um e-mail obtém os dados de qualquer aluno ou categoria.
7. Datatable de logs geral (`LogDatatableView`) é só para staff. Mostra `Log` do PG entre `data_ini` e `data_end` (padrão: últimos 7 dias, pela data local), ordenado por `-datetime` (`dashboards/views.py:960-982`). A versão por categoria (`CategoryLogDatatableView`) exige `has_analytics_permissions` e filtra `context__category_id=<category>`. O parâmetro `category` vindo do GET **não é validado** contra as categorias do coordenador (`dashboards/views.py:1162-1189`).
8. Buscas do datatable: Ação é a busca pelo rótulo traduzido, que vira `action IN (...)` (`dashboards/views.py:837-880`). Área faz o mesmo sobre `resource` (`882-924`). Usuário usa `user icontains` (`833-835`). Assunto usa `context.subject_name = termo` (`926-928`). Recurso faz OR de `context @> {"<tipo>_name": termo}` (`930-950`). A coluna "Área" usa o `component` quando o resource é `general`, `category`, `subject` ou `message`, e `mobile` é rotulado como Chat (`dashboards/views.py:1074-1116`).
9. Logs dos painéis:
    - `General_Dashboard/view/General_Dashboard`, `Category_Dashboard/view/Category_Dashboard`, `Manager Dashboard/view/Manager Dashboard`.
    - `subject/view/analytics`, com `category_*`, `subject_*` e `student` (`dashboards/views.py:104-106`, `177-179`, `325-327`, `353-379`, `580-582`).
    - Apesar do nome, `LogView` não está roteada.

**Painel do estudante (por assunto)**
10. **Gantt de tarefas** (`get_pend_graph`, `dashboards/utils.py:69-124`). Considera as pendências do assunto com `begin_date >= subject.init_date` e recurso visível. Cada item traz start (begin), end (end_date), delay (limit_date ou "infinity"), ação e nome do recurso.
    - `percent = done_percent/100` se já começou, senão 0.
    - `done_percent = |PendencyDone ∩ alvos| * 100 / |alvos|`, com alvos de `get_resource_users` (`dashboards/utils.py:53-66`).
    - `done` e `doneLate` vêm do `PendencyDone.late` do aluno selecionado, se ele for alvo.
11. **Nuvem de tags** (`cloudy_data` → `getAccessedTags`, `dashboards/utils.py:127-171`). Para cada tag não vazia dos recursos do assunto:
    - `qtd_access` = total de hits ES de `count_logs(recursos_da_tag)`: últimos 7 dias, `component=resources`, `action ∈ {access, view}`, `context.<subclasse>_id` ∈ ids dos recursos da tag.
    - `qtd_my_access` = o mesmo filtrado pelo `user_id` do aluno.
    - O detalhe da tag (`getTagAccessess`, `dashboards/utils.py:227-253`) mostra os mesmos dois números por recurso (`resource_accessess`).
12. **Outros indicadores** (`other_metrics` → `getOtherIndicators`, `dashboards/utils.py:289-573`). São 5 itens na ordem `access_enviromment`, `distincts_days`, `access_resource`, `distincts_resource`, `tasks_on_time` (rótulos em `dashboards/templatetags/analytics_tag.py`). Cada item devolve `percentil_1..4`, `max_access` e `my_access`.
    - **Fórmula dos percentis (I1, I2, I3, I5)**: monta a lista de valores dos estudantes do assunto (excluindo o usuário) e acrescenta o valor do usuário. `my = último`. Remove duplicados (`dict.fromkeys`) e ordena. Seja `n` = nº de valores **distintos**.
      - Se `n > 5`: `p1=v[floor(n*0.25)]`, `p2=v[floor(n*0.5)]`, `p3=v[floor(n*0.75)]`, `p4=v[floor(n*0.9)]`.
      - Senão: `p1=v[-5]` se n==5, senão 0; `p2=v[-4]` se n>3; `p3=v[-3]` se n>2; `p4=v[-2]` se n>1.
      - `max=v[-1]` (`dashboards/utils.py:312-334`).
      - Os percentis são calculados sobre valores distintos, não sobre a população.
    - **I1 Acesso ao ambiente da disciplina**: `count_access_subject` (ES). Últimos 7 dias; `(component=subject E resource=subject) OU component=resources`; `context.subject_id=S`; `user_id=U`; `action ∈ {access, view}`. Valor = total de hits (`log/search.py:249-275`).
    - **I2 Dias distintos de acesso**: `count_diff_days` (ES). Últimos 7 dias; `resource=subject`; `context.subject_id=S`; `user_id=U`; `action ∈ {access, view}`. Faz agregação `date_histogram` diária em `datetime`, e o valor é o **nº de buckets** (`log/search.py:278-294`; `dashboards/utils.py:359-364`). Atenção: no ES o `date_histogram` devolve por padrão também os buckets vazios entre o primeiro e o último dia (`min_doc_count` padrão 0) e não tem `time_zone` (usa UTC). Por isso o número tende a ser o **span de dias**, não a contagem de dias distintos.
    - **I3 Acesso a recursos**: `count_access_resources` (ES). Últimos 7 dias; `component=resources`; `context.subject_id=S`; `user_id=U`; **qualquer ação** (`log/search.py:297-310`).
    - **I4 Recursos distintos acessados**: calculado no **PostgreSQL**. `Log` com `datetime__date >= hoje-6` e `<= hoje`, `component='resources'`, `action='view'` e `context @> {"subject_id": S}`. Para cada estudante conta os `context['<resource>_id']` distintos (`my_goals` é tratado como `goals`). Aqui a lista **não** é deduplicada e inclui todos os estudantes (`dashboards/utils.py:444-509`).
    - **I5 Tarefas feitas no prazo**: pendências do assunto com recurso visível, `begin_date < hoje` e `end_date >= hoje-6`. Valor = count de `PendencyDone(late=False)` do aluno nessas pendências. Usa percentis deduplicados (`dashboards/utils.py:511-571`).
13. **Avatar** (`subject.display_avatar`): gera MP3 com gTTS ("Olá, <nome>"). Se não há Log `subject/view/analytics` do aluno desde `subject.init_date`, soma a introdução. Senão, informa os dias desde o último acesso (`dashboards/avatar.py:36-79`). Dicas de Gantt vêm de `ganntTips`. As dicas de indicadores e nuvem estão comentadas (`dashboards/views.py:476-477`, `490-491`).

**Painel do professor (por assunto)**
14. **Recursos mais acessados** (`resources_chart` → `accessResourceCount`, `dashboards/utils.py:576-600`). Para cada recurso do assunto, total de hits de `resource_accessess_period`: `component=resources`, `action ∈ {access, view}`, `context.<subclasse>_id=R`, no período (padrão `now-30d`..`now`). Ordenado DESC.
15. **Alunos mais ativos (bolhas)** (`bubble_chart` → `studentsAccess`, `dashboards/utils.py:603-644`). Por estudante, total de hits de `count_access_subject_period`: período, `context.subject_id=S`, `user_id=U`, **qualquer component e qualquer action**. Ordenado DESC.
16. **Heatmap do assunto** (`heatmap_chart` → `monthly_users_activity`, `dashboards/utils.py:699-770`). Período padrão de 30 dias. Para cada dia roda `count_daily_access`: dia inteiro em −03:00; `(subject/subject OU resources)`; `context.subject_id=S`; `user_id ∈ estudantes`; `action ∈ {access, view}`. Recupera até 10.000 documentos. Gera uma célula por par (dia, usuário) com `value=1` e a hora do primeiro documento visto. Dias sem dados recebem uma célula com zero. Aqui `datetime` **não** é convertido para o horário local (no geral é).
17. **Nuvem de tags por período** (`cloudy_data_period` → `getAccessedTagsPeriod`): igual à regra 11 com o intervalo informado (padrão `now-30d`).

**Painel gerencial (geral = categoria 0, ou por categoria)**
18. **Universo de usuários**: usuários que são estudante, professor ou coordenador. Com uma categoria, restringe a estudantes ou professores de assuntos daquela categoria e a coordenadores dela (`dashboards/utils.py:776-793`, `941-958`, `1041-1060`).
19. **Heatmap geral** (`general_heatmap_chart` → `general_monthly_users_activity`, `dashboards/utils.py:773-925`). Para cada dia roda `count_general_daily_access`: dia inteiro em −03:00, `user_id ∈ universo`, `collapse` por `user_id` (um documento por usuário, o mais recente). Classificação: estudante que não é professor → `teacher=0`; professor → `teacher=1`; senão coordenador → `teacher=2`. Dias vazios recebem zero para os tipos 0 e 1.
20. **Usuários mais ativos (bolhas)** (`general_bubble_chart` → `generalUsersAccess`, `dashboards/utils.py:938-1004`).
    - `count` = total de hits de `count_user_interactions`: todos os logs do usuário no período.
    - Papel: coordenador → `teacher=1`, professor → `0`, senão `2`. **Essa codificação é diferente da do heatmap.**
    - `status` = Online se o último log do usuário (`user_last_interaction`, ES) não é `logout` e é mais recente que `SESSION_SECURITY_EXPIRE_AFTER` (`dashboards/utils.py:1007-1035`).
    - Ordenado DESC.
21. **Gráfico de logs por dia** (`general_logs_chart` → `general_logs`, `dashboards/utils.py:1038-1098`). Para cada dia, total de hits de `count_logs_in_day`: dia inteiro, `user_id ∈ universo`. Retorna `[["dd/mm/YYYY", n], ...]`, além de `min`, `max` e `total` (soma).
22. **Usuários ativos (barras)** (`general_bar_chart` → `active_users_qty`, `dashboards/utils.py:1101-1162`).
    - `total_students` = estudantes distintos (da categoria). `total_teachers` = professores distintos.
    - `active_*` = quantos têm pelo menos 1 log no período (`user_last_interaction_in_period`).
    - Bug de índice: se houver exatamente 1 estudante, `lastIndex` fica 0 e os professores são lidos a partir da posição 0 (`dashboards/utils.py:1130-1153`).
23. **Tabela de acessos** (`recordedlogs` → `functiontable`, `dashboards/utils.py:1165-1333`).
    - Sem categoria: categorias `visible=True`; assuntos `visible=True` dessas categorias; recursos `visible=True` desses assuntos.
    - Com categoria: só assuntos e recursos daquela categoria. A lista de categorias fica vazia.
    - Acesso da categoria = hits ES com `context.category_id=C`, `user_id ∈ universo`, no período. Assunto: `context.subject_id`. Recurso: `context.<subclasse>_id`.
    - Os recursos são **somados por tipo** com nomes em PT fixos no código (`dashboards/utils.py:1287-1308`). Tipo fora do dicionário dá KeyError.
    - Tem o mesmo bug de offset quando há só 1 categoria ou 1 assunto.
24. **Exportação XLS de usuários** (`xlsusers` → `xml_users`, `dashboards/utils.py:1340-1587`). O padrão é 7 dias. Gera 4 planilhas:
    - **Professores Ativos** (professor com total de logs no período > 0). Colunas: nome; e-mail; nº de assuntos em que é professor; nº desses com registros no período (interseção dos buckets `terms` de `context.subject_id` com seus assuntos); nº sem registros; nomes com e sem registros; **mensagens no mural** (soma de `doc_count` das ações `create_post` e `create_comment` com `component=mural`); **mensagens diretas** (`doc_count` de `action=send` com `component=chat`); **recursos criados** (`doc_count` de `action=create` com `component=resources`); total de registros; categorias.
    - **Professores Inativos**: nome, e-mail, assuntos, categorias.
    - **Estudantes Ativos**: como os professores, mais "tarefas no período" (`Pendencies` dos assuntos do aluno com `end_date` no intervalo), "realizadas" (`PendencyDone` do aluno nessas pendências) e "pendentes" (diferença).
    - **Estudantes Inativos**.
    - A agregação `terms` sobre `context.subject_id` usa o tamanho padrão do ES (**10 buckets**). Quem tem mais de 10 assuntos ativos fica subcontado.
    - O arquivo tem **nome fixo** e é compartilhado entre usuários, com risco de corrida.
25. Datas: `parse_date` usa `DATE_INPUT_FORMATS` do idioma ativo (`dashboards/utils.py:647-655`). `get_days_in_period` expande o intervalo em dias de calendário (`dashboards/utils.py:658-696`).

### Fluxos/telas principais
- Menu Analytics: o staff vai a `/dashboards/general/`, onde ficam heatmap, bolhas, gráfico de logs, barras de ativos e tabela, com filtro de período e botão XLS. O coordenador vai a `/dashboards/categories/` (o mesmo, com seletor de categoria). Datatables de log em `/dashboards/general/log/` e `/dashboards/categories/log/`.
- No assunto, a aba Analytics leva o estudante a `/dashboards/subjects/<slug>/` (Gantt, nuvem, indicadores, avatar) e o professor a `/dashboards/subjects/teacher/<slug>/` e ao painel do estudante escolhido.

### Integrações, tempo real e tarefas agendadas
- Elasticsearch via `log.search.*` com `MultiSearch` sobre o índice `log-index` (`log/search.py:360-368`). gTTS (Google TTS, rede externa) para o avatar. `xlwt` para XLS. Plotly e Datatableview.
- Sem cron. Existem rotinas `load_logs` e `add_daily_logs` para um modelo `Log_Consultas`, **comentadas** (`dashboards/utils.py:1589-1915`).

### Observações para a reescrita
- Exigir autenticação e autorização em todos os endpoints de dados (regra 6).
- Uniformizar o código de papel (`teacher` 0/1/2 diverge entre heatmap e bolhas) e redefinir I2 como "dias distintos" de verdade, no fuso local.
- Contagens via ES sem `track_total_hits=True` (`count_logs*`, `resource_accessess*`, `count_access_subject*`, `count_access_resources`) ficam **limitadas a 10.000** por `hits.total.value`, que é o padrão do ES 7. Em SQL o número correto pode ser maior.
- Os cálculos fazem 1 consulta por aluno, por dia ou por recurso (`MultiSearch`). Em SQL dá para resolver com uma única agregação `GROUP BY`.

---

## reports

### Propósito
Relatório de "Dados de Interação" por assunto: uma linha por estudante com variáveis de mural, mensagens, acesso a recursos (por tipo e tag), faixas de horário e dia da semana. O relatório pode ser baixado em CSV ou XLS.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `ReportCSV` `reports/models.py:16` | `csv_data` Text | `user` FK User (na prática 1 por usuário) |
| `ReportXLS` `reports/models.py:29` | `xls_data` FileField (`files/`), gravado em `MEDIA_ROOT/files/report<user_id>.xls` | `user` FK User |

### Regras de negócio
1. Criar relatório (`ReportView`) exige `has_subject_permissions` sobre o `subject_id` recebido no GET (`reports/views.py:49-56`).
2. Formulário: tópico (um ou "All"), `init_date` e `end_date` obrigatórios, `init_date <= end_date`, `init_date >= subject.init_date` e `end_date <= subject.end_date`. Checkboxes `from_mural` e `from_messages` (`reports/forms.py:46-84`). Também há um formset com pares (tipo de recurso, tag); a tag `-1` significa "todas as tags daquele tipo" (`reports/views.py:104-142`, `640-706`).
3. Os parâmetros vão por querystring para `ViewReportView`, que **não verifica permissão** (só login) (`reports/views.py:145`).
4. Datas: tenta os formatos `%d/%m/%Y`, `%m/%d/%Y` e `%Y-%m-%d`. `end_date` recebe +1 dia para ser inclusivo (`reports/views.py:215-233`).
5. **Variáveis do mural** (se `from_mural == "True"`), por estudante, no período e no assunto (`reports/views.py:289-337`):
   - Nº de posts `help` criados pelo aluno.
   - Comentários (no período) em posts `help` do aluno.
   - Comentários do aluno em posts `help` de professores.
   - Comentários do aluno em posts `help` de outros.
   - Nº de posts `help` do aluno em que algum professor comentou.
   - "Nº de posts `help` do aluno em que outros alunos comentaram". **Bug**: o código reutiliza `comments_by_teacher`, então o valor é igual ao anterior (`reports/views.py:324-331`).
   - Nº de `MuralVisualizations` do aluno em posts do assunto criados no período. Conta as linhas, vistas ou não.
6. **Variáveis de mensagens** (se `from_messages == "True"`) (`reports/views.py:577-634`). Consideram só `TalkMessages` com `subject = assunto`, **sem filtro de período**:
   - Mensagens enviadas a outros alunos e recebidas deles.
   - Nº de alunos distintos para quem enviou.
   - Mensagens enviadas a professores e recebidas deles.
7. **Variáveis por tipo de recurso e tag** (`reports/views.py:400-575`). Para cada recurso que casa com tipo e tag (e com o tópico):
   - `count` = Log com `action="view"`, `resource=<tipo>`, `user_id`, `context @> {subject_id, <tipo>_id[, topic_id]}` no período.
   - Total de visualizações = soma de `count`. Recursos distintos = nº com `count > 0`.
   - "Dias distintos" = soma, por recurso, do nº de **dias da semana** (`week_day`) com acesso. Não são datas distintas.
   - Para `ytvideo`, as horas assistidas somam `timedelta(µs=end) - timedelta(µs=start)` lidos de `timestamp_*` em logs `watch`, e usam `.microseconds/3600`. A unidade está errada. Com tópico "All", o filtro tem o typo `user_i`, que gera FieldError.
   - Para `webconference`, as horas somam `|participate.webconference_finish - initwebconference.webconference_init|/3600`, mas o índice `j` nunca avança e todo início é pareado com o primeiro fim.
8. **Faixas de horário** de "acesso ao mural" (na verdade `action="access"`, `resource="subject"`, `context.subject_id`) (`reports/views.py:354-371`):
   - VAR20 usa `hour ∈ [5,11]`.
   - VAR21 usa `[11,17]`.
   - VAR22 usa `[17,23]`.
   - VAR23 usa `range(23,5)`, que em SQL (`BETWEEN 23 AND 5`) é **sempre 0**.
   - Os rótulos dizem 6-12, 12-18, 18-24 e 0-6.
   - As faixas se sobrepõem nas horas 11 e 17.
9. **Dia da semana** (VAR24-30): count do mesmo filtro por `week_day` 1..7, de domingo a sábado. "Dias distintos de acesso" = nº de dias da semana com count > 0, entre 0 e 7 (`reports/views.py:373-388`).
10. As colunas "Class" e "Performance" saem sempre como "Undefined" (`reports/views.py:389-390`).
11. Persistência: a cada geração, apaga o `ReportCSV` e o `ReportXLS` anteriores do usuário e grava os novos, com o XLS via pandas em `MEDIA_ROOT/files/report<id>.xls` (`reports/views.py:183-211`). `download_report_csv` e `download_report_xls` devolvem o último relatório do usuário. **Não têm `login_required`** (`reports/views.py:709-724`).
12. Mapas de tipo de recurso em `get_resources` cobrem só pdffile, goals, link, filelink, webconference, ytvideo, webpage e questionary. Outros tipos dão KeyError (`reports/views.py:658-668`).

### Fluxos/telas principais
- No assunto, o professor abre "Dados de Interação" em `subjects/reports/create/interactions/?subject_id=` e preenche o formulário. Em seguida vai para `view/interactions/?...`, que mostra a tabela, e pode baixar CSV ou XLS.

### Integrações, tempo real e tarefas agendadas
- pandas e openpyxl/xlwt (ExcelWriter). Só PostgreSQL, sem Elastic.

### Observações para a reescrita
- A maioria das variáveis é N+1 (por aluno, por recurso, por dia da semana). Todas cabem em agregações SQL. Corrigir os bugs listados antes de reproduzir números históricos.
- Não é preciso persistir o relatório em tabela. Basta gerar sob demanda ou guardar em storage com dono.

---

## elastic

### Propósito
Configura o host do Elasticsearch usado pelo espelhamento de logs e pelas consultas dos dashboards.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `ElasticSearchSettings` `elastic/models.py:4` | `host` Char(250) | singleton de fato |

### Regras de negócio
1. A tela `/elastic/settings/` exige login e `is_staff` (braces) (`elastic/views.py:11`). Edita `ElasticSearchSettings.objects.last()`. Se não existir, cria uma linha ao salvar (`elastic/views.py:20-28`).
2. A conexão é aberta **uma vez, no import** de `log/search.py`, com `ElasticSearchSettings.objects.get()` e `timeout=60` (`log/search.py:23-31`). Se houver 0 ou mais de 1 linha, nenhuma conexão é criada. Mudar o host exige reiniciar o processo. A tela usa `.last()` e o import usa `.get()`, o que é inconsistente.
3. Ajuda da tela: "e.g. https://xxxxxxxx-bonsai.net" (`elastic/forms.py:29-31`).

### Fluxos/telas principais
- `/elastic/settings/` é um formulário de um campo (`elastic/urls.py:20`).

### Integrações, tempo real e tarefas agendadas
- Serviços `elasticsearch` e `kibana` 7.9.1 no docker-compose. Não há cron de reindexação. `bulk_indexing` existe, mas não é chamado.

### Observações para a reescrita
- O app inteiro deixa de existir junto com o Elasticsearch.

---

## Substituição do Elasticsearch

### O que é gravado
- **Índice**: `log-index`. **Documento**: `LogIndex` com `_id = Log.id` e os campos `component`, `action`, `resource`, `user` (Text), `user_id` (Long), `datetime` (Date) e `context` (Object dinâmico) (`log/search.py:33-43`).
- **Quando**: a cada `post_save` de `Log`, em criação e em update (`log/signals.py:6-8`, `log/models.py:43-51`). Não há outro tipo de documento. `subjects/models.py:116-120` tem uma versão comentada.
- Observação de mapeamento: `teachers_xls` usa `component.keyword`, `action.keyword` e `resource.keyword`, e usa `context.subject_id` em `terms` (`log/search.py:737-752`). Essas subcolunas `.keyword` só existem se o índice foi criado pelo mapeamento dinâmico do ES. `LogIndex.init()` só é chamado em `bulk_indexing`, que não é usado.

### Semântica comum a todas as consultas
- O fuso é fixo em `time_zone: "-03:00"` em todos os ranges. Datas sem hora em `gte`/`lte` cobrem o dia inteiro, de 00:00 a 23:59:59.999. Os padrões `now-7d`, `now-30d` e `now` são relativos ao instante atual.
- `match` sobre os campos Text é busca full-text, não igualdade. Valores compostos como `subject/resources` ou `Manager Dashboard` podem casar por token. Em SQL deve-se usar igualdade e validar se isso muda algum número.
- `hits.total.value` fica limitado a 10.000 quando a consulta não define `track_total_hits=True`.
- Em todas as propostas abaixo, `L` = tabela `log_log`, `ctx` = `L.context` (jsonb) e `tz` = `'America/Recife'` (equivale a −03:00 sem horário de verão). A recomendação é **materializar colunas** na escrita do log: `subject_id int`, `category_id int`, `topic_id int`, `resource_id int`, `resource_type text`, extraídas de `context`. Assim os filtros abaixo viram colunas indexadas em vez de jsonb.

### Índices sugeridos (PostgreSQL)
- `(user_id, datetime DESC)`: já existe (`user_id`, `datetime`). Serve à última interação, à atividade por usuário e ao período.
- `(subject_id, datetime)`, ou o equivalente de expressão `((context->>'subject_id')::int, datetime)`: serve a I1-I3, heatmap, bolhas e functiontable.
- `(category_id, datetime)`, ou `((context->>'category_id')::int, datetime)`: serve à datatable e à functiontable por categoria.
- `(resource_type, resource_id, datetime) WHERE component='resources'`: serve à nuvem de tags e aos recursos mais acessados.
- `(component, action, datetime)`: serve ao XLS e às contagens por ação.
- `(datetime)` BRIN: serve ao log diário e ao período geral. Para volume grande, considerar particionar `log_log` por mês.
- GIN `jsonb_path_ops` em `context` só se forem mantidos filtros `@>` ad hoc (datatable "Recurso").

### Consultas: uso, agregação e equivalente SQL

| # | Função ES (`log/search.py`) | Onde é usada / tela | Filtro e agregação no ES | Equivalente SQL/ORM proposto |
|---|---|---|---|---|
| 1 | `count_logs(resources, userid=0)` :59-101 | `getAccessedTags` (`dashboards/utils.py:138-139`), nuvem de tags do painel do estudante | 7 dias; `component=resources`; `action∈{access,view}`; OR de `context.<subclasse>_id = id`; `user_id` opcional. Total de hits (limite de 10k) | `SELECT t.tag_id, count(*) total, count(*) FILTER (WHERE L.user_id=:u) mine FROM log_log L JOIN topics_resource_tags t ON t.resource_id=L.resource_id WHERE L.component='resources' AND L.action IN ('access','view') AND L.datetime >= now()-interval '7 days' AND t.resource_id IN (recursos do assunto) GROUP BY t.tag_id`, numa única consulta para todas as tags |
| 2 | `count_logs_period(resources, ini, end, userid)` :104-147 | `getAccessedTagsPeriod` (`dashboards/utils.py:188-190`), nuvem do professor | igual ao 1, com período | igual ao 1 com `L.datetime >= :ini AND L.datetime < :end + 1 day` em `tz` |
| 3 | `resource_accessess(resource, userid)` :150-193 | `getTagAccessess` (`dashboards/utils.py:233-234`), detalhe de tag | 7 dias; resources; access/view; `context.<subclasse>_id=R`; usuário opcional | `SELECT resource_id, count(*), count(*) FILTER (WHERE user_id=:u) FROM L WHERE component='resources' AND action IN(...) AND resource_id = ANY(:ids) AND datetime>=now()-'7d' GROUP BY resource_id` |
| 4 | `resource_accessess_period(...)` :196-238 | `getTagAccessessPeriod` (:267-268), `accessResourceCount` (:586), recursos mais acessados (professor) | igual ao 3 com período | igual ao 3 com período e `ORDER BY count DESC` |
| 5 | `user_last_interaction(userid)` :241-246 | `generalUsersAccess` (status, `dashboards/utils.py:965`); **`subjects/views.py:887`** `get_participants` (status online/away dos participantes do assunto) | `user_id=U`, ordenado por `-datetime`, size 1 | `SELECT DISTINCT ON (user_id) user_id, action, datetime FROM L WHERE user_id = ANY(:ids) ORDER BY user_id, datetime DESC` (índice `user_id, datetime DESC`). Regra: online se `action<>'logout'` e `now()-datetime < SESSION_SECURITY_EXPIRE_AFTER`; "away" se passou do tempo (só em `get_participants`). Chat e mural já fazem isso em PG com `is_online` |
| 6 | `count_access_subject(subject, userid)` :249-275 | I1 "Acesso ao ambiente" (`dashboards/utils.py:303-305`) | 7 dias; `(component=subject AND resource=subject) OR component=resources`; `context.subject_id=S`; `user_id=U`; `action∈{access,view}`. Total | `SELECT user_id, count(*) FROM L WHERE subject_id=:s AND user_id = ANY(:students ∪ {:u}) AND datetime>=now()-'7d' AND action IN('access','view') AND ((component='subject' AND resource='subject') OR component='resources') GROUP BY user_id`. Percentis em Python ou com `percentile_disc` sobre os valores distintos, para manter a regra |
| 7 | `count_diff_days(subject, userid)` :278-294 | I2 "Dias distintos" (:350-352) | 7 dias; `resource=subject`; `subject_id`; `user_id`; access/view; `date_histogram` diário, valor = nº de buckets | Intenção: `SELECT user_id, count(DISTINCT (datetime AT TIME ZONE tz)::date) FROM L WHERE resource='subject' AND subject_id=:s AND action IN(...) AND datetime>=now()-'7d' GROUP BY user_id`. Para reproduzir exatamente o ES (span com buckets vazios, em UTC): `max(d)-min(d)+1` |
| 8 | `count_access_resources(subject, userid)` :297-310 | I3 "Acesso a recursos" (:402-404) | 7 dias; `component=resources`; `subject_id`; `user_id`; qualquer ação | `SELECT user_id, count(*) FROM L WHERE component='resources' AND subject_id=:s AND datetime>=now()-'7d' GROUP BY user_id` |
| 9 | `count_access_subject_period(subject, user, ini, end)` :313-328 | `studentsAccess`, bolhas do professor (:617) | período; `subject_id`; `user_id`; qualquer component e ação | `SELECT user_id, count(*) FROM L WHERE subject_id=:s AND user_id = ANY(:students) AND datetime BETWEEN ... GROUP BY user_id ORDER BY 2 DESC` (incluir alunos com 0 via LEFT JOIN) |
| 10 | `count_daily_access(subject, students, day)` :331-357 | `monthly_users_activity`, heatmap do professor (:710) | dia; `(subject/subject OR resources)`; `subject_id`; `user_id IN students`; access/view; retorna os documentos (até 10k) e dedup (dia, usuário) em Python | `SELECT (datetime AT TIME ZONE tz)::date d, user_id, min(datetime) first_at FROM L WHERE subject_id=:s AND user_id=ANY(:students) AND action IN(...) AND (...) AND datetime >= :ini AND datetime < :end+1 GROUP BY 1,2`. A hora vem de `first_at`, e os dias sem dados são completados com `generate_series` |
| 11 | `multi_search(searchs)` :360-368 | todas as chamadas acima, e `subjects/views.py:889` | `MultiSearch` no índice `log-index` | Desaparece. Cada grupo de N consultas vira 1 consulta com `GROUP BY` |
| 12 | `count_general_daily_access(students, day)` :494-505 | `general_monthly_users_activity`, heatmap geral (:803) | dia; `user_id IN universo`; `collapse user_id` (um documento por usuário, o mais recente) | `SELECT DISTINCT ON (d, user_id) (datetime AT TIME ZONE tz)::date d, user_id, datetime FROM L WHERE user_id = ANY(:universo) AND datetime >= :ini AND datetime < :end+1 ORDER BY d, user_id, datetime DESC`. O papel (estudante, professor, coordenador) vem por JOIN com as tabelas de vínculo |
| 13 | `count_user_interactions(userid, ini, end)` :691-721 | `generalUsersAccess`, bolhas gerais (:964) | período; `user_id`; total (`track_total_hits`) | `SELECT user_id, count(*) FROM L WHERE user_id = ANY(:universo) AND datetime BETWEEN ... GROUP BY user_id ORDER BY 2 DESC` |
| 14 | `count_logs_in_day(usersList, day)` :623-634 | `general_logs`, gráfico de logs por dia (:1072) | dia; `user_id IN universo`; total | `SELECT d, count(L.id) FROM generate_series(:ini,:end,'1 day') d LEFT JOIN L ON (L.datetime AT TIME ZONE tz)::date = d AND L.user_id = ANY(:universo) GROUP BY d ORDER BY d`. `min`, `max` e `total` saem por window ou em Python |
| 15 | `user_last_interaction_in_period(userid, ini, end)` :422-436 | `active_users_qty`, barras de ativos (:1120-1123) | período; `user_id`; usa só se total > 0 | `SELECT count(DISTINCT user_id) FILTER (WHERE user_id = ANY(:students)), count(DISTINCT user_id) FILTER (WHERE user_id = ANY(:teachers)) FROM L WHERE datetime BETWEEN ...` (corrige o bug de offset) |
| 16 | `count_categories_logs_period(category, users, ini, end)` :637-652 | `functiontable`, acessos por categoria (:1226) | período; `context.category_id=C`; `user_id IN universo`; total | `SELECT category_id, count(*) FROM L WHERE category_id = ANY(:cats) AND user_id = ANY(:universo) AND datetime BETWEEN ... GROUP BY category_id` |
| 17 | `count_subject_logs_period(subject, users, ini, end)` :655-670 | `functiontable`, por assunto (:1230) | idem com `context.subject_id` | idem com `GROUP BY subject_id` |
| 18 | `count_resources_logs_period(resource, users, ini, end)` :673-688 | `functiontable`, por recurso, somado por tipo (:1234) | idem com `context.<subclasse>_id=R` | `SELECT resource_type, count(*) FROM L WHERE resource_id = ANY(:res) AND resource_type = <subclasse do recurso> AND user_id = ANY(:universo) AND datetime BETWEEN ... GROUP BY resource_type` |
| 19 | `teachers_xls(user, ini, end)` :723-759 | `xml_users`, planilhas de professores (:1358) | período; `user_id`; total; aggs: `terms context.subject_id` (size 10), `terms component.keyword=chat` → `action=send`, `mural` → `create_post`/`create_comment`, `resources` → `create` | `SELECT user_id, count(*) total, count(*) FILTER (WHERE component='mural' AND action IN('create_post','create_comment')) mural, count(*) FILTER (WHERE component='chat' AND action='send') msgs, count(*) FILTER (WHERE component='resources' AND action='create') created, array_agg(DISTINCT subject_id) FILTER (WHERE subject_id IS NOT NULL) subjects FROM L WHERE user_id = ANY(:teachers) AND datetime BETWEEN ... GROUP BY user_id`. Sem o limite de 10 assuntos |
| 20 | `students_xls(user, ini, end)` :761-779 | `xml_users`, planilhas de estudantes (:1361) | período; `user_id`; total; `terms context.subject_id` | igual ao 19 só com `total` e `subjects`. As tarefas continuam em `Pendencies`/`PendencyDone` (já em PG) |
| 21 | `bulk_indexing()` :46-56 | não usada | reindexa 7 dias | remover |
| 22 | `count_daily_general_logs_access`, `_access1`, `_access2` :371-419; `count_general_access_subject_period` :439-467; `count_general_logs_period` :470-491 (usa `context.resource_ptr_id`); `count_general_resource_logs_period` :508-544; `count_general_access_period` :547-561; `count_mural_comments` :564-579; `count_chat_messages` :582-601; `count_resources` :604-620 | **sem uso** (grep em todo o repositório) | (várias) | não migrar. Se alguma for necessária: `count_mural_comments` = `count(*) WHERE user_id=:u AND action='create_comment'`; `count_chat_messages` = `component='chat' AND action IN('send','create_post')`; `count_resources` = `component='resources' AND action='create'` |

### Telas e indicadores que dependem do Elastic (dependências diretas)
- **Painel do estudante**: nuvem de tags (1, 3), I1 (6), I2 (7), I3 (8). I4, I5 e o Gantt já usam PG.
- **Painel do professor**: recursos mais acessados (4), alunos mais ativos (9), heatmap (10), nuvem por período (2, 4).
- **Painel gerencial e de categoria**: heatmap (12), bolhas com status online (13, 5), gráfico de logs/dia (14), barras de ativos (15), tabela de acessos categoria/assunto/tipo de recurso (16-18), exportação XLS (19, 20).
- **Lista de participantes do assunto** com status online/away/offline (`subjects/views.py:867-927`, consulta 5).
- **Escrita**: todo `Log.save()` depende do ES por causa do signal. Remover `log/signals.py`, `Log.indexing`, `log/search.py`, o app `elastic`, a rota `/elastic/` (`amadeus/urls.py:54`), `"elastic"` em `INSTALLED_APPS` (`amadeus/settings.py:92`), os serviços do docker-compose e as dependências `elasticsearch`/`elasticsearch-dsl`.
- Já usam só PostgreSQL e não dependem do ES: datatables de log, I4, I5, avatar, analytics, reports, `is_online` do chat e do mural, e notificações.
