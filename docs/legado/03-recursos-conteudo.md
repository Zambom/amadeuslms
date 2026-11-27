# 03 - Recursos de conteúdo (file_link, links, pdf_file, webpage, youtube_video, webconference, h5p)

Fonte: `/home/user/repos/amadeuslms` (Django 1.11). Caminhos relativos à raiz do repositório. Migrations e locale ignorados.
Convenção: "professor" = quem passa em `has_subject_permissions` (staff, professor da disciplina ou coordenador da categoria); "estudante" = matriculado em `Subject.students`.

---

## Resource (base comum)

### Propósito
Modelo concreto (herança multi-tabela) do qual todos os recursos de um tópico herdam. Guarda nome, visibilidade, restrição por estudantes/grupos, tags e ordem dentro do `Topic`.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `KnowsChild` (abstrato) | `_my_subclass` CharField(200), preenchido no `save()` com o nome da classe filha em minúsculas (`topics/models.py:51-66`) | - |
| `Resource` (`topics/models.py:69-139`) | `name` CharField(200); `slug` AutoSlug(name) **único global**; `brief_description` Text blank; `show_window` Bool default False; `all_students` Bool default True; `visible` Bool default True; `order` PositiveSmallInt null; `create_date` auto_now_add; `last_update` auto_now. Ordenação por `order` | FK `topic` -> Topic (null, related `resource_topic`); M2M `students` -> User; M2M `groups` -> StudentsGroup; M2M `tags` -> Tag |
| `Topic` (contexto) | `repository` Bool, `visible` Bool, `order` (`topics/models.py:24-43`) | FK `subject` |

Métodos polimórficos (`@always_as_child`): `access_link`, `update_link`, `delete_link`, `delete_message`, `get_data_ini`, `get_data_end` (este último par só é sobrescrito por H5P) (`topics/models.py:108-139`).

