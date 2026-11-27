# 02 - Estrutura acadêmica (categories, subjects, students_group, topics, pendencies, news)

Fonte: `/home/user/repos/amadeuslms` (Django 1.11). Referências `arquivo:linha` relativas à raiz do repositório. Migrations e locale ignorados.

## Glossário de permissões (amadeus/permissions.py)

| Função | Regra | Ref |
|---|---|---|
| `has_analytics_permissions` | `is_staff` OU coordenador de qualquer categoria | `amadeus/permissions.py:26-33` |
| `has_category_permissions` | `is_staff` OU coordenador da categoria | `amadeus/permissions.py:45-52` |
| `has_category_manage_permissiosn` (sic) | `is_staff` OU (coordenador E `Security.deny_category_edition == False`) | `amadeus/permissions.py:55-65` |
| `has_subject_permissions` | `is_staff` OU professor da disciplina OU coordenador da categoria da disciplina | `amadeus/permissions.py:76-86` |
| `has_subject_manage_permissions` | `is_staff` OU (professor E `Security.deny_subject_edition == False`) OU coordenador da categoria (coordenador ignora o flag) | `amadeus/permissions.py:89-102` |
| `has_subject_view_permissions` | `has_subject_permissions` OU estudante inscrito (não verifica `visible`) | `amadeus/permissions.py:111-118` |
| `has_category_permission` | usuário é estudante de alguma disciplina da categoria (por slug) | `amadeus/permissions.py:126-131` |
| `has_resource_permissions` | `has_subject_permissions` OU [(`resource.visible` OU tópico é repositório) E (`all_students` e inscrito na disciplina, OU está em `resource.students`, OU participa de grupo vinculado ao recurso)] | `amadeus/permissions.py:140-156` |

`Security` é um singleton lido com `Security.objects.get(id=1)` (`amadeus/permissions.py:60,94`); flags usados aqui: `deny_category_edition`, `deny_subject_edition` (`security/models.py:22,26`). Papéis: "admin" = `User.is_staff`; "coordenador" = `Category.coordinators`; "professor" = `Subject.professor`; "estudante" = `Subject.students`. Não há papel global de professor/estudante nessas regras.

---

## categories

