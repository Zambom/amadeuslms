# 04 - Avaliações, Metas, Entregas, Questionários e Boletim

Fonte: `/home/user/repos/amadeuslms` (Django 1.11). Caminhos relativos à raiz do repositório. `migrations/` e `locale/` foram ignorados.

## Contexto comum (aplica-se a goals, material_delivery, questionary e bulletin)

- Todos herdam de `topics.models.Resource` (multi-table inheritance, `topics/models.py:69-139`): `name` (≤200), `slug` (AutoSlug único global, a partir de `name`), `brief_description`, `show_window` (abrir em nova janela), `all_students` (default True), `visible` (default True), `order`, `topic` (FK Topic), `students` (M2M User), `groups` (M2M StudentsGroup), `tags` (M2M Tag), `create_date`, `last_update`. `_my_subclass` guarda o nome da subclasse em minúsculas (`topics/models.py:61-66`), e é usado para montar chaves de log/pendência (`<subclasse>_id`).
- Papéis (`amadeus/permissions.py`):
  - `has_subject_permissions(user, subject)` (linhas 76-86): staff, professor da disciplina ou coordenador da categoria. Daqui em diante, "professor".
  - `has_resource_permissions(user, resource)` (linhas 140+): professor; ou, se o recurso estiver visível (ou o tópico for repositório), aluno da disciplina quando `all_students`, aluno listado em `students` ou participante de algum grupo em `groups`.
- Pendências: o modelo `pendencies.Pendencies` (`action`, `begin_date`, `end_date`, `limit_date`, `resource`) e o `PendencyDone` (`student`, `done_date`, `late`). Uma pendência é marcada como cumprida em `log/mixins.py:55-81` sempre que um usuário não-staff gera um log com `component='resources'`, `action == pendency.action` e `context['<resource>_id'] == resource.id`. O usuário precisa estar em `resource.students` ou, se `all_students`, entre os alunos da disciplina (participantes de grupos não contam). `late=True` quando `end_date < agora <= limit_date`, ou quando `agora > end_date` e não há `limit_date` (linhas 73-79).
- Notificações de pendência: `notifications/utils.py:47-93` (cron `notifications.cron`, diariamente às 05:30, `amadeus/settings.py:209`) cria uma `Notification` por aluno e por pendência ativa ainda não cumprida. Os níveis são: 1 = normal, 2 = com meta (`meta`), 3 = após `end_date`, 4 = após `limit_date`.
- Padrão de tags: em todos os forms de recurso, o campo texto `tags` é dividido por vírgula. Tags inexistentes são criadas e as removidas são desassociadas (por exemplo, `goals/forms.py:174-201`).
- Relatórios ("StatisticsView" / `get_chart`): todos os recursos usam o mesmo algoritmo baseado em `log.Log`. A janela padrão são os últimos 30 dias. Com `?language=pt-br`, as datas vêm em `%d/%m/%Y %H:%M`; caso contrário, em `%m/%d/%Y %I:%M %p`. O "Realizado/Não realizado" é contado por e-mail distinto nos logs de ação relevantes, e o "não realizado" é calculado como `nº alunos - realizados`.
- "Enviar mensagem" (`SendMessage`): disponível em todos os recursos. Só o professor pode enviar. A mensagem vai pelo chat para os e-mails listados em `users[]`, com push via channels `Group("user-<id>")` e cria `ChatVisualizations(viewed=False)`.
- Backup/restore da disciplina (`subjects/views.py:975` `realize_backup`, `:1198` `realize_restore`) usa os `serializers.py` de cada app. A versão "Simple" leva só a estrutura; a "Complete" leva também alunos, grupos e logs. **Nenhum serializer exporta dados de resposta/entrega** (MyGoals, StudentDeliver/StudentMaterial/TeacherEvaluation, UserQuest/UserAnswer).

---

## goals

### Propósito
Define as "Metas do Tópico": o professor cadastra itens de meta com um percentual de referência (mínimo desejado), e cada aluno estabelece o próprio percentual para cada item até uma data limite. Junto com a submissão, o aluno pode relatar dificuldades, que são enviadas por chat aos professores. As metas alimentam o Boletim (`bulletin`).

### Modelo de dados
| Modelo | Campos relevantes (tipo, restrições) | Relações |
|---|---|---|
| `Goals` (`goals/models.py:23-54`) | `presentation` Text (blank, mas obrigatório no form); `init_date` DateTime (null/blank no modelo, obrigatório no form); `limit_submission_date` DateTime (null/blank no modelo, obrigatório no form) | herda `Resource` (1:1) |
| `GoalItem` (`goals/models.py:57-64`) | `description` Char(255) blank; `ref_value` Integer (obrigatório; "Minimum percentage desired", 0-100 só na UI); `order` PositiveSmallInt null; ordenação por `order` | FK `goal` → Goals (`item_goal`), CASCADE implícito |
| `MyGoals` (`goals/models.py:67-74`) | `value` Integer (obrigatório; 0-100 só na UI); `create_date` auto_now_add; `last_update` auto_now | FK `user` → User (`user_goals`); FK `item` → GoalItem (`mine_goals`). **Sem unique (user, item)** |