### Regras de negócio (comuns a todos os apps, implementadas de forma copiada em cada app)
1. Criar/editar/excluir/relatório/enviar mensagem exige `has_subject_permissions`: staff, professor da disciplina ou coordenador da categoria; caso contrário redireciona para `subjects:home` (`amadeus/permissions.py:76-86`; ex. `file_link/views.py:127,284,446,501,653`).
2. Acesso de leitura (`has_resource_permissions`, `amadeus/permissions.py:140-156`): professor sempre; estudante somente se `resource.visible` **ou** `topic.repository`, e então se (a) `all_students` e é aluno da disciplina, ou (b) está em `resource.students`, ou (c) participa de algum grupo em `resource.groups`.
3. Na criação/edição, `all_students` é **sobrescrito** pelo servidor: `True` se nenhum estudante individual foi selecionado, `False` caso contrário (o checkbox do formulário é ignorado; grupos não entram na conta) (ex. `file_link/views.py:195-198,362-365`).
4. Se o tópico não é visível e não é repositório, o recurso é forçado a `visible=False` (ex. `file_link/views.py:200-201,367-368`).
5. `order` = quantidade de recursos do tópico + 1 na criação (ex. `file_link/views.py:193`).
6. Nome único por disciplina entre **todos os tipos de recurso** de todos os tópicos, comparação case-insensitive e sem acento (`name__unaccent__iexact`), excluindo o próprio na edição (ex. `file_link/forms.py:57-73`).
7. Tags: texto livre separado por vírgulas; tags inexistentes são criadas globalmente em `Tag`; tags removidas do texto são desvinculadas (ex. `file_link/forms.py:92-119`).
8. Lista de estudantes selecionáveis = `subject.students`; grupos selecionáveis = `subject.group_subject` (ex. `file_link/forms.py:39-40`).
9. Pendência opcional (`PendenciesForm`, `pendencies/forms.py:27-164`) no create/update de file_link, links, pdf_file, webpage, youtube_video, com ação única "view"; só é salva se `action != ""` (ex. `file_link/views.py:205-209`). Validações: datas exigem a ação; início e fim exigidos em par; início <= fim; na criação nenhuma data anterior a hoje; datas dentro de `subject.init_date`..`subject.end_date`.
10. Toda visualização/criação/edição/exclusão/relatório/envio gera `Log` (component="resources", action, resource=<tipo>, context JSON com ids/nomes/slugs de categoria, disciplina, tópico e recurso) via `LogMixin.createLog` (`log/mixins.py:28-53`).
11. Conclusão de pendência: ao gravar log de recurso de usuário não-staff, busca `Pendencies` com mesma `action`, mesmo recurso e recurso visível; se dentro da janela e o usuário está em `resource.students` ou (`all_students` e aluno da disciplina), cria `PendencyDone` uma única vez; `late=True` se feito após `end_date` (até `limit_date` se houver) (`log/mixins.py:55-80`). Membros de grupo **não** são considerados.
12. Relatório (StatisticsView, só professor): período padrão últimos 30 dias, ou `init_date`/`end_date` via GET no formato `%d/%m/%Y %H:%M` (pt-br) ou `%m/%d/%Y %I:%M %p`; público = `resource.students` ou todos os alunos se `all_students`; mostra quem realizou/não realizou cada ação e histórico com grupos do aluno (ex. `file_link/views.py:535-630`).
13. "Enviar mensagem" (SendMessage, só professor): recebe `users[]` (e-mails separados por vírgula), cria/reutiliza `Conversation`, cria `TalkMessages` (texto obrigatório após strip_tags, imagem opcional <= 10 MB, `webpage/forms.py:115-142`), cria `ChatVisualizations(viewed=False)` e envia notificação em tempo real via Channels `Group("user-<id>")`; sem destinatários retorna HTTP 404 "No user selected!" (ex. `file_link/views.py:658-716`).
14. Modo "ver como estudante": `request.session[<subject.slug>]` vira `studentView` no contexto e só esconde o menu de edição no template (ex. `webpage/views.py:74`; `webpage/templates/webpages/view.html:58`).
15. Telas de visualização exibem atalho para o mural do recurso (`mural:resource_view`) com contador (ex. `webpage/templates/webpages/view.html:67-70`).
16. Tempo de permanência: algumas views gravam `session["log_id"]`; o `TimeSpentMiddleware` preenche `timestamp_end` no próximo request não-AJAX e fecha logs com `timestamp_end == "-1"` (`log/middleware.py:14-51`).
17. Backup/restauração de disciplina usa serializers `Simple*` (sem estudantes/grupos) e `Complete*` (com estudantes, grupos e logs) de cada app (`subjects/views.py:1093-1107`); na importação o recurso é ignorado se já existir recurso com mesmo nome na disciplina; o tópico é reutilizado por nome ou criado; arquivos são extraídos do zip para `MEDIA_ROOT` (renomeados com timestamp se já existirem); pendências são recriadas (ex. `file_link/serializers.py:47-141`).

### Observações para a reescrita
- `log_context = {}` é atributo de **classe** mutável compartilhado entre requisições/threads em todas as views (ex. `file_link/views.py:55`).
- `clean_*` retornam a classe `ValueError` em vez de levantar `ValidationError` (padrão em todos os forms, ex. `file_link/forms.py:71`).
- Tags: comparação `prev.name in tags` sem `strip()` (`file_link/forms.py:103`) faz remover e re-adicionar tags; campo vazio cria uma `Tag` de nome "".
- Restrição só por grupo não funciona: se nenhum aluno individual for marcado, `all_students` vira True (regra 3) e o recurso fica aberto a toda a disciplina.
- `log_decorator` (usado por youtube finish, webconference participating/finish, h5p start/finish) referencia variável inexistente `actor` (`log/decorators.py:67-71`): quando existe pendência da mesma ação dentro da janela, a requisição quebra com `NameError` e o `PendencyDone` nunca é criado.
- `pendency.get()` após `filter(...).order_by('-id')` quebra se houver mais de uma pendência (`log/mixins.py:62`).
- SendMessage: `image != ""` é sempre verdadeiro (image é None) e `" ".join(_("[Photo]"))` gera "[ P h o t o ]" (ex. `file_link/views.py:679-680`); não valida se destinatários pertencem à disciplina.
- Exclusão via `DeleteView` genérico não apaga arquivos do disco.
- Uploads servidos por `/uploads/` apenas com `DEBUG` (`amadeus/urls.py:64-65`); em produção depende do servidor web (sem checagem de permissão).

---

## file_link