### Propósito
Categoria (equivalente a "curso"/agrupador) que contém disciplinas (Subjects) e define coordenadores. Controla visibilidade em cascata do conteúdo.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Category` (`categories/models.py:19`) | `name` CharField(100), obrigatório, **unique**; `slug` AutoSlug de `name`, unique; `description` CharField(300) opcional (renderizado como WYSIWYG/HTML); `visible` Bool default True; `create_date` auto_now_add; `modified_date` auto_now_add (sic) | `coordinators` M2M User (`related_name="coordinators"`, blank); reverso `subject_category` (Subject) |

### Regras de negócio
1. Nome de categoria é único no banco (`categories/models.py:22`) e, no formulário, único sem distinção de maiúsculas e acentos (`name__unaccent__iexact`), excluindo a própria instância na edição; mensagem "There is another category with this name" (`categories/forms.py:25-35`).
2. Campos editáveis: `name`, `description`, `visible`, `coordinators` (`categories/forms.py:19`).
3. Default: categoria criada visível (`categories/models.py:25`).
4. Listagem administrativa de categorias (`/categories/`) só para `is_staff`; demais são redirecionados para `subjects:index`; ordenada por nome, 10 por página (`categories/views.py:51-62`).
5. Criar categoria: somente `is_staff` (`categories/views.py:102-104`).
6. Replicar categoria (`/categories/replicate/<slug>/`, mesma view de criação): `is_staff`, ou coordenador da categoria de origem se `deny_category_edition` for falso (`categories/views.py:105-111`). Pré-preenche nome, descrição, visibilidade e coordenadores (`categories/views.py:118-125`); como o nome é único, o usuário precisa alterá-lo. Não copia disciplinas.
7. Editar categoria: `is_staff`, ou coordenador se `deny_category_edition` for falso (`categories/views.py:265-271`).
8. Excluir categoria: `is_staff`, ou coordenador se `deny_category_edition` for falso; caso contrário redireciona (`categories/views.py:192-207`).
9. Categoria com qualquer disciplina vinculada não pode ser excluída ("contains one or more virtual enviroments attach") (`categories/views.py:216-228`).
10. Ao salvar categoria com `visible=False`, em cascata: todas as disciplinas da categoria ficam invisíveis; tópicos não-repositório dessas disciplinas ficam invisíveis; recursos de tópicos não-repositório ficam invisíveis (`categories/views.py:298-308`). Tornar visível novamente NÃO restaura nada.
11. Logs (app `log`): `category/create`, `category/replicate` (com id/nome/slug da origem), `category/update`, `category/delete` (`categories/views.py:87-90,127-131,161-167,237-243,284-290`).
12. Log de visualização: ao abrir o acordeão da categoria, endpoint AJAX `view_log/<id>?action=open` grava log `category/view` com `timestamp_start` e devolve `log_id` (`categories/views.py:331-351`).
13. Na lista de disciplinas (`subjects/list.html`): categoria visível aparece para todos; categoria invisível aparece apenas para coordenadores e staff (`subjects/templates/subjects/list.html:63,130`).
14. Menu de ações da categoria visível (replicar/editar/remover) exibido se `has_category_manage_permissiosn` (`subjects/templates/subjects/list.html:83`); na categoria invisível o menu aparece para staff ou coordenador (sem checar o flag) e "Replicar" só para staff (`subjects/templates/subjects/list.html:148-153`).
15. Botão "Criar nova disciplina" só para coordenador da categoria ou staff (`subjects/templates/subjects/list.html:115`).
16. Lista exibe coordenadores da categoria ou "It doesn't possess coordinators" (`subjects/templates/subjects/list.html:105-111`).
17. Contador de disciplinas por categoria: staff vê o total; demais contam só disciplinas onde são estudante, professor ou coordenador (`subjects/templatetags/subject_counter.py:26-41`); na aba "todas" mostra o total (`subjects/templates/subjects/list.html:74-78`).

### Fluxos/telas principais
- Gerenciar categorias (staff): lista, criar, replicar, editar, remover (`categories/urls.py:16-22`).
- Acordeão de categorias na tela de disciplinas (carrega disciplinas via AJAX `subjects:load_view`).

### Integrações e tarefas agendadas
- Nenhuma tarefa agendada. Só grava logs (`log.Log`). Admin Django registrado (`categories/admin.py`).

### Observações para a reescrita
- `log_context = {}` é atributo de classe mutável em todas as views: o dict é compartilhado entre requisições/usuários e acumula chaves (ex.: `replicated_category_id` vaza para logs de criações seguintes; `return_url` de um usuário pode ser usado por outro) (`categories/views.py:90,184,256,281-282,316-319`).
- `"categories" in request.META.get("HTTP_REFERER")` quebra (TypeError) sem Referer (`categories/views.py:145,321`); `DeleteCategory.get_success_url` retorna o Referer (None sem ele) (`categories/views.py:249`).
- `modified_date` usa `auto_now_add` e nunca é atualizado (`categories/models.py:28`).
- `super().delete(self, request, ...)` passa `self` duplicado (`categories/views.py:230`).
- Código morto: `category_card.html` (referencia `course.students`, não incluído em lugar nenhum), templatetag `notifies_cat_number` não usada (`categories/templatetags/category_counters.py`), `categories/home.html` usa papéis do `rolepermissions` (`has_role`).
- Cascata de invisibilidade é unidirecional e silenciosa.

---

## subjects

### Propósito
Disciplina ("ambiente virtual") dentro de uma categoria: datas de inscrição e de oferta, professores, estudantes, tags; ponto de entrada para tópicos, recursos, grupos, backup/restore e busca.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Tag` (`subjects/models.py:28`) | `name` CharField(200), unique, blank=True | reverso `Subject.tags`, `Resource.tags` |
| `Subject` (`subjects/models.py:34`) | `name` CharField(200) (não único no banco); `slug` AutoSlug unique; `description_brief`, `description` Text opcionais (HTML); `visible` Bool (sem default no modelo); `init_date`, `end_date` Date obrigatórios; `subscribe_begin`, `subscribe_end` Date obrigatórios; `create_date` auto_now_add; `update_date` auto_now; `max_upload_size` Int default 1024; `display_avatar` Bool default False; `external_access` Bool default False; `price` Text default 0.00; ordering `name` | `category` FK Category null=True (`related_name="subject_category"`, on_delete padrão CASCADE); `professor` M2M User (`professors`); `students` M2M User (`subject_student`); `tags` M2M Tag |