### Regras de negócio
1. Só o professor cria, edita e exclui a especificação de metas (`goals/views.py:866`, `:1039`, `:1199`).
2. Cada tópico tem no máximo uma especificação de metas: o form rejeita se já existir outro recurso `Goals` no tópico (`goals/forms.py:81-98`).
3. `presentation` é obrigatória e é validada sem as tags HTML (`goals/forms.py:78-101`).
4. Na criação, `init_date` não pode ser anterior a hoje. Em criação ou edição, deve ficar dentro de [`subject.init_date`, `subject.end_date`], comparando só a data (`goals/forms.py:105-131`). A data é obrigatória (`:130-131`).
5. Na criação, `limit_submission_date` não pode ser anterior a hoje. Deve ser ≥ `init_date` (comparando datas) e ficar dentro do período da disciplina. A data é obrigatória (`goals/forms.py:133-170`).
6. É obrigatório pelo menos um item de meta: o formset tem `min_num=1` e o primeiro form precisa de `description` (`goals/forms.py:222-234`, `:257-266`). Um item com `ref_value` diferente de zero exige `description` (`goals/forms.py:209-219`).
7. Itens com `description == ""` são descartados no salvamento. A ordem (`order`) é renumerada sequencialmente a partir de 1, na ordem do formset (`goals/views.py:946-955`, `:1107-1116`).
8. Na criação, `all_students` é forçado para True: a meta vale para todos os alunos da disciplina (`goals/views.py:927`). O `order` do recurso recebe `nº de recursos do tópico + 1` (`:925`).
9. Se o tópico for invisível e não for repositório, o recurso é salvo invisível (`goals/views.py:929-930`, `:1083-1084`).
10. Pendência automática: ao criar, é gerada uma `Pendencies(action="submit", begin_date=init_date, end_date=limit_submission_date, limit_date=limit_submission_date)` (`goals/views.py:934-941`). Ao editar, a primeira pendência do recurso é sincronizada com as novas datas, ou é criada se não existir (`:1088-1102`).
11. A pendência "submit" é cumprida pelo log `action="submit", resource="goals", context.goals_id`, gerado em `SubmitView`/`NewWindowSubmit.get_success_url` (`goals/views.py:663-695`, `:488-520`), pelo mecanismo do `LogMixin`.
12. Submissão (aluno): o acesso exige `has_resource_permissions`. Professores são redirecionados para a visualização. Se o aluno já tiver qualquer `MyGoals` dessa meta, é redirecionado para a visualização, o que impede uma segunda submissão (`goals/views.py:535-548`, `:362-375`).
13. Formulário de submissão: um form por `GoalItem`, com valor inicial = `ref_value` (`goals/views.py:559-564`). A UI usa um slider de 0 a 100% (`goals/templates/goals/_form_submit.html:36-40`). **O servidor não valida o intervalo nem exige valor ≥ `ref_value`** (`MyGoalsForm`, `goals/forms.py:237-245`).
14. **A submissão não verifica `init_date` nem `limit_submission_date`**: `SubmitView` e `NewWindowSubmit` não têm checagem de data (`goals/views.py:535-548`).
15. Alteração pelo estudante: `UpdateSubmit` só é permitido enquanto `limit_submission_date >= agora`. Depois disso, mostra o erro "The date limit ... has passed" e redireciona (`goals/views.py:723-731`). O botão "Update Goals" fica oculto quando `is_close` (limite < agora) (`goals/templatetags/goals_filters.py:93-97`, `goals/templates/goals/view.html:115-123`). A alteração gera o log `action="update", resource="my_goals"` (`goals/views.py:698-702`), que não cumpre pendência.
16. Dificuldades: se o campo `dificulties` vier preenchido na submissão ou na alteração, é enviada por chat a cada professor da disciplina a mensagem `"#Dificulty(ies) found in <meta>:<p>texto</p>"`, com notificação websocket, push (`sendChatPushNotification`) e `ChatVisualizations` (`goals/views.py:632-645`, `:784-797`; `goals/utils.py:46-84`).
17. Valores padrão automáticos (cron): `set_goals()` seleciona os `GoalItem` cuja meta tem `limit_submission_date` com **data == hoje**. Para cada aluno da disciplina (`subject_student`, ignorando `students`/`groups`) que ainda não tem `MyGoals` para o item, cria `MyGoals(value=ref_value)` via bulk_create (`goals/utils.py:33-44`). Agendamento: `django_cron` a cada 1440 min (`goals/cron.py:19-26`) e `django_crontab` `"0 0 * * *"` (`amadeus/settings.py:206-210`). Esses registros não geram log.
18. Visualização: o aluno vê os próprios `MyGoals`. O professor vê a lista de alunos da disciplina ordenada por `social_name, username`, inicialmente o primeiro, e escolhe outro aluno por POST `selected_student` (e-mail) (`goals/views.py:255-294`). Cada visualização gera o log `view` em `my_goals` (`:240-245`, `:337-343`).
19. Relatórios legados (`Reports`, `AnsweredReport`, `UnansweredReport`, `HistoryReport`): "respondeu" significa existir um Log `action="submit", resource="goals", context.goals_id` para o aluno. "Não respondeu" é `nº alunos - respondidos` (`goals/views.py:77-95`, `:164-181`). O histórico mostra todos os logs com `goals_id`, exceto `view_reports` (`:214-216`).
20. Relatório estatístico (`StatisticsView`): considera os logs `view` e `submit` no período. "Não visualizou" e "não submeteu" são listados por aluno (`goals/views.py:1340-1436`). O público é `goal.students` ou, se `all_students`, os alunos da disciplina (`:1336-1338`).
21. Exclusão: só o professor (`goals/views.py:1195-1202`). Os `GoalItem`/`MyGoals` caem em cascata (FK sem `on_delete` explícito, padrão CASCADE no Django 1.11).

### Fluxos/telas principais
- Professor: `goals:create/<topic_slug>`, depois `goals:update/<topic_slug>/<slug>`. A tela `goals:view` mostra as metas de um aluno escolhido num seletor. Há ainda `goals:get_chart` (relatório), `goals:send_message` e `goals:delete`.
- Aluno: `goals:submit` (ou `goals:window_submit` se `show_window`), com sliders e o campo "Há obstáculos às suas atividades?". Depois vêm `goals:view` (Meta mínima desejada vs. Meta estabelecida) e `goals:update_submit` até o prazo.
- `access_link`: `window_submit` se `show_window`, caso contrário `submit` (`goals/models.py:37-43`).

### Integrações e tarefas agendadas
- Cron `goals.cron.SetGoals` / `setgoals_cron` (regra 17).
- Chat, channels e push FCM para as dificuldades (regra 16).
- `bulletin` depende de `Goals`, `GoalItem` e `MyGoals` do mesmo tópico.
- Os templatetags `creation_date`/`update_date` leem as datas de submissão e alteração no `Log` (`goals/templatetags/goals_filters.py:47-63`), não no modelo.
- Backup: `SimpleGoalSerializer`/`CompleteGoalSerializer` (`goals/serializers.py`).