### Propósito
Arquivo para download (documentos Office/ODF, PDF, imagens, HTML) anexado a um tópico.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `FileLink(Resource)` (`file_link/models.py:38-62`) | `file_content` FileField blank=True, `upload_to='files/'`, validador de MIME | herda Resource |

### Regras de negócio
1. MIME aceitos (pelo `content_type` enviado pelo navegador): jpeg/png (e variantes citrix/x-png), docx, xlsx, ppsx, pptx, xls, html, doc, odp, ods, odt, pdf, ppt (`file_link/models.py:21-36`).
2. Tamanho máximo 10 MB (`file_link/forms.py:26,75-83`).
3. Arquivo obrigatório na criação, opcional na edição (mantém o anterior) (`file_link/forms.py:85-88`).
4. Campos editáveis: name, file_content, brief_description, all_students, students, groups, visible, tags; `show_window` não é editável (`file_link/forms.py:46`).
5. Mensagem de nome duplicado: "This subject already has a file link with this name" (`file_link/forms.py:69`).
6. Acesso (`download`) exige login e `has_resource_permissions` (`file_link/views.py:62-69`).
7. Se o arquivo não existe no disco, 404 (`file_link/views.py:75-76`).
8. Download forçado (`Content-Type: application/force-download`, `Content-Disposition: attachment`) (`file_link/views.py:78-85`).
9. Cada download gera log action="view", resource="filelink" (pode concluir pendência "view") (`file_link/views.py:87-106`).
10. Pendência opcional "Visualize" no create/update (`file_link/views.py:141-143,205-209`).
11. Após criar, redireciona à disciplina com mensagem de sucesso (`file_link/views.py:248-263`).
12. Relatório conta quem baixou (log "view") no período (`file_link/views.py:556-620`).

### Fluxos/telas principais
Criar (`create/<topic_slug>`), editar (`update/<topic_slug>/<slug>`), excluir (modal `resources/delete.html`), baixar (`download/<slug>`), relatório (`chart/<slug>`), enviar mensagem (`send-message/<slug>`) (`file_link/urls.py:18-24`).

### Integrações externas
Nenhuma.

### Observações para a reescrita
- Validação de tipo confia no MIME do cliente; a mensagem lista extensões mas a checagem é por MIME (`file_link/models.py:33-36`).
- Arquivo lido inteiro em memória e `filename` não escapado no header (`file_link/views.py:78,83`).
- `MEDIA_ROOT/files/` é compartilhado com pdf_file.

---

## links

### Propósito
Link para site externo; o acesso registra a visualização e redireciona para a URL.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Link(Resource)` (`links/models.py:25-46`) | `link_url` CharField(250) obrigatório | herda Resource |

### Regras de negócio
1. URL obrigatória (`links/forms.py:47`).
2. Se a URL não começa com "h", prefixa `https://` (`links/forms.py:85`); valida com a lib `validators.url`, erro "Invalid URL" (`links/forms.py:86-88`).
3. `show_window` é sempre forçado a True no create e no update (`links/views.py:142,403`).
4. Campos: name, link_url, brief_description, all_students, students, groups, visible, tags (`links/forms.py:51`).
5. Acesso (`view/<slug>`) grava log "view"/"link" e faz redirect HTTP para `link_url` (`links/views.py:267-296`).
6. O acesso **não exige login nem permissão** (`RedirectUrl` só herda `LogMixin`, `links/views.py:267`); o log só é gravado se autenticado (`log/mixins.py:29`).
7. Pendência opcional "Visualize" (`links/views.py:80-82,146-150`).
8. Após criar, redireciona para a página do tópico (`links/views.py:201-207`).
9. Exclusão usa template próprio `links/delete.html` (`links/views.py:219`).
10. Relatório conta quem acessou (log "view", contexto `link_id`) (`links/views.py:531-537`).

### Fluxos/telas principais
Criar, editar, excluir, acessar (redirect), relatório, enviar mensagem (`links/urls.py:19-25`).

### Integrações externas
Sites externos arbitrários (redirect).

### Observações para a reescrita
- Open redirect / acesso sem autenticação a qualquer link pelo slug (regra 6).
- Update loga `log_resource="links"` (plural) enquanto view/stats usam "link" (`links/views.py:303`).
- Prefixo `https://` falha para domínios iniciados por "h" sem esquema (ex. "home.com" não recebe prefixo e é rejeitado) (`links/forms.py:85`).
- `MAX_UPLOAD_SIZE` e labels `end_view`/`end_view_date` são código morto (`links/forms.py:30,54-55`).