### Regras de negócio
1. Nome da disciplina é único dentro da categoria (acento/caixa-insensível), excluindo a própria instância na edição (`subjects/forms.py:112-130`).
2. `subscribe_begin` deve ser >= hoje apenas na criação/replicação (`subjects/forms.py:132-140`).
3. `subscribe_end` >= `subscribe_begin` (`subjects/forms.py:142-151`).
4. `init_date` deve ser estritamente posterior a `subscribe_end` (`subjects/forms.py:153-160`).
5. `end_date` >= `init_date` (`subjects/forms.py:162-169`).
6. `price`: se tiver mais de um ponto, remove pontos e troca vírgula por ponto (`subjects/forms.py:171-178`); campo só aparece na UI quando `external_access` está marcado (`subjects/templates/subjects/_form.html:236-251`). `display_avatar` é campo oculto na UI (`subjects/templates/subjects/_form.html:71`).
7. Tags: texto separado por vírgulas; tags inexistentes são criadas globalmente; tags removidas do texto são desvinculadas (`subjects/forms.py:83-110`).
8. Professores e estudantes: na UI, um usuário selecionado como estudante é removido da lista de professores e vice-versa (`subjects/views.py:347-366,451-473`); não há validação no servidor.
9. Criar disciplina em uma categoria: staff ou coordenador da categoria (`subjects/views.py:306-310`). A categoria é forçada pela URL (`subjects/views.py:389-390`).
10. Replicar disciplina: staff ou coordenador da categoria da disciplina de origem (`subjects/views.py:300-304`). Copia nome, descrições, visibilidade, professores, estudantes, tags, `init_date`, `end_date`; NÃO copia datas de inscrição, tópicos, recursos nem grupos (`subjects/views.py:320-340`); nova disciplina fica na mesma categoria (`subjects/views.py:392-394`); log `subject/replicate` com origem.
11. Se a categoria estiver invisível, disciplina criada/replicada/editada é forçada a `visible=False` (`subjects/views.py:415-418,484-486`).
12. Editar disciplina: `has_subject_manage_permissions` (staff, coordenador, professor se `deny_subject_edition` falso) (`subjects/views.py:441-447`).
13. Ao salvar disciplina invisível: tópicos não-repositório e recursos de tópicos não-repositório ficam invisíveis (`subjects/views.py:488-494`). Não há cascata reversa.
14. Excluir disciplina: `has_subject_manage_permissions` (`subjects/views.py:531-537`). No GET de confirmação, bloqueia se houver estudantes inscritos ou qualquer tópico com recurso (`subjects/views.py:570-594`).
15. Visualizar disciplina: `has_subject_view_permissions` (staff, professor, coordenador, estudante inscrito) — não verifica `visible` nem datas (`subjects/views.py:650-656`).
16. Ao acessar disciplina grava log `subject/access` com `timestamp_start` e guarda `log_id` na sessão (`subjects/views.py:675-691`).
17. Inscrição (estudante): POST em `subscribe/<slug>`; recusada com "Subscription date is due!" se `subscribe_end <= hoje` (o último dia não é aceito); caso contrário adiciona o usuário em `students` e grava log `subject/subscribe` (`subjects/views.py:713-738`). Não verifica `subscribe_begin`, visibilidade da disciplina/categoria nem papel do usuário.
18. Botão de inscrição no card só aparece para quem não tem acesso e se `subscribe_end > hoje`; senão "This subject doesn't allow new subscriptions" (`subjects/templates/subjects/subject_card.html:113-124`, filtro `aftertoday` em `subjects/templatetags/subject_counter.py:108-112`).
19. Card de disciplina invisível só é renderizado para quem tem `has_subject_permissions` (`subjects/templates/subjects/subject_card.html:19-26`).
20. Menu do card: replicar/editar/remover exigem `has_subject_manage_permissions`; grupos, banco de questões, backup e restore exigem `has_subject_permissions` (`subjects/templates/subjects/subject_card.html:36-55`; idem `view.html:58-80`).
21. "Home" (`subjects:home`): staff vê todas as disciplinas; demais veem as que estudam, lecionam ou coordenam; 10 por página; carrossel com todas as notícias (`subjects/views.py:112-136`).
22. "Minhas disciplinas" (`subjects:index`): staff vê todas as categorias; demais veem categorias que coordenam, onde lecionam, ou onde estudam e a categoria é visível (`subjects/views.py:159-170`).
23. "Todas as disciplinas" (`subjects:index` com `option`): categorias coordenadas pelo usuário ou visíveis (`subjects/views.py:171-176`); a lista de disciplinas da categoria é carregada por AJAX, 30 por página, sem filtro no queryset (`subjects/views.py:250-255`) — filtro feito no template (`subjects/templates/subjects/_list.html:18`).
24. `cat_view/<slug>`: abre a página da paginação onde a categoria está (`subjects/views.py:192-199`, `subjects/utils.py:36-45`).
25. Totais: "todas" = disciplinas visíveis + as vinculadas ao usuário; "minhas" = vinculadas como estudante/professor/coordenador (`subjects/utils.py:48-67`).
26. Busca (`subjects:search?search=`): termo vazio redireciona; divide por espaço e casa cada palavra com nome de tag (acento/caixa-insensível, igualdade exata); retorna disciplinas (sem filtro de permissão no queryset) e recursos filtrados por `has_resource_permissions`; grava log `subject/search` (`subjects/views.py:758-839`).
27. Modo "visão do estudante": toggle por disciplina guardado na sessão (chave = slug), apenas esconde controles de edição (`subjects/views.py:930-937`, `subjects/templates/subjects/view.html:111-120`).
28. Participantes (`participants/<slug>`): estudantes e professores (sem coordenadores), excluindo o próprio usuário, ordenados por nome social/username; status "active" se última interação no Elasticsearch não é logout e ocorreu há menos de `SESSION_SECURITY_EXPIRE_AFTER` (3600 s), "away" se mais antiga, vazio se logout; ordenado por status e deduplicado por e-mail (`subjects/views.py:868-928`, `amadeus/settings.py:149`).
29. `Subject.get_participants()` inclui todo `is_staff`, estudantes, professores e coordenadores da categoria (`subjects/models.py:74-81`) (usado pela API).
30. Backup: tela exige `has_subject_permissions` (`subjects/views.py:949-955`); gera ZIP com recursos selecionados (11 tipos), arquivos anexos, banco de questões completo da disciplina e, opcionalmente, dados dos participantes (estudantes + fotos) com serializers "Complete" (`subjects/views.py:974-1168`). A opção "Include participants data" só é exibida para staff (`subjects/templates/subjects/backup.html:106`).
31. Restore: tela exige `has_subject_permissions` (`subjects/views.py:1178-1184`); importa questões e recursos por `_my_subclass`; usa serializer "Complete" se o JSON contiver `students` (`subjects/views.py:1197-1430`). Tópicos são casados por nome na disciplina; se não existir, cria com `order = count+1`; repositório reaproveita o existente (`topics/serializers.py:20-41`).
32. Contadores (badges): pendências = notificações não vistas de hoje; mural e chat não vistos; "dashboard" = 1 se o usuário não abriu analytics da disciplina hoje (`subjects/templatetags/subject_counter.py:44-128`).
33. Logs: `subject/create|replicate|update|delete|access|subscribe|search|view` (`subjects/views.py` nas linhas citadas acima e `842-865`).