### Observações para a reescrita
- **Bug de permissão**: `Reports`, `AnsweredReport`, `UnansweredReport` e `HistoryReport` chamam `has_subject_permissions(request.user, goals)` passando o recurso, não a disciplina (`goals/views.py:72`, `:141`, `:187`, `:224`). Para quem não é staff, `goals.professor` não existe e a chamada gera AttributeError (500). Essas telas também não têm link em nenhum template, exceto `reports.html`: código praticamente morto, substituído por `get_chart`.
- O prazo de submissão inicial não é aplicado no servidor (regra 14). Só a alteração respeita o limite.
- O cron preenche os valores padrão às 00:00 do **dia** do prazo, antes do horário limite. A partir daí, `SubmitView` passa a redirecionar o aluno para a visualização, porque já existem `MyGoals`, e ele só consegue alterar via `update_submit`. Como esses registros não geram log `submit`, os relatórios e a pendência tratam o aluno como "não respondeu".
- Não há unique (user, item) em `MyGoals`, e a checagem de duplicidade é por "existe algum item" (regra 12). Itens adicionados depois que o aluno já submeteu nunca recebem valor dele (só o do cron, se o prazo for o dia corrente).
- `InlineGoalItemFormset` tem `can_delete=True`, mas as views não excluem `deleted_objects` e re-salvam todos os forms (`goals/views.py:1104-1116`). **Remover um item na edição não tem efeito.**
- `brodcast_dificulties` reaproveita a mesma instância `msg` para todos os professores (`goals/utils.py:47-62`). A partir do 2º professor, o `save()` vira UPDATE da mesma linha e troca o `talk`, então apenas a última conversa fica com a mensagem. O mesmo código está duplicado em `bulletin/utils.py`.
- `InlinePendenciesFormset` (`goals/forms.py:248-256`) e o JS de notificações em `_form.html:322-330` são código morto: as views usam pendência automática.
- A mensagem de erro de `init_date > subject.end_date` diz "after" em vez de "before" (`goals/forms.py:123-129`). Se `init_date` for nulo, `limit_submission_date.date() < init_date.date()` gera AttributeError (`:146`).
- Sem validação de 0-100 no servidor para `ref_value`/`value`. Também não há validação de que a meta do aluno seja ≥ a recomendada (a UI chama `ref_value` de "mínimo desejado", mas isso não é imposto).
- No restore (`goals/serializers.py:61-125`), `init_date` não é restaurado. Em `CompleteGoalSerializer`, a lógica está invertida (`if not u_exist.exists(): student = u_exist[0]`, `goals/serializers.py:217-218`), o que gera IndexError.
- `log_context = {}` é um atributo mutável de classe, compartilhado entre requisições e threads, em todas as views (padrão replicado em todos os apps).

---

## material_delivery

### Propósito
"Entrega de Material": o professor publica uma tarefa com apresentação, materiais de apoio e janela de entrega. Os alunos enviam arquivos e comentários dentro da janela. O professor avalia cada aluno com uma nota inteira de 0 a 100, comentário e arquivo, e pode exportar as notas da turma em XLS.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `MaterialDelivery` (`material_delivery/models.py:75-103`) | `presentation` Text (obrigatório no form); `data_ini` DateTime (blank no modelo, obrigatório no form); `data_end` DateTime (idem) | herda `Resource` |
| `SupportMaterial` (`:108-118`) | `file` FileField, `upload_to=material_delivery/deliver_<id>/support/`, validador de content-type, blank | FK `delivery` → MaterialDelivery (`support_materials`), null |
| `StudentDeliver` (`:120-126`) | registro "aluno × entrega" | FK `delivery` → MaterialDelivery (`student_deliver`), FK `student` → User (`studentdeliver_user`), ambos null. **Sem unique** |
| `StudentMaterial` (`:131-145`) | `commentary` Text (obrigatório no form); `file` FileField `material_delivery/students_materials/user_<id>/deliver_<id>/`, blank; `upload_date` auto_now_add; ordenação por `upload_date` | FK `deliver` → StudentDeliver (`material_deliver`) |
| `TeacherEvaluation` (`:150-165`) | `evaluation` PositiveSmallInt null ("Grade"); `commentary` Text; `file` FileField `material_delivery/teacher_evaluations/user_<id>/deliver_<id>/`; `is_updated` Bool (default False); `evaluation_date` auto_now | FK `deliver` → StudentDeliver (`student_deliver`), FK `teacher` → User. **Sem unique por deliver** |

Formatos aceitos (`valid_formats`, `material_delivery/models.py:22-68`): vídeo, áudio, imagem, Office/ODF, PDF, HTML, zip/rar e `application/octet-stream`. A validação usa o `content_type` informado pelo cliente (`:70-73`).