---

## pdf_file

### Propósito
PDF exibido dentro do ambiente (visualizador embutido) ou aberto diretamente em nova janela.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `PDFFile(Resource)` (`pdf_file/models.py:30-54`) | `file` FileField obrigatório, `upload_to='files/'`, validador MIME | herda Resource |

### Regras de negócio
1. Somente MIME `application/pdf` (`pdf_file/models.py:21-28`).
2. Tamanho máximo 10 MB (`pdf_file/forms.py:26,97-107`).
3. Arquivo obrigatório na criação (`pdf_file/forms.py:109-112`).
4. Campos: name, file, brief_description, show_window, all_students, students, groups, visible, tags (`pdf_file/forms.py:47-56`).
5. Visualização exige login e (permissão de disciplina ou `has_resource_permissions`) (`pdf_file/views.py:55-65`).
6. Arquivo ausente no disco -> 404 (`pdf_file/views.py:105-106`).
7. `show_window=True`: responde o PDF cru (`application/pdf`); senão renderiza página com `<object>` e fallback Google Docs Viewer (`pdf_file/views.py:108-120`; `pdf_file/templates/pdf_file/view.html:74-75`).
8. Visualização gera log "view"/"pdffile" (pendência "view") (`pdf_file/views.py:91-97`).
9. Pendência opcional "Visualize" (`pdf_file/views.py:153-155,217-221`).
10. Após criar redireciona ao tópico (`pdf_file/views.py:273-279`).
11. Relatório conta logs "view" com `pdffile_id` (`pdf_file/views.py:573-576`).

### Fluxos/telas principais
Criar, editar, excluir, visualizar (`view/<slug>`), relatório, enviar mensagem (`pdf_file/urls.py:19-24`).

### Integrações externas
Google Docs Viewer (`docs.google.com/gview`) recebe a URL absoluta do arquivo (`pdf_file/templates/pdf_file/view.html:75`).

### Observações para a reescrita
- PDF exposto ao Google e embutido via URL pública de `/uploads/`.
- Log (e conclusão de pendência) é gravado em `get_context_data` antes de verificar se o arquivo existe (`pdf_file/views.py:91 vs 105`).
- Inconsistência de `log_resource`: "pdffile" (view/create/update/send) vs "pdf_file" (delete/stats) (`pdf_file/views.py:448,505`).

---

## webpage

