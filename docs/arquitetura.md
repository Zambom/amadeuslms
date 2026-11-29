# Arquitetura

## Visão geral

```
navegador ──HTML/HTMX──┐
                       ├──> Django (gunicorn) ──> PostgreSQL
app/integração ──REST──┘          │
                                  └──> Redis (cache; futuramente canais e filas)
```

- **Monólito modular**: um único projeto Django, com um app por domínio em `amadeus/`.
- **Duas interfaces sobre as mesmas regras**: telas server-side (templates + HTMX) e
  API REST em `/api/v1/`. As regras de negócio ficam em `models.py`/`services*.py`
  e são chamadas pelas duas, nunca duplicadas em views ou serializers.
- **Autorização sempre no servidor**: templates só escondem botões; quem decide é a
  view, a permissão da API ou o serviço.

## Estrutura de pastas

```
config/            settings, rotas raiz, rotas da API, wsgi/asgi
amadeus/
  core/            catálogo de configurações (system_config), base comum, saúde, permissões base
  access/          catálogo de permissões, papéis, vínculos, verificação de acesso, telas de papéis e usuários
  accounts/        usuário (login por e-mail), perfil, senha, API de usuários
  audit/           registro de ações (auditoria e base dos indicadores), API de consulta, expurgo
templates/         templates globais (base, login, perfil)
static/            CSS (com tokens de tema), JS (HTMX), imagens
docker/            Dockerfile e entrypoint
docs/              documentação; docs/legado = inventário da v1
```

## Decisões (ADRs resumidos)