### Regras de negócio
1. Só o professor cria, edita, exclui, vê relatórios e envia mensagens (`material_delivery/views.py:209`, `:356`, `:496`, `:817`, `:1022`).
2. O nome deve ser único (sem acento, sem diferenciar maiúsculas) entre **todos os recursos de todos os tópicos da disciplina** (`material_delivery/forms.py:81-100`).
3. `presentation` é obrigatória após remover o HTML (`material_delivery/forms.py:102-104`).
4. `data_ini`: na criação, ≥ hoje (data local). Sempre dentro de [`subject.init_date`, `subject.end_date`]. É obrigatória (`material_delivery/forms.py:106-136`).
5. `data_end`: na criação, ≥ hoje. Dentro do período da disciplina. `data_end >= data_ini` comparando datetime completo. É obrigatória (`material_delivery/forms.py:138-174`).
6. Público: se nenhum aluno for selecionado em `students`, `all_students=True`; caso contrário, False (`material_delivery/views.py:253-256`, `:394-397`). `groups` também pode ser escolhido. As opções de alunos e grupos se limitam aos da disciplina (`forms.py:44-45`).
7. Tópico invisível e não repositório força recurso invisível (`views.py:258-259`, `:399-400`).
8. Pendência automática `action="submit"`, com `begin=data_ini`, `end=limit=data_end`, criada no create e sincronizada no update (`views.py:263-270`, `:404-418`). Ela é cumprida pelo log `submit` / `materialdelivery_id` gerado na entrega do aluno (`views.py:591-612`).
9. Materiais de apoio: arquivos de até 30 MB (`forms.py:207-233`). Formset com `min_num=1` (`forms.py:313-319`). Formulários sem arquivo são ignorados no create. No update, os sem arquivo são excluídos e os `deleted_objects` são removidos (`views.py:275-279`, `:423-433`).
10. Entrega do aluno (`StudentMaterialCreate`): exige `has_resource_permissions` (`views.py:549-550`). É recusada se `agora < data_ini` ("só pode ser acessado após ...") ou se `data_end < agora` ("só podia ser entregue até ...") (`views.py:552-557`). `commentary` é obrigatório; o arquivo é opcional e limitado a 30 MB (`forms.py:235-276`). Cada envio cria um novo `StudentMaterial`, sem limite de quantidade (`views.py:581-589`).
11. Na UI, o botão "Adicionar seu material" aparece apenas para quem não é professor e dentro da janela, calculada por `enable_upload` (`templatetags/filters.py:21-34`, `view.html:139-151`).
12. O `StudentDeliver` é criado sob demanda ao abrir a tela: pelo aluno, para si mesmo (`views.py:96-101`), ou pelo professor, para o aluno exibido ou selecionado (`views.py:89-94`, `:145-151`).
13. Avaliação (`TeacherEvaluate`): nota escolhida numa lista de inteiros de 100 a 0 (`forms.py:281`), mais comentário e arquivo opcionais (≤ 30 MB). Grava `teacher = request.user` (`views.py:669-678`). A UI mostra "Avaliar material" só ao professor e só se ainda não houver avaliação (`view.html:188-194`).
14. Reavaliação (`TeacherUpdateEvaluation`): substitui a nota e o comentário, define `is_updated=True` e grava `teacher = usuário atual` (`views.py:750-760`). A UI mostra "(Updated)" e a data `evaluation_date` (`_teacher_evaluation_view.html:68`).
15. Lista de alunos do professor: público do recurso (`all_students`: alunos da disciplina; caso contrário, `resource_students`), anotado com `has_delivered` (existe `StudentMaterial`), ordenado por entregou primeiro, depois `username` e `last_name` (`views.py:75-86`). O seletor agrupa em "Entregou material" e "Não entregou material" (`templatetags/filters.py:36-60`).
16. Resultado da turma (`class_results`) e planilha (`results_sheet`): para cada aluno do público, a nota é `TeacherEvaluation.first().evaluation` ou "-" se não houver avaliação (`views.py:1095-1126`, `:1129-1160`). O XLS tem a aba "Resultados do Recurso" e as colunas "Estudante" e "Nota", e é gravado em `material_delivery/sheets/xls/<slug>.xls` (`:1134-1173`).
17. Relatório estatístico: considera os logs `view` e `submit`. No histórico, guarda só a primeira visualização e a última submissão de cada aluno (`views.py:892-921`). Calcula as colunas "Visualizar" e "Submeter" (`:982-990`).

### Fluxos/telas principais
- Professor: `create/<topic_slug>`, depois `view/<slug>`. Nessa tela, escolhe um aluno, vê os materiais entregues, avalia ou reavalia (AJAX, JSON com HTML parcial) e usa a aba "Resultados da turma" (`results`) com download XLS (`download`). Há ainda `chart`, `send-message` e `delete`.
- Aluno: `view/<slug>` (ou `window_view.html` se `show_window`), com materiais de apoio, o botão de entrega (modal AJAX `submit_material/<deliver_pk>`), a lista dos próprios envios e a avaliação do professor quando houver.
- Modo "ver como aluno" do professor (sessão `<subject_slug>`): mostra um botão de entrega falso (`view.html:160-163`).

### Integrações e tarefas agendadas
- Pendências e notificações via `LogMixin` e `notifications` (seção comum).
- Chat e channels em `SendMessage`.
- `xlwt` para exportação.
- Backup: `material_delivery/serializers.py` (somente estrutura e materiais de apoio).
- Não tem cron próprio.

### Observações para a reescrita
- **IDOR e permissões fracas**: `StudentMaterialCreate`, `TeacherEvaluate` e `TeacherUpdateEvaluation` verificam apenas `has_resource_permissions` (`views.py:549`, `:644`, `:734`). Assim, **qualquer aluno com acesso ao recurso pode avaliar ou reavaliar entregas e enviar material no `StudentDeliver` de outro aluno** (não se confere `deliver.student == request.user`). `TeacherUpdateEvaluation` também não confere se a avaliação `pk` pertence ao `deliver`.
- `class_results` e `results_sheet` não têm login nem checagem de permissão (`views.py:1095`, `:1129`). As notas da turma ficam expostas a quem souber o slug.
- `SendMessage` usa `Conversation`, `TalkMessages`, `ChatVisualizations`, `textwrap`, `strip_tags` e `Group`, que **não estão importados** em `material_delivery/views.py` (imports nas linhas 12-49; uso nas linhas 1037-1077), o que gera NameError: a funcionalidade está quebrada. `Http404` também não está importado (`:1180`).
- Redirecionamento com typo `"subects:home"` (`views.py:110`) gera NoReverseMatch (500) quando o usuário não tem acesso.
- Não há unique em `StudentDeliver(delivery, student)` nem em `TeacherEvaluation(deliver)`. Os resultados usam `.first()` sem ordenação explícita.
- `enable_upload` (UI) compara por data e hora de forma diferente da checagem do servidor. A UI pode ocultar o botão em casos-limite em que o servidor aceitaria, e vice-versa.
- O XLS é gravado em diretório do código-fonte (`BASE_DIR/material_delivery/sheets/xls`) e lido por caminho relativo ao CWD (`views.py:1162-1182`). Há condição de corrida entre requisições.
- `valid_formats` inclui `application/octet-stream` e a validação confia no content-type do cliente.
- `line["student"] = student.fullname` sem parênteses (`views.py:1112`). Funciona só porque o template chama o callable.
- O restore de alunos tem a lógica invertida (`material_delivery/serializers.py:249-250`).

---

## questionary