### Propósito
Página HTML criada pelo professor no editor e exibida dentro do ambiente ou em nova janela.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Webpage(Resource)` (`webpage/models.py:19-42`) | `content` TextField blank=True | herda Resource |

### Regras de negócio
1. Conteúdo obrigatório: inválido se vazio após `strip_tags` (`webpage/forms.py:75-84`).
2. Campos: name, content, brief_description, all_students, students, groups, show_window, visible, tags (`webpage/forms.py:45`).
3. `access_link` aponta para `window_view` se `show_window`, senão `view` (`webpage/models.py:29-33`).
4. Visualização (ambas as rotas) exige login e `has_resource_permissions` (`webpage/views.py:62-69,116-123`).
5. Conteúdo renderizado sem escape (`autoescape off` / `|safe`) (`webpage/templates/webpages/view.html:76-78`; `webpage/templates/webpages/window_view.html:13`).
6. Visualização gera log "view"/"webpage" e grava `session["log_id"]` para medir tempo de permanência (`webpage/views.py:90-98,148-156`).
7. Pendência opcional "Visualize" (`webpage/views.py:192,212`).
8. Após criar/editar: se `show_window`, volta para a disciplina e grava `session["resources"]["new_page_url"]` para o front abrir a nova janela; senão vai para a página do recurso (`webpage/views.py:309-322`).
9. Relatório conta logs "view" com `webpage_id` (`webpage/views.py:624-627`).

### Fluxos/telas principais
Criar, editar, excluir, ver embutido (`view/`), ver em nova janela (`window_view/`), relatório, enviar mensagem (`webpage/urls.py:18-25`).

### Integrações externas
Nenhuma.

### Observações para a reescrita
- XSS armazenado: HTML do professor é renderizado cru para alunos (regra 5).
- `session["log_id"] = Log.objects.latest("id").id` é condição de corrida (pode pegar log de outro usuário) (`webpage/views.py:98`).
- `FormModalMessage` (formulário de chat) mora neste app e é reutilizado pelos demais.

---

## youtube_video

### Propósito
Vídeo do YouTube incorporado via IFrame API, com registro de reprodução (watch) e término (finish).

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `YTVideo(Resource)` (`youtube_video/models.py:20-55`) | `url` CharField(250) | herda Resource |

### Regras de negócio
1. URL: prefixa `https://` se não começa com "h"; aceita apenas `http(s)://www.youtube.com/` ou `http(s)://youtu.be/`; rejeita se `requests.get(url)` retornar 404 (`youtube_video/forms.py:101-110`).
2. URLs `youtu.be` são convertidas para `www.youtube.com/embed/...` ao salvar (`youtube_video/forms.py:111-112`).
3. Embed: se a URL não contém "embed", usa o valor do primeiro parâmetro de query (`v=`) para montar `https://www.youtube.com/embed/<id>` (`youtube_video/models.py:47-55`).
4. Campos: name, url, brief_description, all_students, students, groups, show_window, visible, tags (`youtube_video/forms.py:56-65`).
5. Visualização exige login e `has_resource_permissions` (`youtube_video/views.py:64-71,130-137`).
6. Abrir a página grava **dois** logs: "view" e "watch" (este com `timestamp_start`), e guarda o último em `session["log_id"]` (`youtube_video/views.py:94-112,162-180`).
7. Player (JS): ao PLAYING chama `watch?action=open` (cria log "watch" com `timestamp_start` e `timestamp_end="-1"`), a cada 60 s simula mousemove (keep-alive de sessão), em PAUSED/ENDED chama `watch?action=close` (preenche `timestamp_end`), e em ENDED chama `finish` (log "finish") (`amadeus/static/js/ytvideo.js:28-80`; `youtube_video/views.py:577-629`; `log/decorators.py:91-136`).
8. Pendência opcional apenas com ação "view" (`youtube_video/views.py:216,234`).
9. Após criar/editar segue a regra de nova janela do webpage (`youtube_video/views.py:333-341`).
10. Relatório mostra três colunas: visualizou, assistiu (watch), finalizou (finish) (`youtube_video/views.py:703-707,822-824`).

### Fluxos/telas principais
Criar, editar, excluir, ver embutido, ver em nova janela, endpoints AJAX `watch/<slug>` e `finish/<slug>`, relatório, enviar mensagem (`youtube_video/urls.py:18-27`).

### Integrações externas
YouTube IFrame Player API (`https://www.youtube.com/player_api`, `amadeus/static/js/ytvideo.js:15`); requisição HTTP ao YouTube na validação do formulário (`youtube_video/forms.py:108`).

### Observações para a reescrita
- Endpoints `watch`/`finish` não exigem login nem verificam permissão (`youtube_video/views.py:577-629`); `log_decorator_ajax` lança `UnboundLocalError` se `action` não for open/close ou usuário anônimo (`log/decorators.py:91-140`).
- O log "watch" é criado ao simplesmente abrir a página (regra 6), inflando o relatório de "assistiu".
- `get_embed_url` quebra (`IndexError`) para URLs sem "=" (ex. `/shorts/ID`, `/live/ID`) (`youtube_video/models.py:49-53`).
- `requests.get` sem timeout dentro da validação (`youtube_video/forms.py:108`).
- `InlinePendenciesFormset` importado mas não usado (`youtube_video/forms.py:145-153`, `youtube_video/views.py:31`).

---

## webconference

### Propósito
Sala de webconferência Jitsi Meet agendada (início/fim) dentro de um tópico, com pendência automática de participação.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `Webconference(Resource)` (`webconference/models.py:33-59`) | `jitsi_slug` AutoSlug(name) único, null, gerado por `slugify_jitsi` = 6 caracteres aleatórios `[a-zA-Z0-9]` + "-" + nome normalizado; `presentation` Text blank; `start` DateTime obrigatório; `end` DateTime obrigatório | herda Resource |
| `ConferenceSettings` (`webconference/models.py:61-69`) | `domain` CharField(100) obrigatório (servidor Jitsi) | singleton de fato (`.last()`) |