### Fluxos/telas principais
- Home (minhas disciplinas + notícias), Minhas/Todas disciplinas por categoria, criar/replicar/editar/remover, visualizar disciplina (tópicos/recursos), inscrição, busca por tags, participantes, backup/restore.

### Integrações e tarefas agendadas
- Elasticsearch (`log.search.user_last_interaction`, `multi_search`) para status de participantes (`subjects/views.py:102,884-889`).
- API REST: `list_subjects` (AllowAny, só `external_access=True`, filtro por datas de inscrição) e `subscribe` (IsAuthenticated, inscreve qualquer usuário por e-mail em qualquer disciplina, sem checar datas) (`api/views.py:371-410,414-430`); `SubjectSerializer` (`subjects/serializers.py:47-84`).
- `ExternalLoginMiddleware`: em GET anônimo com `?token=`, autentica o dono de um `oauth2_provider.AccessToken` (`subjects/middleware.py:18-32`, `amadeus/settings.py:103`).
- Sem cron próprio.

### Observações para a reescrita
- `realize_backup` e `realize_restore` só exigem login (sem checagem de permissão na disciplina): qualquer usuário logado exporta recursos por id (incl. dados de participantes) e importa em qualquer disciplina (`subjects/views.py:974-977,1197-1200`). A restrição de "participants" a staff é só na UI.
- Backup grava `backup.json` no diretório de trabalho do processo (condição de corrida entre usuários) (`subjects/views.py:1071-1158`); restore assume que o JSON é o último arquivo do ZIP e ignora o resultado de `is_valid()` (`subjects/views.py:1207,1223-1224,1425-1426`).
- Exclusão: as verificações (estudantes/recursos) só existem no GET; POST direto exclui e cascateia tópicos/recursos/grupos (`subjects/views.py:539-546,599-600`). Comentário admite bug no fluxo `view=index` (`subjects/views.py:542-544`).
- Inscrição não valida `subscribe_begin`, visibilidade nem duplicidade de papel (`subjects/views.py:713-738`).
- Replicação: UI mostra "Replicar" para quem tem `manage` (inclui professor), mas a view exige coordenador/staff → professor é redirecionado (`subject_card.html:41-43` vs `subjects/views.py:303`).
- Tags: campo vazio cria/associa Tag de nome `""`; comparação de remoção usa nomes não "strippados" (`subjects/forms.py:88-108`). Busca separa por espaço, logo tags com espaço nunca casam (`subjects/views.py:775-779`).
- `clean_price` não normaliza "1.234,56" (só um ponto) (`subjects/forms.py:175`).
- `ExternalLoginMiddleware` ignora expiração/escopo do token e aceita token em query string (risco de sessão).
- `subjects/apps.py:19-20` importa `subjects.signals`, que não existe; só não quebra porque `INSTALLED_APPS` usa `"subjects"` e não o AppConfig (`amadeus/settings.py:66`). Idem `topics`.
- Model `Log_Consultas` comentado (`subjects/models.py:83-125`); `has_student_profile`/`has_professor_profile` importados mas não usados (`subjects/utils.py:20-33`); `success_url = "subject:index"` com namespace errado (`subjects/views.py:297`); `initial.html` não referenciado; `IndexView.totals` e `log_context` são dicts de classe compartilhados.
- Typo `subects` em `api/views.py:388` faz a ordenação ser descartada.
- `max_upload_size` não é editável no formulário.

---

## students_group