### Propósito
Questionário de múltipla escolha montado por **sorteio** a partir do Banco de Questões da disciplina. O professor define combinações de categorias (tags) e o número de questões de cada uma. Cada aluno recebe um sorteio próprio, fixado no primeiro acesso, e responde questão a questão via AJAX. A correção é automática (acertos e % de acerto).

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Questionary` (`questionary/models.py:23-55`) | `presentation` Text blank; `data_ini` DateTime (obrigatório); `data_end` DateTime (obrigatório) | herda `Resource` |
| `Specification` (`:57-60`) | `n_questions` PositiveSmallInt null | FK `questionary` (`spec_questionary`); M2M `categories` → Tag (`questionary_categories`, blank=False) |
| `UserQuest` (`:62-66`) | `data_ini` auto_now_add; `last_update` auto_now_add (atualizado manualmente) | FK `questionary` (`userquest_questionary`), FK `student` → User. **Sem unique** |
| `UserAnswer` (`:68-74`) | `is_correct` Bool (default False); `order` PositiveSmallInt; `created_at` auto_now_add | FK `user_quest` (`useranswer_userquest`); FK `question` → banco_questoes.Question; FK `answer` → banco_questoes.Alternative (null = não respondida) |

### Regras de negócio
1. Só o professor cria, edita, exclui, vê relatórios e envia mensagens (`questionary/views.py:360`, `:550`, `:714`, `:902`, `:1136`).
2. Pré-condição de criação: o Banco de Questões da disciplina precisa ter ao menos uma questão. Caso contrário, aparece o erro "The questions database is empty..." e o usuário é redirecionado (`views.py:363-375`).
3. O nome deve ser único entre todos os recursos de todos os tópicos da disciplina (`questionary/forms.py:84-103`).
4. Datas: `data_ini` e `data_end` são obrigatórias. Na criação, ≥ hoje (`datetime.today()`). Devem ficar dentro do período da disciplina, e `data_end >= data_ini` (`forms.py:105-171`).
5. Público: sem alunos selecionados, `all_students=True`; caso contrário, False (`views.py:431-434`, `:600-603`). Tópico invisível e não repositório força recurso invisível (`:436-437`, `:605-606`).
6. Pendência automática `action="finish"`, com `begin=data_ini`, `end=limit=data_end` (`views.py:441-448`). Ela é sincronizada no update (`:610-624`).
7. Especificações: no mínimo uma (`min_num=1`), e o primeiro form precisa de `n_questions` (`forms.py:253-265`, `:277-286`). Se houver categorias sem `n_questions`, o form dá erro (`forms.py:236-240`). As categorias selecionáveis são as tags usadas em questões da disciplina (`forms.py:218-220`). Especificações sem `n_questions` são salvas e em seguida apagadas (`views.py:453-457`).
8. Contagem disponível (UI, `countQuestions`): `COUNT(DISTINCT question_id)` das questões da disciplina cujo conjunto de tags **contém todas** as categorias escolhidas (operador `<@` do Postgres) (`views.py:752-767`). O resultado alimenta o select de `n_questions` no form.
9. **Sorteio** (primeiro acesso do aluno, `views.py:150-196`): cria um `UserQuest`. Para cada especificação, em ordem, seleciona as questões da disciplina que têm todas as categorias da especificação (`cats <@ array_agg(tags da questão)`) e **não foram sorteadas em especificações anteriores** (`NOT question_id = any(q_ids)`). Embaralha (`random.shuffle`) e pega as primeiras `n_questions` (`:156-174`). As questões sorteadas recebem `order` 1..N embaralhada (`:178-190`) e são gravadas como `UserAnswer` com `answer=NULL` (`:192`). Se houver menos questões do que `n_questions`, sorteia as que existirem, sem aviso.
10. O sorteio é fixo: acessos posteriores reutilizam o `UserQuest` existente (`views.py:141-148`). Alterações posteriores nas especificações não afetam alunos que já abriram o questionário.
11. As alternativas são reembaralhadas a cada renderização (filtro `shuffle`, `templatetags/alternatives_filter.py:27-31`, `view.html:149`).
12. Antes de `data_ini`, quem não é professor é bloqueado com "só pode ser respondido após ..." e redirecionado para a disciplina (`views.py:248-271`). **Não há bloqueio após `data_end` no acesso**: o aluno abre o questionário (e o sorteio é criado) mesmo com o prazo vencido.
13. Prévia do professor em "ver como aluno": faz um sorteio em memória, sem persistir e sem embaralhar a ordem, já que o shuffle está comentado (`views.py:79-120`). O contador de respondidas e corretas fica em 0 (`:302-304`).
14. Resposta (`answer`, POST AJAX): grava `UserAnswer.answer` e define `is_correct = Alternative.is_correct` no momento da resposta (`views.py:789-792`). Atualiza `UserQuest.last_update`. **A resposta pode ser alterada quantas vezes quiser**: não há checagem de prazo nem de dono no servidor.
15. Na UI, os radios ficam desabilitados para o professor e depois de `data_end`. O gabarito (ícones de certo e errado) e o "Questões corretas: X de N" só aparecem ao aluno após `data_end`; ao professor, sempre (`templatetags/alternatives_filter.py:33-57`, `view.html:126-133`, `:152-161`).
16. Logs de progresso: na primeira resposta (nenhuma resposta anterior), grava o log `start`. Sempre que, depois de gravar, não restam questões sem resposta, grava o log `finish`, inclusive a cada re-resposta posterior (`views.py:778-835`). O decorator também grava o log `answer`, com contexto `is_correct` e `time_to_answer` (`:770`, `:800-810`).
17. Pendência "finish" (lógica própria, `views.py:837-873`): há uma pendência com `action == log.action`, `begin_date <= hoje` e recurso visível. Se `begin <= agora` e (`agora <= end_date` ou `agora <= limit_date`), e o aluno estiver no público, cria `PendencyDone`. `late=True` só quando `end < agora <= limit`. Como `limit_date == end_date` (regra 6), na prática a pendência nunca fica atrasada e não é cumprida depois do prazo.
18. **Cálculo de nota** (`class_results`, `views.py:1210-1260`; `results_sheet`, `:1263-1347`):
    - `number_questions = Σ spec.n_questions` (configurado, não o sorteado) (`:1216-1217`).
    - `answered = nº de UserAnswer com answer não nulo`; `correct = nº de UserAnswer com is_correct=True` (`:1236-1237`).
    - `percentage = (correct / number_questions) * 100` se `correct > 0`, senão `0` (divisão real do Python 3, sem arredondamento no servidor) (`:1239-1242`).
    - Se `answered <= 0`, total, respondidas e corretas são exibidas como "-", mas `percentage` continua sendo exibido (0) (`:1244-1253`).
    - Na UI, o percentual é formatado com `toFixed(2)` (`_results.html:42-54`). No XLS, aparece como `str(percentage) + "%"`, sem arredondar (`views.py:1314`).
    - Colunas do XLS (aba "Resultados do Questionário"): Estudante, Total de Questões, Questões Respondidas, Questões Corretas, % Acerto (`:1282-1287`).
19. Relatório estatístico: considera os logs `view`, `start` e `finish`. Calcula as colunas "Visualizar", "Iniciar" e "Finalizar" com contagem de distintos (`views.py:961-1102`).

### Fluxos/telas principais
- Professor: `create/<topic_slug>`, que tem form de especificações com contagem AJAX (`count_questions/`). Em `view/<slug>`, há seletor de aluno, respostas com gabarito e a aba "Resultados da turma" (`results/`) com XLS (`download/`). Há ainda `chart/`, `send-message/` e `delete/`.
- Aluno: `view/<slug>` (ou `window_view/<slug>/window`), com cabeçalho "Iniciado em" e "Última atualização", contagem de respondidas e as questões com radios. Cada clique chama `answer/` (`view.html:239-248`).

### Integrações e tarefas agendadas
- Depende de `banco_questoes` (Question, Alternative, Tag) e de SQL bruto específico do PostgreSQL (`array_agg`, `<@`, `any`) (`views.py:89`, `:162`, `:761`).
- Pendências, notificações, chat e channels, `xlwt`.
- Backup: `questionary/serializers.py` (estrutura e especificações; sem UserQuest e UserAnswer).
- Não tem cron.

### Observações para a reescrita
- **`answer` não valida o dono** (qualquer usuário logado pode responder o `UserAnswer` de outro pelo id), **não valida prazo** (`data_end` só é aplicado no HTML) e **não valida se a alternativa pertence à questão** (`views.py:771-792`).
- `class_results` e `results_sheet` não exigem login nem permissão (`views.py:1210`, `:1263`). `countQuestions` também não. `Http404` não está importado (`:1336`).
- O percentual usa o total configurado, não o efetivamente sorteado (regra 18). Se o banco tiver menos questões que o configurado, a nota máxima fica abaixo de 100%.
- `SpecificationForm.clean` compara `n_questions == "0"` com um inteiro (`forms.py:242`), então a validação nunca dispara. O servidor não verifica se há questões suficientes.
- Com uma única questão, a primeira resposta grava só `start`, nunca `finish` (regra 16), e a pendência "finish" não é cumprida até que o aluno re-responda.
- `time_to_answer = UserAnswer.created_at - Question.created_at` (`views.py:803-805`) mede o intervalo entre o cadastro da questão e o sorteio, não o tempo de resposta. O log usa a chave `question_id` com o id do **questionário** (`:801`).
- `is_correct` é gravado no momento da resposta. Se o professor corrigir o gabarito no banco, as respostas antigas não são recalculadas.
- `InlineSpecificationFormset` tem `can_delete=True`, mas as views re-salvam todos os forms (`views.py:629-633`), então a exclusão de especificação não tem efeito. `InlinePendenciesFormset` é importado e não é usado.
- `.get()` sobre o filtro de pendências (`views.py:845`) e no `LogMixin` gera `MultipleObjectsReturned` se houver mais de uma pendência com a mesma ação.
- Não há unique em `UserQuest(questionary, student)`, e `.get()` falha se houver duplicata (corrida em acessos simultâneos).
- Os filtros de prazo usam `datetime.today()` ingênuo contra datetime com fuso (`alternatives_filter.py:37-55`; `forms.py:107`).
- Excluir uma questão ou alternativa do banco apaga em cascata as respostas dos alunos (`UserAnswer`, FK sem `on_delete`).
- Model `Questionary.filename` referencia `self.file`, que não existe (`models.py:32-34`): código morto.

---

## banco_questoes

### Propósito
Banco de Questões por disciplina: cadastro de questões de múltipla escolha com enunciado, imagem opcional, categorias (tags) e exatamente 4 alternativas, das quais uma é correta. É a fonte dos sorteios de `questionary`. URL namespace `questions_database`.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Question` (`banco_questoes/models.py:25-37`) | `enunciado` Text (obrigatório no form); `question_img` Image `questions/`, validador de content-type (jpeg/png/gif); `created_at` auto_now_add | M2M `categories` → Tag (`question_categories`, blank=False); FK `subject` → Subject (`question_subject`), null |
| `Alternative` (`:39-50`) | `content` Text (obrigatório); `alt_img` Image `questions/alternatives`; `is_correct` Bool (default False) | FK `question` → Question (`alt_question`), null |