### Regras de negócio
1. Campos: name, presentation, start, end, brief_description, all_students, students, groups, show_window, visible, tags (`webconference/forms.py:51`).
2. `start <= end` (`webconference/forms.py:84-86`).
3. Na criação, `start` e `end` não podem ser anteriores a hoje (`webconference/forms.py:89-90,99-100`).
4. `start` e `end` dentro do período da disciplina (`init_date`..`end_date`) (`webconference/forms.py:92-96,102-106`).
5. Nome duplicado na disciplina gera erro (`webconference/forms.py:73-80`).
6. Na criação é criada automaticamente `Pendencies(action="participate", begin_date=start, end_date=end, limit_date=end)` (`webconference/views.py:377-384`); no update a pendência é atualizada (ou criada) com as novas datas (`webconference/views.py:516-530`). Não há formulário de pendência manual.
7. Visualização (`view`/`window_view`) exige login e `has_resource_permissions`; log "view" com `webconference_view` e `session["log_id"]` (`webconference/views.py:254-295`).
8. Botão "Participar" só aparece se `agora + 10 min > start - 3 h` (antecipação de 10 min e ajuste fixo UTC-3); não há verificação do fim (`webconference/templatetags/access_conference.py:18-24`; `webconference/templates/webconference/view.html:86-94`).
9. Entrar na sala (`conference/<slug>[/window]`) exige login e `has_resource_permissions`, sem checar horário no servidor; grava log "initwebconference" com `webconference_init` (`webconference/views.py:122-183`).
10. Nome da sala = `jitsi_slug` (ou o slug do recurso se nulo) (`webconference/views.py:149-152`).
11. Domínio Jitsi = `ConferenceSettings.objects.last().domain`, padrão `meet.jit.si` se não configurado (`webconference/views.py:158-161`).
12. No cliente, o Jitsi recebe nome, e-mail e URL do avatar do usuário (`webconference/templates/webconference/jitsi.html:98-101`).
13. A cada 20 min o cliente chama `participating` (log "participating" com `webconference_online`) (`webconference/templates/webconference/jitsi.html:117-130`; `webconference/views.py:188-208`).
14. Ao sair (`videoConferenceLeft`) chama `finish` (log action "participate", que é a ação da pendência) e redireciona para a página do recurso (`webconference/templates/webconference/jitsi.html:102-116`; `webconference/views.py:211-238`).
15. Configuração do domínio só para staff (`StaffuserRequiredMixin`), link no menu de administração (`webconference/views.py:652-680`; `amadeus/templates/base.html:250`).
16. Relatório: visualizou ("view"), iniciou ("initwebconference"), participando ("participating") (`webconference/views.py:753-760`).
17. Pós-criação/edição segue regra de nova janela (`webconference/views.py:435-450`).

### Fluxos/telas principais
Criar/editar (com datas), página do recurso com apresentação e horários, sala Jitsi embutida ou em nova janela, configurações globais (staff), relatório, enviar mensagem (`webconference/urls.py:19-30`).

### Integrações externas
Jitsi Meet External API: script sempre carregado de `https://meet.jit.si/external_api.js` (`webconference/templates/webconference/jitsi.html:21`; `window_jitsi.html:27`), conectando ao domínio configurado. Sem JWT/moderação/senha.

### Observações para a reescrita
- **Pendência "participate" nunca é concluída**: `finish` passa por `log_decorator`, que dá `NameError` (`actor`) quando a pendência está na janela (`log/decorators.py:67`), logo a requisição retorna 500 e o redirect do cliente falha.
- `participating` é chamado com `slug = name_room` (jitsi_slug) mas a view busca `Webconference` por `slug` -> 404, então o log "participating" praticamente nunca é gravado (`jitsi.html:122` vs `webconference/views.py:190`).
- Controle de horário só no template, com fuso hard-coded (-3 h) e sem limite de fim; acesso direto à URL da sala ignora horário.
- Script do Jitsi fixo em meet.jit.si mesmo com domínio próprio.
- Salas antigas sem `jitsi_slug` usam o slug do recurso (nome previsível); salas Jitsi públicas sem autenticação.
- `WebConferenceUpdateForm.clean_start` é no-op (`webconference/forms.py:139-142`); `InlinePendenciesFormset` importado e não usado (`webconference/forms.py:159`).
- `finish` registra "participate" e `participating` registra "participating": duas ações distintas para conceitos próximos; o relatório ignora "participate".