### Propósito
Grupos de estudantes dentro de uma disciplina, usados para direcionar recursos (`Resource.groups`) e, por consequência, permissões de acesso e notificações de pendências.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `StudentsGroup` (`students_group/models.py:20`) | `name` CharField(200); `slug` AutoSlug unique; `description` Text opcional; `create_date` auto_now_add; `last_update` auto_now; ordering `name` | `subject` FK Subject null=True (`group_subject`); `participants` M2M User (`group_participants`, blank); reverso `resource_groups` (Resource) |

### Regras de negócio
1. Listar, criar, replicar, editar e excluir grupos: `has_subject_permissions` (staff, professor, coordenador) — sem considerar `deny_subject_edition` (`students_group/views.py:39-46,77-84,170-177,221-228`).
2. Nome do grupo único por disciplina (acento/caixa-insensível), excluindo a própria instância na edição (`students_group/forms.py:37-58`).
3. Participantes selecionáveis: apenas estudantes inscritos na disciplina (`students_group/forms.py:35`).
4. Grupo é sempre vinculado à disciplina da URL na criação (`students_group/views.py:108-116`).
5. Replicar grupo (`replicate/<subject_slug>/<group_slug>`): pré-preenche nome, descrição e participantes do grupo de origem; log `students_group/replicate` (`students_group/views.py:93-104`). Nome precisa mudar (regra 2) se mesma disciplina.
6. Lista paginada (10) e ordenada por nome (`students_group/views.py:37,48-52`, `students_group/models.py:32`).
7. Logs: `students_group/create|replicate|update|delete` com contexto categoria/disciplina/grupo (`students_group/views.py:118-128,194-204,233-243`).
8. Participação em grupo concede acesso a recursos direcionados ao grupo (`amadeus/permissions.py:151-154`) e entra no público de notificações de pendência (`notifications/utils.py:29-33`).

### Fluxos/telas principais
- Menu "Grupos" da disciplina → lista; criar, replicar, editar, remover (`students_group/urls.py:16-22`, `students_group/templates/groups/index.html:43,66-71`).

### Integrações e tarefas agendadas
- Serializer para backup (`students_group/serializers.py:19-29`). Sem cron.

### Observações para a reescrita
- IDOR na edição: a permissão é checada sobre `sub_slug` da URL, mas o grupo é buscado só pelo `slug`; quem gerencia a disciplina A pode editar grupo da disciplina B (`students_group/views.py:170-177`, `students_group/urls.py:19`).
- Replicação aceita `group_slug` de qualquer disciplina (`students_group/views.py:93-94`).
- Estudante que sai da disciplina continua participante do grupo (nenhuma limpeza).
- Exclusão do grupo não verifica recursos que o referenciam.
- `UserBackupSerializer('get_files', ...)` passa string como primeiro argumento posicional (instância) (`students_group/serializers.py:20`) — aparente erro.
- `admin.py` vazio; `tests.py` vazio.

---

## topics