### Regras de negócio
1. Todas as operações exigem `has_subject_permissions` sobre a disciplina da URL. Na exclusão, a disciplina considerada é a da questão (`banco_questoes/views.py:26-33`, `:76-83`, `:197-204`, `:288-295`).
2. Listagem paginada de 10 em 10. A busca `?search=a,b` filtra questões com **qualquer** das categorias (`categories__name__in`) (`views.py:23`, `:35-49`).
3. `enunciado` é obrigatório (`forms.py:46-54`). `categories` é obrigatório: texto separado por vírgulas, com tags criadas sob demanda e removidas quando retiradas (`forms.py:56-66`, `:76-102`).
4. Exatamente 4 alternativas (`extra=4, min_num=4, max_num=4`, com validação) (`forms.py:127`).
5. As alternativas não podem ter conteúdo repetido (`forms.py:145-152`).
6. Exatamente uma alternativa correta: erro "Only one alternative must be correct" se houver mais de uma (`forms.py:154-158`) e "You must provide the correct answer" se não houver nenhuma (`:163-164`).
7. Imagens são redimensionadas (`utils.image.image_resize`) após o upload na criação (`views.py:139-150`). Na edição, não são.
8. "Replicar" (`replicate/<question_id>/<slug>`): abre o formulário de criação pré-preenchido com enunciado, imagem, categorias e as alternativas da questão de origem. O log usa `action="replicate"` com `replicated_question_id` (`views.py:85-112`).
9. Na criação e na edição, a questão é vinculada à disciplina da URL (`views.py:132-137`, `:233-238`).
10. Logs: `component=resource="questions_database"`, com ações `create`, `replicate`, `update` e `delete`.
11. No restore de backup, questões com o mesmo `enunciado` na mesma disciplina são ignoradas, o que funciona como deduplicação (`serializers.py:117`).