---

## h5p

### Propósito
Upload de pacotes `.h5p` (conteúdo interativo), exibição no ambiente via biblioteca H5P embarcada, registro de início/fim de interação e da nota (score/maxScore) por estudante, com relatório e planilha de resultados.

### Modelo de dados
| modelo | campos relevantes | relações |
|---|---|---|
| `H5P(Resource)` (`h5p/models.py:206-244`) | `file` FileField `upload_to='h5p_resource/'` obrigatório; `data_ini` DateTime; `data_end` DateTime | FK `h5p_resource` -> h5p_contents (null) |
| `UserScores` (`h5p/models.py:246-251`) | `max_score` Decimal(5,2); `score` Decimal(5,2); `interaction_date` auto_now_add | FK `h5p_component` -> H5P (null); FK `student` -> User (null) |
| `h5p_contents` (`h5p/models.py:101-135`) | `content_id` PK; `title`; `json_contents`; `embed_type`; `disable`; `main_library_id`; `content_type`; `author`; `license`; `filtered`; `slug` | ids soltos (sem FK) |
| `h5p_libraries`, `h5p_libraries_libraries`, `h5p_libraries_languages`, `h5p_contents_libraries` (`h5p/models.py:21-99`) | metadados de bibliotecas H5P instaladas e dependências | ids soltos |
| `h5p_points` (`h5p/models.py:137-156`) | `content_id`, `uid`, `started`, `finished`, `points`, `max_points`; unique (content_id, uid) | não usado pelas views do Amadeus |
| `h5p_content_user_data`, `h5p_events`, `h5p_counters` (`h5p/models.py:158-204`) | estado do usuário, eventos e contadores do plugin | uso interno do plugin |

### Regras de negócio
1. Campos: name, file, data_ini, data_end, brief_description, all_students, students, groups, show_window, visible, tags (`h5p/forms.py:74-85`).
2. Upload: arquivo gravado em `MEDIA_ROOT/h5pp/tmp/`, validado pelo validador H5P (extensão `.h5p`, zip, `h5p.json`, bibliotecas, whitelist de extensões); inválido -> "The uploaded file was not a valid h5p package." (`h5p/forms.py:32-42,98-105`; `h5p/base_plugin/library/classes.py:142-160`).
3. Whitelist de arquivos de conteúdo: json, imagens, fontes, áudio/vídeo, txt, pdf, Office/ODF, xml, csv, swf, md etc.; bibliotecas podem adicionalmente conter js/css (`h5p/base_plugin/classes.py:35-36,432-441`).
4. Pacote válido é imediatamente instalado (`h5pInsert`/`savePackage`, autor = username, título = nome do recurso) **durante a validação do form** (`h5p/forms.py:107-120`).
5. Qualquer usuário que cria H5P pode instalar/atualizar bibliotecas (`mayUpdateLibraries` sempre True) (`h5p/base_plugin/classes.py:189-191`).
6. O recurso é ligado ao `h5p_contents` de maior `content_id` (o último inserido) (`h5p/views.py:168-173,274-279`).
7. `data_ini` e `data_end` obrigatórios; na criação não anteriores a hoje; dentro do período da disciplina; `data_end >= data_ini` (`h5p/forms.py:147-213`).
8. Nome duplicado na disciplina gera erro (`h5p/forms.py:126-145`).
9. Criação gera automaticamente `Pendencies(action="finish", begin=data_ini, end=data_end, limit=data_end)`; update atualiza/cria (`h5p/views.py:177-184,283-297`).
10. Visualização exige login e `has_resource_permissions`; usa `h5p/window_view.html` se `show_window`; carrega o conteúdo (`h5pLoad`/`includeH5p`) e grava log "view" com `timestamp_start` e `session["log_id"]` (`h5p/views.py:62-120`). As datas `data_ini/data_end` **não** restringem o acesso.
11. Início: no primeiro evento xAPI com verbo "interacted", o cliente chama `startContent/<slug>` (log "start") uma vez por carregamento (`h5p/templates/h5p/view.html:155-168`; `h5p/views.py:892-909`).
12. Término/nota: o core H5P faz POST em `finishContent/` (`setFinished`) com `contentId`, `score`, `maxScore`; se o usuário **não** é professor da disciplina, cria um novo `UserScores` a cada envio; grava log "finish" (`h5p/base_plugin/module.py:283-285`; `h5p/views.py:862-890`).
13. Aba "Class Results" (só exibida a professores no template): lista todas as tentativas de `UserScores` (aluno, total = max_score, corretas = score, % = score/max_score*100) e alunos sem tentativa com "-" e 0% (`h5p/templates/h5p/view.html:110-121`; `h5p/views.py:720-773`).
14. Download de planilha XLS "Resultados do H5P" com as mesmas colunas (`h5p/views.py:776-860`).
15. Público dos resultados = alunos da disciplina se `all_students`, senão `resource.students` (`h5p/views.py:725-732`).
16. Exclusão apaga também o `h5p_contents` vinculado (`h5p/views.py:371`).
17. Relatório: visualizou ("view"), iniciou ("start"), finalizou ("finish") (`h5p/views.py:474-478,603-605`).
18. Configurações do player: URLs de AJAX/`setFinished`, frequência de salvamento de estado `H5P_SAVE`, `postUserStatistics` para usuário com id (`h5p/base_plugin/module.py:277-290`).