### Propósito
Tópicos ordenados dentro da disciplina (incluindo um tópico "repositório" opcional) e o modelo base polimórfico `Resource`, do qual derivam todos os tipos de recurso (link, PDF, vídeo, webconferência, questionário, metas, boletim, H5P, entrega de material, etc.).

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Topic` (`topics/models.py:24`) | `name` CharField(200); `slug` AutoSlug unique; `description` Text opcional; `repository` Bool default False; `visible` Bool default True; `order` PositiveSmallInt null; `create_date`, `last_update`; ordering `order` | `subject` FK Subject null=True (`topic_subject`); reverso `resource_topic` |
| `KnowsChild` (abstrato) (`topics/models.py:51`) | `_my_subclass` CharField(200) = nome da classe filha em minúsculas, preenchido no primeiro `save` | — |
| `Resource` (`topics/models.py:69`) | `name` CharField(200); `slug` AutoSlug unique; `brief_description` Text (HTML); `show_window` Bool default False; `all_students` Bool default True; `visible` Bool default True; `order` PositiveSmallInt null; `create_date`, `last_update`; ordering `order`; métodos polimórficos `access_link`, `update_link`, `delete_link`, `delete_message`, `get_data_ini`, `get_data_end` (`topics/models.py:108-139`, despachados por `always_as_child` em `topics/decorators.py:13-28`) | `topic` FK Topic null=True (`resource_topic`); `students` M2M User (`resource_students`); `groups` M2M StudentsGroup (`resource_groups`); `tags` M2M Tag (`resource_tags`); reverso `pendencies_resource` |

### Regras de negócio
1. Criar/editar/excluir tópico: `has_subject_permissions` (staff, professor, coordenador), sem considerar `deny_subject_edition` (`topics/views.py:49-56,127-134,194-201`).
2. Nome do tópico único na disciplina (acento/caixa-insensível); se for repositório a mensagem é "This subject already has a repository" (`topics/forms.py:48-65`).
3. Apenas um tópico repositório por disciplina, validado só na criação (`topics/forms.py:34-46`); UI informa "Only one topic per subject can be a repository" (`topics/templates/topics/_form.html:33`).
4. Ao marcar repositório na UI, o nome vira "Repositório" (readonly) e o checkbox de visibilidade é escondido (`topics/templates/topics/_form.html:73-82`); na edição o nome de repositório é readonly (`topics/forms.py:29-31`).
5. Ordem: novo tópico recebe `order = nº de tópicos da disciplina + 1` (`topics/views.py:74`).
6. Tópico não-repositório criado em disciplina invisível é forçado a invisível (`topics/views.py:78-80`).
7. Na edição: se a disciplina estiver invisível, o tópico fica invisível (inclusive repositório) (`topics/views.py:158-160`); se o tópico estiver invisível e não for repositório, todos os seus recursos ficam invisíveis (`topics/views.py:162-163`).
8. Tópico com recursos não pode ser excluído (`topics/views.py:203-213`).
9. Exibição: estudantes veem apenas tópicos visíveis e não-repositório; quem tem `has_subject_permissions` vê todos (invisíveis/repositório com estilo diferenciado) (`topics/templates/topics/list.html:23-24`).
10. Reordenação de tópicos por drag-and-drop: `update_order` (GET, JSON `[{topic_id, topic_order}]`) (`topics/views.py:260-273`); de recursos: `update_resource_order` (POST, JSON `[{resource_id, resource_order}]`) (`topics/views.py:275-289`, `topics/templates/resources/list.html:120-158`).
11. Logs: `topic/create|update|delete|view` (`topics/views.py:82-92,167-177,218-228,232-258`).
12. Recurso (regra comum dos apps filhos, ex. links): `order = nº de recursos do tópico + 1`; `all_students = True` se nenhum estudante selecionado; recurso criado em tópico invisível não-repositório fica invisível; pendência é salva junto se `action` não for vazia (`links/views.py:132-150`; mesmo padrão em `webpage/views.py:242-249`, `pdf_file/views.py:205-212`, etc.).
13. Acesso ao recurso: `has_resource_permissions` (ver glossário) — recurso de tópico repositório é acessível ao público-alvo mesmo se `visible=False` (`amadeus/permissions.py:144`).
14. Lista de recursos do tópico mostra só os recursos com `has_resource_permissions`; recursos invisíveis aparecem desabilitados para gestores; mostra data início/fim quando o filho implementa `get_data_ini` (`topics/templates/resources/list.html:19-23,79-87`).
15. Menu de recurso (editar, relatório por tipo, remover) só para `has_subject_permissions` (`topics/templates/resources/list.html:34-70`).
16. Tipos de recurso criáveis a partir do tópico: PDF, boletim, YouTube, entrega de material, H5P, arquivo, link, metas, página web, questionário, webconferência (`topics/templates/topics/list.html:67-77`).

### Fluxos/telas principais
- Dentro da disciplina: criar/editar/remover tópico, reordenar tópicos e recursos, abrir tópico (log), criar recurso por tipo.

### Integrações e tarefas agendadas
- `TopicSerializer` usado no restore de backup (`topics/serializers.py:20-45`). Sem cron.

### Observações para a reescrita
- `update_order` e `update_resource_order` não exigem login nem permissão; o primeiro altera dados via GET e o segundo é `csrf_exempt` (`topics/views.py:260,275-276`) — qualquer um reordena qualquer tópico/recurso.
- Edição de tópico: permissão checada sobre `sub_slug` da URL, tópico buscado só por `slug` (mesmo IDOR dos grupos) (`topics/views.py:127-134`, `topics/urls.py:20`); `clean_repository` não valida na edição, permitindo criar um segundo repositório editando um tópico existente (`topics/forms.py:37`).
- Ordem `count+1` gera duplicatas após exclusões; ordenação depende de dados enviados pelo cliente sem validação de pertencimento.
- Inconsistência: repositório é escondido dos estudantes na lista de tópicos, mas seus recursos são acessíveis mesmo invisíveis.
- Filter `resource_link` faz `Link.objects.get(id=...)` e quebra para recursos que não sejam Link (`topics/templatetags/class_filter.py:21-24`).
- `topics/apps.py:19-20` importa `topics.signals` inexistente (dead code). `admin.py` vazio.
- Polimorfismo via `_my_subclass` + `getattr` (multi-table inheritance); a reescrita deve decidir entre STI/tabela por tipo.

---

## pendencies

### Propósito
Define "pendências" (tarefas com ação esperada e janela de datas) associadas a recursos, e registra quando cada estudante as cumpre. É a base das notificações diárias de pendências (app `notifications`).

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Pendencies` (`pendencies/models.py:21`) | `action` CharField(100), blank, choices: view, create, answer, access, participate, finish, submit, start, watch; `begin_date`, `end_date`, `limit_date` DateTime null | `resource` FK Resource null=True (`pendencies_resource`); reversos `pendencies_done`, `notification_pendencies` |
| `PendencyDone` (`pendencies/models.py:49`) | `done_date` DateTime null; `late` Bool default False | `pendency` FK Pendencies; `student` FK User (`pendency_user`) |