### Fluxos/telas principais
- `questions_database:index/<subject_slug>` (lista, busca por categorias, total). Depois, `create/<subject_slug>`, `update/<pk>/<subject_slug>`, `replicate/<id>/<subject_slug>` e `delete/<pk>`. `templates/banco_questoes/update.html` está vazio; a edição usa `create.html`.

### Integrações e tarefas agendadas
- Consumido por `questionary` (sorteio por categorias, SQL Postgres).
- Backup e restore com imagens em zip (`banco_questoes/serializers.py`).
- Não tem cron.

### Observações para a reescrita
- **IDOR**: update e replicate validam a permissão sobre a disciplina da URL, mas carregam a questão por `pk` sem conferir se ela pertence a essa disciplina. Em `form_valid`, `subject` é reatribuído (`views.py:236`), então um professor de outra disciplina consegue editar ou "mover" questões alheias.
- `validate_img_extension` usa `ValidationError` sem importá-lo (`models.py:13-23`), o que gera NameError (500) com imagem de tipo inválido.
- `clean_file` em `QuestionForm` e `AlternativeForm` nunca é chamado, porque os campos se chamam `question_img` e `alt_img` (`forms.py:34-44`, `:107-117`). O limite de 10 MB não é aplicado.
- A busca por categorias usa OR e não tem `distinct()`, então pode duplicar resultados. O sorteio do questionário, ao contrário, usa AND (todas as categorias).
- Na exclusão de questão ou alternativa, a cascata apaga `UserAnswer` (histórico de respostas dos alunos). Alterar `is_correct` não recalcula respostas já dadas.
- `AlternativeSerializer.validate` usa `data["question_img"]` ao renomear a imagem da alternativa (`serializers.py:44`), o que gera KeyError. A extração de zip usa nomes vindos do arquivo, com risco de path traversal.
- `log_context` de classe compartilhado: `replicated_question_id` "vaza" para criações seguintes.

---

## bulletin

### Propósito
"Boletim do Tópico": painel individual que cruza as metas do tópico (`goals`) com os resultados alcançados, carregados pelo professor numa planilha. Mostra o percentual de metas atingidas, a tabela por meta com cores e o gráfico de 6 "indicadores relevantes" (resultado do aluno vs. mediana dos aprovados vs. máximo), vindos de uma segunda planilha. O aluno pode enviar dificuldades aos professores.

### Modelo de dados
| Modelo | Campos relevantes | Relações |
|---|---|---|
| `Bulletin` (`bulletin/models.py:31-56`) | `content` Text blank; `file_content` FileField `bulletin/goals` (planilha de metas alcançadas; obrigatória na criação); `indicators` FileField `bulletin/indicators`, null (planilha de indicadores; obrigatória na criação). Validador de content-type: xlsx, xls, ods, csv (`:21-29`) | herda `Resource` |

### Regras de negócio
1. Criação (`bulletin/views.py:468-512`), nesta ordem:
   - (a) o tópico precisa ter `Goals`, senão aparece o erro "has no goals" (`:472-482`);
   - (b) o prazo das metas precisa ter terminado: bloqueia se `goals.limit_submission_date.date() > hoje` (`:484-498`);
   - (c) só um boletim por tópico (`:500-507`);
   - (d) só depois disso é verificado `has_subject_permissions` (`:509-510`).
   Editar, excluir, ver relatórios e enviar mensagens exigem professor (`:836`, `:1013`, `:1068`, `:1243`).
2. Nome único entre todos os recursos da disciplina (`bulletin/forms.py:58-74`).
3. As duas planilhas são obrigatórias na criação e opcionais na edição. Cada uma tem limite de **1 MB** (`forms.py:30`, `:77-109`).
4. `all_students=True` sempre (`views.py:575`). Tópico invisível e não repositório força recurso invisível (`:577-578`, `:914-915`).
5. Pendência **opcional** pelo `PendenciesForm`, com ação limitada a "view" ("Visualizar") e datas de início e fim. Ela só é salva se a ação for informada (`views.py:523-525`, `:582-586`, `:919-923`). Validações de data em `pendencies/forms.py:60-165`: início ≤ fim, datas dentro do período da disciplina e ambas obrigatórias quando qualquer uma é marcada. A pendência é cumprida pelo log `view` do boletim (LogMixin, contexto `bulletin_id`).
6. **Modelo da planilha de metas** (gerado ao abrir as telas de criação e edição, `create_excel_file`, `views.py:683-714`): aba "Bulletin". A linha 0 traz "ID do Usuário", "Usuário" e a descrição de cada `GoalItem`, ordenados por `id`. Há uma linha por aluno da disciplina, ordenada por `id`. O arquivo é gravado em `bulletin/sheets/xls/<goals.slug>.xls` e baixado por `download_file/<goals.slug>` (`:663-680`).
7. **Leitura das metas alcançadas** (`read_excel_file`, `views.py:717-747`): usa a primeira aba e ignora a linha 0. Encontra a linha com `int(col0) == aluno.id` e lê `alcance = int(col[2..2+qtd-1])`, onde `qtd` é o nº de itens de meta. Se o aluno não for encontrado, `alcance = [0]*qtd`.
8. **Média da turma por meta** (`views.py:738-741`): para cada coluna `b` de 2 até `ncols-1`, `media = int(sum(col_values(b, 1, nrows))) // (nrows - 1)`, ou seja, a soma de todas as linhas de dados dividida (divisão inteira, com piso) pelo nº de linhas de dados. Se não houver colunas, as médias são `[0]*qtd`.
9. **Meta estabelecida** (`views.py:394-416` e `:197-219`): lê os `MyGoals` do aluno para cada `GoalItem` do tópico. Se o aluno não tiver `MyGoals` para algum item (avaliado pelo último item iterado), todas as "estabelecidas" passam a ser iguais à "desejada" (`ref_value`). Caso contrário, `estabelecida[x] = MyGoals[x].value`, pareando itens ordenados por `GoalItem.id` com `MyGoals` ordenados por `MyGoals.id`.
10. **Meta atingida e percentual** (`views.py:429-440`): o item conta como atendido se `alcancada >= desejada` **ou** `alcancada >= estabelecida`. `percent = int(100 * atendidas / qtd_metas)` (`calcula_porcentagem`, `:815-816`, com truncamento). O percentual é exibido num gráfico de rosca "Metas alcançadas" (`view.html:277-282`).
11. **Cor do resultado por meta** (`bulletin/templates/bulletin/view.html:131-151`):
    - Amarelo, "Meta alcançada! Atenção: resultado abaixo da recomendação do professor": `alcancada < desejada` e `alcancada >= estabelecida`.
    - Amarelo, "abaixo da sua meta inicial": `alcancada >= desejada` e `alcancada < estabelecida`.
    - Verde, "Meta alcançada!": `alcancada >= desejada` e `alcancada >= estabelecida`, ou `alcancada == 100`.
    - Vermelho, "Meta não alcançada": `alcancada < desejada` e `alcancada < estabelecida`.
    A tabela exibe Descrição, Recomendação do professor (`desejada`%), Média da turma (`media`%), Sua meta (`estabelecida`%) e Seu resultado (`alcancada`%).