### Fluxos/telas principais
Criar/editar (upload `.h5p` + datas), visualizar (embutido ou nova janela), abas "Atividade" e "Resultados da turma", download XLS, relatório, enviar mensagem (`h5p/urls.py:18-33`).

### Integrações externas
Biblioteca/plugin H5P (port Python em `h5p/base_plugin/`), eventos xAPI no navegador (`H5P.externalDispatcher`), `xlwt` para XLS.

### Observações para a reescrita
- **Resultados sem autenticação**: `class_results` e `results_sheet` não têm login nem checagem de permissão (expõem nomes e notas) (`h5p/views.py:720,776`).
- `contentFinish` é `@csrf_exempt`, sem login/permissão, aceita nota enviada pelo cliente; usuário anônimo quebra; pendência "finish" dispara o `NameError` do `log_decorator`, então a pendência H5P nunca é concluída e a resposta vira 500 (`h5p/views.py:862-874`; `log/decorators.py:67`).
- `contentStart` sem checagem de permissão (`h5p/views.py:892-894`).
- Redirect com typo `"subects:home"` -> `NoReverseMatch` quando o aluno não tem permissão (`h5p/views.py:67`).
- `access_link` aponta para `h5p:window_view`, rota inexistente (`h5p/models.py:224-227` vs `h5p/urls.py`) -> erro quando `show_window=True`.
- Vínculo com "último content_id" é condição de corrida; instalação ocorre no `clean()` mesmo se o form falhar depois (conteúdo órfão).
- `MAX_UPLOAD_SIZE` declarado e não usado (sem limite de tamanho) (`h5p/forms.py:45`); `zipf.extractall` sem sanitização de caminho (`h5p/base_plugin/library/classes.py:156-158`); diretório temporário único compartilhado.
- Bibliotecas com js/css enviadas por professores rodam no navegador dos alunos (XSS por design + regra 5).
- `settings.H5P_URL`, `H5P_SAVE`, `BASE_URL`, `H5P_DEV_MODE` não estão definidos no repositório (`amadeus/settings.py`, `amadeus/local_settings.py`); dependem de configuração externa.
- Rotas `ajax`/`contentUserData` configuradas no player não existem em `h5p/urls.py`; estado do usuário não é persistido.
- `results_sheet` grava em `BASE_DIR/h5p/sheets/xls/` e relê por caminho relativo ao CWD; `Http404` não importado (`h5p/views.py:831-849`).
- Exclusão quebra se `h5p_resource` for nulo (`h5p/views.py:371`); `h5p_contents.get_absolute_url` usa `reverse` não importado (`h5p/models.py:134-135`).
- `h5p_points` e o fluxo `h5pSetFinished` do plugin não são usados; a nota "oficial" é `UserScores`, com múltiplas tentativas e sem regra de qual vale.
