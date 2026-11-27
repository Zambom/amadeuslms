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
  core/            configurações do sistema, base comum, saúde, permissões base
  accounts/        usuário (login por e-mail), perfil, senha, API de usuários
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
| 7 | Papéis acadêmicos derivados dos vínculos (coordenador de categoria, professor/estudante de disciplina), não guardados no usuário | Mesma semântica da v1; o novo sistema de permissões será construído sobre isso |
| 8 | `SystemSettings` (registro único, em cache) substitui `security.Security` com nomes positivos (`allow_signup` em vez de `allow_register` invertido) | Clareza; o legado tinha flag com sentido inverso |
| 9 | API: autenticação por sessão ou token; identidade sempre do token | Na v1 a API confiava no campo `email` do corpo |
| 10 | Configuração por variáveis de ambiente (django-environ), sem `local_settings.py` | 12-factor; nada de segredo versionado |
| 11 | uv + `uv.lock` | Instalação reprodutível e rápida, inclusive no Docker |
| 12 | Tokens de tema em variáveis CSS (`static/css/app.css`) | Base para o novo sistema de temas |