| # | Decisão | Motivo |
|---|---|---|
| 1 | Reescrita em branch `next` a partir da `master`, com o código antigo removido no primeiro commit | Histórico preservado; `master` intacta como referência |
| 2 | Banco novo, sem migração de dados da v1 | Definido pelo time; schema livre para corrigir problemas de modelagem |
| 3 | Django 5.2 LTS (suporte até abril/2028) | Menos upgrades obrigatórios; migração futura para 6.2 LTS |
| 4 | Templates + HTMX em vez de SPA | Um único deploy, menos código JS; a API REST atende integrações e mobile |
| 5 | Sem Elasticsearch; logs e indicadores no PostgreSQL | A v1 usava o Elastic só para agregações de log que viram `GROUP BY` com colunas indexadas (ver `docs/legado/05-comunicacao-analytics.md`) |
| 6 | Usuário customizado desde a primeira migração, autenticação por e-mail sem diferenciar maiúsculas | Mudar o modelo de usuário depois é caro |
| 7 | Papéis configuráveis com escopo (sistema, categoria, disciplina) e permissões declaradas em código por cada app; os vínculos (coordenador, professor, estudante, suporte) passam a ser atribuições de papel. Ver [Papéis e permissões](#papéis-e-permissões). Revisão de 28/11/2026 (antes: papéis derivados de M2M fixos, como na v1) | Na v1 as regras eram fixas em `amadeus/permissions.py` e só duas flags eram configuráveis; agora a instituição cria papéis (tutor, monitor, secretaria) sem mudar código |
| 8 | Configurações do sistema em tabela chave-valor (`core.Setting`) com catálogo tipado em código: cada app declara as suas em `<app>/sysconfig.py`. Substitui `security.Security`, com nomes positivos (`accounts.allow_signup` em vez de `allow_register` invertido) | Módulos novos adicionam configurações sem migração nem acoplamento ao `core`; tipo, padrão e validação continuam garantidos pelo catálogo |
| 9 | API: autenticação por sessão ou token; identidade sempre do token | Na v1 a API confiava no campo `email` do corpo |
| 10 | Configuração por variáveis de ambiente (django-environ), sem `local_settings.py` | 12-factor; nada de segredo versionado |
| 11 | uv + `uv.lock` | Instalação reprodutível e rápida, inclusive no Docker |
| 12 | Tokens de tema em variáveis CSS (`static/css/app.css`) | Base para o novo sistema de temas |
| 13 | Controle de acesso próprio (catálogo + backend de autenticação do Django), sem django-guardian nem django-rules | O guardian dá permissão por objeto e usuário, mas não papel por escopo hierárquico; o rules não guarda nada no banco. O padrão segue o catálogo de configurações |
| 14 | `is_superuser` vira acesso de emergência (criado só por `createsuperuser`, passa por cima de todas as permissões, não aparece nas telas); `is_staff` só libera o Django admin; o "administrador do sistema" é o papel Administrador | Separa a conta de recuperação do papel do dia a dia, que passa a ser configurável |

## Configurações do sistema

Configurações que o administrador altera em tempo de execução (não confundir com as
variáveis de ambiente de `config/settings.py`).

- **Catálogo em código**: cada app declara as suas em `<app>/sysconfig.py`, com chave
  `<app>.<nome>`, campo de formulário Django (define tipo e validação), padrão, rótulo
  e ajuda. O `core` carrega todos os `sysconfig.py` na inicialização.
- **Valores no banco**: `core.Setting` (`key`, `value` em JSON, `updated_at`,
  `updated_by`) só tem linhas para configurações já alteradas; as demais usam o padrão.
- **Acesso**: sempre por `amadeus.core.system_config` (`get`, `all_values`, `set_value`,
  `set_many`). Leitura em cache, invalidado a cada gravação. Gravação valida tudo antes
  e é atômica.
- **Valor inválido no banco** (ex.: alterado por SQL): é ignorado, registra aviso no
  log e vale o padrão.
- **Interfaces**: tela `/configuracoes/` gerada a partir do catálogo, agrupada por app;
  API `GET/PATCH /api/v1/settings/`; templates via `{{ config.<app>.<nome> }}`. O Django
  admin mostra os registros só para consulta.

Configurações atuais:

| Chave | Tipo | Padrão | Origem na v1 |
|---|---|---|---|
| `core.maintenance_mode` | booleano | `false` | `Security.maintence` |
| `accounts.allow_signup` | booleano | `true` | `Security.allow_register` (sentido invertido) |
| `accounts.allow_email_change` | booleano | `false` | `Security.deny_email_change` (invertido) |
| `accounts.allow_social_name_change` | booleano | `false` | `Security.deny_socialname_change` (invertido) |

## Registro de ações (auditoria)

Substitui o app `log` da v1 e o espelhamento no Elasticsearch
(`docs/legado/05-comunicacao-analytics.md`).

- **Modelo**: `audit.ActionLog`, somente inserção. A instância recusa `save()` de um
  registro existente e `delete()`. Só o expurgo por retenção apaga registros.
- **Campos**: `created_at`; `actor` (FK com `SET_NULL`) mais cópia de `actor_email` e
  `actor_name`; `component`, `action` e `resource` (taxonomia da v1); colunas de escopo
  `category_id`, `subject_id`, `topic_id`, `resource_id` e `resource_type`, sem FK para
  o registro sobreviver à exclusão do objeto; `context` (JSON) para o restante.
- **Gravação**: sempre por `amadeus.audit.services.record(...)`. Usa savepoint: uma
  falha de banco ao gravar vai para o log da aplicação e não derruba a ação do usuário.
  Se a ação for desfeita, o registro também é.
- **Sem acoplamento invertido**: o `core` não importa a auditoria. Ele emite o sinal
  `system_config.settings_changed` (dentro da transação, para o registro ser desfeito junto
  se a alteração for desfeita; só com o que mudou e com segredos mascarados), e a auditoria escuta. Login e logout vêm dos sinais do Django.
- **Índices**: `(actor, -created_at)`; `(subject_id, created_at)` e
  `(category_id, created_at)` parciais; `(resource_type, resource_id, created_at)` para
  `component = 'resources'`; `(component, action, created_at)`; BRIN em `created_at`.
  Cobrem as 18 consultas do Elastic mapeadas no inventário 05. Se o volume crescer,
  o próximo passo é particionar por mês.
- **Consulta**: API `GET /api/v1/audit-logs/` (admin, paginação por cursor) e Django
  admin só leitura, sem `COUNT(*)` na listagem.
- **Retenção**: configuração `audit.retention_days` (0 = para sempre, como na v1) e
  comando `python manage.py purge_audit_logs [--dry-run]`, que apaga em lotes. O
  agendamento automático vem na etapa 6; até lá, rode por cron no servidor.

### Como registrar um evento

A gravação é sempre `audit.services.record(...)`, mas **quem chama** depende do tipo de evento:

| Tipo | Como | Exemplo |
|---|---|---|
| Mudança de dados com intenção | Dentro do serviço (ou em `<app>/events.py`), nunca na view. Tela e API herdam o mesmo registro | `accounts/events.py`, `services_deletion.delete_user`, `services.designate_support` |
| Acesso e uso (ver, abrir, assistir) | Declarativo na view: `@audited(...)` ou `AuditedViewMixin` (`audit/decorators.py`), com o escopo extraído dos argumentos da URL | `@audited("resources", "view", "pdf", scope={"subject_id": "subject_id"})` |
| CRUD de modelo simples, sem regra própria | Adesão explícita por modelo: `registry.register_model(...)` em `<app>/audit.py` (`audit/registry.py`); o usuário vem de `AuditActorMiddleware` | `register_model(Tag, component="tags", resource="tag", fields=["name"])` |

Não usamos middleware que registra toda requisição nem gatilhos no banco: o primeiro
gera volume sem significado para analytics, e nenhum dos dois sabe a intenção da ação.
Limite dos sinais de modelo: `queryset.update()` e `bulk_create()` não os disparam.

**Cobertura da API.** Toda view da API que aceita POST, PUT, PATCH ou DELETE herda
`AuditCoverageMixin` e declara, por ação, o evento em `audit_events` ou o motivo da
isenção em `audit_exempt` (`audit/coverage.py`). Um teste percorre as rotas de
`/api/v1/` e falha se alguma rota mutável não declarar nenhum dos dois. Nos testes
(`AUDIT_ENFORCE_COVERAGE`), uma chamada bem-sucedida que declarou o evento e não o
gravou também falha. Uma ação que responde com sucesso sem alterar nada chama
`self.audit_noop()`. Em produção a verificação fica desligada.

**Cobertura das telas.** O mesmo contrato vale para as views de tela:
`ViewAuditCoverageMixin` nas classes (chaves pelo método HTTP; o PUT das views de
formulário herda a declaração do POST) e `@audit_view(...)` nas funções
(`safe_only=True` para as que só aceitam GET). Um teste percorre as rotas fora de
`/api/` e `/admin/`; nos testes, um POST que termina em redirecionamento (o padrão das
telas depois de salvar) e não gravou o evento declarado falha.

**Lacuna conhecida** (também em `docs/roadmap.md`): alterações feitas pelo Django admin
não são registradas. Ele fica para uso técnico (`is_staff`); papéis, vínculos,
configurações e registros são só leitura nele, mas o cadastro de usuários é editável.

Eventos registrados hoje:

| Evento | Quando | Contexto |
|---|---|---|
| `user/access/system` | login web e emissão de token da API | `channel` |
| `user/logout/system` | logout voluntário | `channel` |
| `user/session_expired/system` | sessão encerrada por inatividade (ver [Sessão](#sessão-e-expiração-por-inatividade)) | `last_activity`, `expired_at`, `idle_timeout_minutes` |
| `user/signup/user` | auto-cadastro | `user_*` |
| `user/edit_profile/user` | edição do perfil (tela e `/users/me/`) | `channel`, `fields` |
| `user/change_password/user` | troca de senha logado | `channel` |
| `user/reset_password/user` | redefinição de senha pelo link do e-mail | `channel` |
| `user/remove_account/user` | tentativa de excluir a própria conta (senha correta) | `user_*`, `dependencies` |
| `user/create/user`, `user/update/user` | gestor cria ou altera usuário (tela `/usuarios/` ou API) | `user_*`; no update, `fields` e `password_changed` |
| `user/delete/user` | tentativa de exclusão pelo gestor | `user_*`, `dependencies` |
| `access/create\|update\|delete/role` | papel criado, alterado ou removido | `role_*`, `scope`; no update, `changes` (`added`/`removed`, nome) e `users` afetados |
| `access/reassign/role` | vínculos movidos de um papel para outro | `role_*`, `target_*`, `moved` |
| `access/assign\|unassign/assignment` | usuário vinculado ou desvinculado de um papel | `user_*`, `role_*`, `scope`; colunas `category_id`/`subject_id` quando o escopo for acadêmico |
| `core/update/settings` | alteração de configurações do sistema | `changes` (`old`/`new` por chave) |

## Sessão e expiração por inatividade

Regra de negócio da v1 (inventário 01, regras 14 e 20), antes feita pelo
`django-session-security`, agora sem dependência externa.

- **Servidor** (`amadeus/accounts/session.py`): o `SessionIdleMiddleware` guarda na
  sessão o horário da última atividade e, quando o prazo passa, grava
  `user/session_expired/system`, encerra a sessão (sem disparar `user_logged_out`, para
  não contar também como logout) e manda para o login com aviso. Só atua em sessões
  do navegador; chamadas com token da API não passam por ele.
- **Rotas**: `GET /contas/sessao/estado/` devolve o tempo restante e **não** conta como
  atividade; `POST /contas/sessao/renovar/` renova. Sem sessão válida, as duas
  respondem 401 com `expired` e `login_url`.
- **Página** (`static/js/session-timeout.js`, incluído no layout para usuários logados):
  na hora do aviso confirma o tempo no servidor (outra aba pode ter renovado), mostra
  o modal com contagem regressiva e os botões "Continuar conectado" e "Sair", e vai
  para o login quando o servidor encerra a sessão. Teclado, mouse, rolagem e toque
  contam como atividade (como na v1), informados ao servidor no máximo uma vez por
  minuto; com o aviso aberto, só os botões contam. Esc equivale a continuar.
- **Tempos**: configurações `accounts.session_idle_timeout` (padrão 60 min) e
  `accounts.session_warning_before` (padrão 5 min), iguais à v1. O tempo efetivo é
  limitado por `SESSION_COOKIE_AGE` (teto absoluto, padrão 24 h). A sessão termina ao
  fechar o navegador (`SESSION_EXPIRE_AT_BROWSER_CLOSE`, padrão ligado).
- **Limite conhecido**: quem fecha a aba e não volta só tem a expiração registrada
  quando acessar de novo (com `expired_at` correto). Uma tarefa agendada na etapa 6
  vai registrar as sessões vencidas que ninguém reabriu.

## Papéis e permissões

Desenho aprovado em 28/11/2026 e implementado na etapa 3 do [roteiro](roadmap.md), no
app `amadeus/access/`.
Substitui `amadeus/permissions.py`, `amadeus/roles.py` (código morto na v1), os M2M
`Category.coordinators`, `Subject.professors`/`students` e a flag `User.is_support`
(ver `docs/legado/01-nucleo-usuarios.md` e `docs/legado/02-estrutura-academica.md`).

### As três peças

1. **Catálogo de permissões, em código.** Cada app declara as suas em `<app>/perms.py`,
   com chave `<app>.<ação>`, rótulo, ajuda e os escopos em que a permissão pode ser
   concedida. O app de acesso carrega todos os `perms.py` na inicialização. Permissão
   não é criada pelo admin: sem código que a verifique, ela não teria efeito.

   **Permissões de designação** (`designation=True`) dizem também para quem o trabalho
   vai, não só o que a pessoa pode fazer: `support.attend` coloca a pessoa na fila do
   suporte. Elas só valem com concessão explícita por um papel; o Administrador
   ("concede todas") e o superusuário não as recebem automaticamente. Assim ninguém
   entra numa fila sem ter sido colocado nela.

   ```python
   # amadeus/subjects/perms.py
   register(
       "subjects.edit",
       label=_("Editar disciplina"),
       scopes=["system", "category", "subject"],
   )
   ```

2. **Papéis, no banco.** `Role`: nome, slug, escopo (`system`, `category` ou `subject`)
   e as chaves de permissão do catálogo. O admin cria, edita e remove papéis pela tela
   e pela API. Um papel só aceita permissões válidas para o seu escopo.

3. **Vínculos, no banco.** `RoleAssignment`: usuário, papel e o escopo, referenciado
   de forma genérica por `scope_type` (nome do tipo de escopo) + `scope_id` (vazio no
   sistema; uma restrição do banco garante a combinação). É o vínculo que torna alguém
   coordenador de uma categoria ou estudante de uma disciplina. Por ser genérico, o app
   de acesso não depende dos apps acadêmicos: cada app registra o seu tipo de escopo e
   o escopo pai com `scopes.register_scope("subject", Subject, label=..., parent=...)`.
   Usamos o nome do tipo em vez de `content_type` para o vínculo não depender do id
   interno das tabelas do Django e ficar legível em consultas e na auditoria.

### Herança de escopo

Uma permissão vale no escopo do vínculo e em tudo abaixo dele:
sistema > categoria > disciplina. Coordenador numa categoria tem as permissões do papel
em todas as disciplinas dela, como na v1.

### Verificação

- Código e views: `user.has_perm("subjects.edit", subject)`, pelo
  `access.backends.AccessBackend` (o Django já aceita permissão por objeto nesse
  formato). Sem objeto, vale só o que foi concedido no sistema. Telas usam o
  `PermissionRequiredMixin` do Django normalmente.
- API: `HasPerm("chave")` (no sistema; `read=` para outra permissão nos métodos de
  leitura) e `ScopedPerm("chave")` (no objeto da view, com herança).
- Templates: no sistema, a variável `perms` do Django (`{% if perms.core.manage_settings %}`);
  num objeto, `{% load access %}{% has_perm "subjects.edit" subject as can %}`. Elas só
  escondem botões; quem decide é a view ou a API.
- Menus: `resolver.has_perm_anywhere(user, chave)` (ex.: analytics para quem coordena
  alguma categoria). Listas: `resolver.scope_ids_with_perm(user, chave, "subject")`
  devolve os ids com vínculo direto (ou `None` = todos), base dos filtros de queryset
  que cada app acadêmico vai oferecer.
- Desempenho: os vínculos do usuário são carregados numa consulta e ficam em cache por
  usuário e por versão; qualquer mudança em papel ou vínculo incrementa a versão
  (sinais de modelo), e dentro da requisição o resultado fica no próprio objeto.
- Usuário inativo não tem permissão nenhuma; `is_superuser` passa por cima de tudo
  (decisão 14).
- Chave fora do catálogo levanta erro na hora, para erro de digitação não virar
  "sem permissão" silencioso.

### O que não é permissão

Permissão diz **quem pode fazer o quê e onde**. As regras de negócio continuam no
código de cada módulo e não são configuráveis por papel. Exemplos: recurso invisível
não aparece para quem só tem acesso de leitura, inscrição fecha em `subscribe_end`,
disciplina com estudantes não pode ser excluída. Nenhuma configuração de papel quebra
essas regras.

### Papéis padrão

Criados por migração de dados, reproduzem a v1 com `deny_category_edition` e
`deny_subject_edition` desligados (o padrão da v1). **Administrador e Suporte** já
existem (`access/migrations/0002_default_roles.py`). **Coordenador, Professor e
Estudante** dependem dos escopos de categoria e disciplina e são criados pela migração
da estrutura acadêmica (etapa 4), junto com as permissões daqueles apps.

`createsuperuser` também vincula o usuário ao papel Administrador, para o sistema não
começar sem administrador.

Permissões declaradas hoje (todas de escopo sistema):

| Chave | O que libera | v1 |
|---|---|---|
| `core.manage_settings` | tela e API de configurações | `is_staff` |
| `core.access_maintenance` | entrar durante o modo manutenção | `is_staff` |
| `accounts.view_users` | ver a lista e o cadastro de usuários | `is_staff` |
| `accounts.manage_users` | criar, editar, desativar e excluir usuários | `is_staff` |
| `access.manage_roles` | criar, editar e remover papéis | (não existia) |
| `access.assign_roles` | vincular e desvincular usuários de papéis | (não existia) |
| `audit.view` | consultar o registro de ações | (Elastic, sem controle) |
| `support.attend` | receber os pedidos de suporte (designação) | `is_support` |

| Papel | Escopo | Permissões (resumo) | v1 |
|---|---|---|---|
| Administrador | sistema | todas, inclusive as futuras, exceto as de designação | `is_staff` |
| Suporte | sistema | `support.attend` | `is_support` |
| Coordenador | categoria | editar, excluir e replicar a categoria; criar, replicar, editar e excluir disciplinas; tópicos, grupos e recursos; analytics | `Category.coordinators` |
| Professor | disciplina | editar e excluir a disciplina; tópicos, grupos e recursos; relatórios | `Subject.professors` |
| Estudante | disciplina | acessar a disciplina e os recursos liberados a ele | `Subject.students` |

Assimetria preservada: na v1 `deny_subject_edition` não afetava o coordenador. Como o
Coordenador tem `subjects.edit` no próprio papel, tirar a permissão do Professor
continua não afetando o coordenador.

### Suporte

- "Ser suporte" é ter a permissão `support.attend` no escopo sistema, concedida de forma
  explícita por um papel (o Suporte ou outro criado pelo admin). Pode haver vários
  atendentes. Como é permissão de designação, o Administrador não entra na fila
  automaticamente; para atender, recebe também um papel que a conceda (mudança 26).
- A lista de atendentes vem de `accounts.services.support_attendants()`. Para checar
  designação de um usuário, use `resolver.has_perm`: o `user.has_perm` do Django
  devolve True para qualquer superusuário antes de consultar os backends.
- Os pedidos de suporte vão para uma caixa compartilhada: qualquer atendente vê e
  responde, e o usuário vê as respostas como vindas do suporte (etapa de comunicação).
- O botão "falar com suporte" aparece para quem não tem `support.attend`. Sem nenhum
  atendente, o usuário vê o aviso de suporte não designado, como na v1.
- O papel Suporte pode receber outras permissões de atendimento (ver perfil de
  usuários, reenviar link de troca de senha) sem virar administrador.

### Proteções

- **Acesso de admin:** o papel Administrador não pode ser removido nem perder a
  permissão de gerir papéis, e o sistema não aceita ficar sem nenhum usuário ativo com
  esse papel. O `is_superuser` continua como recuperação.
- **Remoção de papel em uso:** bloqueada; a tela oferece mover os vínculos para outro
  papel do mesmo escopo.
- **Desativação:** desativar o último administrador ativo é recusado (tela e API).
- **Escopo fixo:** o escopo de um papel não muda depois de criado.
- **Impacto visível:** a tela de papéis mostra quantos usuários cada alteração afeta
  antes de salvar.
- **Telas:** `/papeis/` (lista, criação, edição com permissões agrupadas por app e
  filtradas pelo escopo, remoção com mudança de vínculos) e `/usuarios/` (busca,
  cadastro, edição, papéis no sistema, exclusão com os impedimentos).
- **Erros na API:** `AccessError` vira `{"detail", "code"}`; `protected`, `in_use`,
  `last_admin` e `duplicate` respondem 409, o resto 400.
- **Auditoria:** criação, alteração e remoção de papéis e vínculos são registradas no
  log de ações (etapa 2).