12. **Planilha de indicadores** (`read_excel_file_indicators`, `views.py:750-812`), com layout fixo:
    - Linha 0, colunas 2-7: títulos dos 6 indicadores.
    - Demais linhas: col 0 = id do usuário; colunas 2-7 = valores inteiros dos 6 indicadores; **col 8 = flag (1 = incluir no cálculo de referência, "aprovado")**.
    - Para cada indicador, `máximo = max(valores das linhas com flag == 1)` e `mediana = round(statistics.median(valores das linhas com flag == 1), 1)`.
    - `resultados` = valores das colunas 2-7 da linha do aluno, ou `[0]*6` se não encontrado.
    O gráfico mostra o "Seu resultado", "Nível acima da mediana aprovada" e "Nível abaixo da mediana aprovada" (`view.html:164-176`, `:416-445`).
13. Visualização: o aluno vê o próprio boletim. O professor vê o primeiro aluno da disciplina (ordenado por `social_name, username`) ou o escolhido por POST `selected_student` (`views.py:383-392`, `:293-296`). Cada renderização gera o log `view`.
14. Dificuldades (só para quem não é professor): o POST `difficulties` não vazio envia a mensagem `"#Dificulty(ies) found in <boletim>:<p>…</p>"` por chat a todos os professores da disciplina (`bulletin/utils.py:31-68`) e grava o log `send_difficulties`. Texto vazio gera o erro "You should inform some difficulty" (`views.py:297-344`). Abrir o modal de dificuldades grava o log `access_difficulties_modal` (`views.py:1200-1220`).
15. Relatório estatístico: só considera os logs `view` (`views.py:1123-1129`) e calcula a coluna "Visualizar".

### Fluxos/telas principais
- Professor: `bulletin:create/<topic_slug>`, onde baixa o modelo da planilha (gerado na hora), preenche e envia junto com a planilha de indicadores. Depois vêm `bulletin:view` (seletor de aluno), `update`, `chart`, `send-message` e `delete`.
- Aluno: `bulletin:view` (ou `window_view`), com rosca de % de metas atingidas, tabela de metas com cores, gráfico de 6 indicadores e modal "Há obstruções às suas atividades?".

### Integrações e tarefas agendadas
- Depende de `goals` (Goals, GoalItem, MyGoals) do mesmo tópico, de `xlrd`/`xlwt` e de `statistics.median`.
- Chat, channels e push FCM (dificuldades). Pendências e notificações.
- d3.js para os gráficos (`bulletin/static/js/d3.v3.min.js`).
- Backup: `bulletin/serializers.py` (inclui as duas planilhas no zip, `subjects/views.py:1016-1031`).
- Não tem cron.

### Observações para a reescrita
- **`download_file` não tem autenticação nem permissão** (`views.py:663-680`). Qualquer pessoa que saiba o slug da meta baixa a planilha com **id e nome de todos os alunos** da disciplina. `Http404` não está importado (`:669`). Planilhas geradas estão **versionadas no repositório** (`bulletin/sheets/xls/*.xls`, por exemplo `objetivos.xls` com cabeçalho "ID do Usuário", "Usuário"…) e podem conter dados pessoais.
- O modelo da planilha é regravado em disco a cada GET das telas de criação e edição, num diretório do código-fonte. A leitura usa caminho relativo ao CWD.
- Leitura frágil: células vazias ou não numéricas geram ValueError/TypeError (`int(linha[x])`, `sum(col_values)`). Sem nenhuma linha com flag 1, `max([])` gera ValueError. Se `nrows == 1`, há ZeroDivisionError na média. Se a meta não tiver itens, há ZeroDivisionError no percentual. Se não houver alunos, `students.first()` é None. Qualquer erro derruba a tela (500).
- A média da turma inclui linhas de alunos sem resultado (valor 0) e todas as colunas a partir da 2, inclusive colunas extras além dos itens de meta.
- O pareamento meta ↔ planilha é posicional: coluna 2+i corresponde ao i-ésimo `GoalItem` por `id`. Adicionar ou remover itens depois de gerar a planilha desalinha os dados. O pareamento `MyGoals` ↔ `GoalItem` por ordem de `id` (regra 9) também é frágil. Se faltar `MyGoals` num item que não seja o último, ocorre IndexError.
- `Goals.objects.get(topic=topic)` sem tratamento: se a meta for excluída depois de criado o boletim, todas as telas dão 500.
- `CreateView.dispatch` verifica permissão por último e usa `request.META["HTTP_REFERER"]` (KeyError se o cabeçalho estiver ausente).
- `print(difficulties)` em produção (`views.py:99`). `brodcast_dificulties` tem o mesmo bug de reaproveitamento de `msg` descrito em goals.
- O indicador tem exatamente 6 colunas fixas no código e no template.
- O restore de alunos tem a lógica invertida (`bulletin/serializers.py:314-315`).