### Regras de negócio
1. Pendência é configurada no formulário do recurso; as ações disponíveis são definidas por tipo de recurso via `initial["actions"]` (ex.: Link/Webpage só "view") (`pendencies/forms.py:34-35`, `links/views.py:80-81`).
2. `PendenciesForm` (recursos simples): se marcar data de início ou fim, `action` é obrigatória; data marcada exige valor; início exige fim e vice-versa; `begin_date <= end_date` (`pendencies/forms.py:62-99`).
3. Na criação, `begin_date` e `end_date` não podem ser anteriores a hoje (`pendencies/forms.py:104-114,134-144`).
4. `begin_date` e `end_date` devem estar dentro de [`subject.init_date`, `subject.end_date`] (`pendencies/forms.py:116-132,146-162`).
5. `PendenciesLimitedForm` (metas, questionário, boletim, webconferência, YouTube via formset): mesmas regras + `limit_date`; com `action`, início e fim são obrigatórios; `begin_date` e `end_date` <= `limit_date` (comparação por data); `limit_date` >= hoje na criação e dentro do período da disciplina (`pendencies/forms.py:207-372`).
6. Se o formulário pai enviar `limit_submission_date` (metas), início, fim e limite devem ser <= essa data (`pendencies/forms.py:374-410`).
7. Quantidade por recurso: 1 pendência nos recursos simples; formsets com até 3 (boletim, webconferência, metas, questionário) ou 1 (YouTube) (`bulletin/forms.py:169`, `webconference/forms.py:159`, `goals/forms.py:248-253`, `questionary/forms.py:268-273`, `youtube_video/forms.py:145-150`).
8. Pendência só é gravada se `action` não for vazia (`links/views.py:149`).
9. Resolução (cumprimento): ao gravar log com `component == "resources"` por usuário não-staff, busca pendência com `action == log.action`, `resource.id == context["<resource>_id"]` e recurso visível (`log/mixins.py:55-62`; idêntico em `log/decorators.py:57-64`).
10. Janela de resolução: se houver `limit_date` e `end_date`, só conta até `limit_date` (ou até `end_date` se for maior); sem `limit_date`, conta a qualquer tempo, mesmo após `end_date` (`log/mixins.py:64`).
11. Público que pode cumprir: usuário em `resource.students`, ou (`all_students` e inscrito na disciplina); participantes de grupo não contam (`log/mixins.py:65`).
12. Cumprimento é registrado uma única vez por estudante/pendência, com `done_date = agora` (`log/mixins.py:66-70`).
13. Atraso (`late=True`) somente se havia início e fim e o cumprimento ocorreu após `end_date` (até `limit_date`, se houver); antes do início ou dentro do prazo, `late=False` (`log/mixins.py:72-79`).
14. Geração de notificações (cron diário 05:30): seleciona pendências com `begin_date <= hoje`, recurso visível e (`end_date >= hoje` OU `limit_date >= hoje` OU `limit_date` nulo) (`notifications/utils.py:47-48`, `amadeus/settings.py:209`).
15. Destinatários: todos os estudantes da disciplina se `all_students`; senão `resource.students` + participantes de grupos do recurso (`notifications/utils.py:29-33`).
16. Não notifica o mesmo usuário/pendência duas vezes no mesmo dia; se o usuário definiu uma "meta" (data `meta`) na última notificação e hoje ainda é anterior a ela, pula (`notifications/utils.py:59-71`).
17. Só notifica quem não tem `PendencyDone` (`notifications/utils.py:76`).
18. Nível da notificação: 1 (padrão), 2 se havia meta anterior, 3 se já passou `end_date`, 4 se já passou `limit_date` (`notifications/utils.py:60-83`; rótulos "Type 1-A/1-B/2/3" em `notifications/models.py:28-36`).
19. Após gerar, envia push FCM ao primeiro dispositivo ativo de cada usuário com a contagem de notificações não vistas do dia (`notifications/utils.py:35-45,93`).
20. Cada execução do cron grava Log `notifications/cron` em nome do primeiro usuário staff; telas de pendências mostram a data da última atualização a partir desse log (`notifications/cron.py:39-47`, `notifications/views.py:118-121`).
21. Badges de pendência na disciplina contam notificações não vistas criadas hoje (`subjects/templatetags/subject_counter.py:44-53`).

### Fluxos/telas principais
- Sem telas próprias (`pendencies/views.py` vazio). Configuração embutida no CRUD de cada recurso; consulta nas telas de `notifications` (pendências da disciplina, histórico, definir meta).

### Integrações e tarefas agendadas
- `django_crontab`: `notifications.cron.notification_cron` às 05:30 diário; `django_cron`: `notifications.cron.Notify` a cada 1440 min (`amadeus/settings.py:206-211`, `notifications/cron.py:21-47`).
- Firebase Cloud Messaging (`fcm_django`).
- Admin Django (`pendencies/admin.py:20-27`); serializer para backup (`pendencies/serializers.py`).

### Observações para a reescrita
- `PendenciesLimitedForm` chama `add_error("begin_check")` / `add_error("end_check")`, campos inexistentes (os reais são `begin_date_check`/`end_date_check`) → `ValueError` (erro 500) quando há ação sem os checks marcados (`pendencies/forms.py:209,212`).
- Resolução usa `.order_by('-id').get()`: com 2+ pendências da mesma ação no mesmo recurso (permitido pelos formsets de até 3), lança `MultipleObjectsReturned` no momento do log (`log/mixins.py:59-62`).
- Divergência de público: grupos recebem notificação (regra 15) mas não conseguem cumprir (regra 11) → notificados indefinidamente.
- Pendência sem `begin_date` nunca gera notificação (filtro `begin_date__date__lte`), mas é resolvível.
- Dois agendadores configurados para a mesma tarefa (`CRON_CLASSES` e `CRONJOBS`); a deduplicação diária evita duplicatas mas é frágil.
- Lógica de resolução duplicada em `log/mixins.py` e `log/decorators.py`, acoplada ao formato do log (`component == "resources"`, chave `<resource>_id`).
- Código morto: `is_required` nunca é passado pelos chamadores; `pend_id` não usado; `print` em `pendencies/forms.py:173`. Não há modelo de "data de conclusão por pendência" fora de `PendencyDone`; sem unicidade no banco para (`pendency`, `student`).
- `push`: envia a um único dispositivo por usuário (`.first()`).

---

## news

### Propósito
Notícias institucionais globais (título, imagem de banner e conteúdo HTML), exibidas no carrossel da home e em lista própria.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `News` (`news/models.py:38`) | `title` CharField(200) **unique**; `slug` AutoSlug de `title`, unique; `image` ImageField `upload_to="news/"`, validador de MIME, blank=True no modelo; `content` Text (HTML); `create_date` auto_now_add | `creator` FK User null=True (`news_creator_user`) |

### Regras de negócio
1. Criar, editar e excluir notícia: somente `is_staff` (`news/views.py:93-96,137-140,223-226`).
2. Listar, buscar e visualizar: qualquer usuário autenticado (`news/views.py:26-79,169-209`); botões de gestão na lista só para staff (`news/templates/news/list.html:19,62,77`).
3. Título obrigatório e único (`news/models.py:39`, `news/forms.py:72-79`).
4. Imagem obrigatória no formulário (`news/forms.py:80-93`), máximo 10 MB (`news/forms.py:25,84-87`), MIME permitido: jpeg, png, gif (variações) (`news/models.py:22-35`).
5. Imagem é recortada pelas coordenadas x/y/width/height enviadas pelo cliente e redimensionada para 1200x400 (`news/forms.py:28-56`).
6. Conteúdo obrigatório, considerando o texto sem tags HTML (`news/forms.py:94-103`).
7. `creator` = usuário que criou; na edição é sobrescrito pelo usuário que editou (`news/views.py:99-101,143-145`).
8. Lista e busca ordenadas por `create_date` crescente, 10 por página (`news/views.py:66-71,175,197-199`).
9. Busca: termo vazio redireciona para a lista; casa título, username do criador ou data (icontains); se o termo for inteiro, também por ano/mês/dia de criação (`news/views.py:177-202`).
10. Home exibe todas as notícias no carrossel com link para a visualização (`subjects/views.py:132`, `subjects/templates/subjects/home.html:29-47`).
11. Logs: `news/view_new` (ao visualizar), `news/view_list_of_news`, `news/create`, `news/update`, `news/delete` (`news/views.py:26-250`).

### Fluxos/telas principais
- Configurações > Gerenciar notícias (`amadeus/templates/base.html:233`): lista, busca, criar, editar, remover; visualização individual; carrossel na home.

### Integrações e tarefas agendadas
- Nenhuma. Fixture de exemplo em `news/fixtures/news.json`. Admin Django (`news/admin.py`).

### Observações para a reescrita
- Log de exclusão é gravado ao abrir a confirmação (GET), não na exclusão efetiva (`news/views.py:238-248`).
- `VisualizeNews` usa `News.objects.get` → 500 para slug inexistente (`news/views.py:45`).
- `clean_title` grava o erro na chave `name` (campo inexistente) (`news/forms.py:75`).
- Recorte: na criação, o caminho da imagem ainda não contém `news/`, então o arquivo recortado é salvo e em seguida removido (`deletepath`), enquanto o arquivo original é o persistido pelo `save()` — recorte aparentemente perdido em uploads novos (`news/forms.py:53-60`); verificar em execução.
- `search.html` mostra botões de criar/editar/remover sem checar staff (views bloqueiam) (`news/templates/news/search.html:57,71-72`).
- Sem campo de publicação/expiração nem ordenação decrescente; `print` em `news/views.py:189`.
- Validação de MIME só ocorre se o arquivo tiver `content_type` (`news/models.py:33`).
