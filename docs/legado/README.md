# Inventário do sistema legado (Amadeus LMS 1.x)

Esta pasta registra as **regras de negócio** do código que existia na branch `master`
(Django 1.11, Python 3.5, Elasticsearch 7) antes da reescrita. O código legado foi
descartado na branch `next`, mas continua disponível na `master` para consulta.

O inventário foi produzido por leitura do código-fonte, **sem executar a aplicação**.
Cada regra traz a referência `arquivo:linha` relativa à `master` no commit `66ca0b9`.

| Arquivo | Domínio | Apps legados |
|---|---|---|
| [01-nucleo-usuarios.md](01-nucleo-usuarios.md) | Núcleo, usuários e configurações | amadeus, users, security, themes, mailsender, api, environment_creation, utils |
| [02-estrutura-academica.md](02-estrutura-academica.md) | Estrutura acadêmica | categories, subjects, students_group, topics, pendencies, news |
| [03-recursos-conteudo.md](03-recursos-conteudo.md) | Recursos de conteúdo | Resource (base), file_link, links, pdf_file, webpage, youtube_video, webconference, h5p |
| [04-avaliacoes-metas.md](04-avaliacoes-metas.md) | Avaliações e metas | goals, material_delivery, questionary, banco_questoes, bulletin |
| [05-comunicacao-analytics.md](05-comunicacao-analytics.md) | Comunicação, logs e analytics | mural, chat, notifications, log, analytics, dashboards, reports, elastic |

## Como usar na reescrita

1. Antes de implementar um módulo, leia a seção correspondente.
2. Cada regra deve ser **preservada**, **corrigida** (quando a seção "Observações para a
   reescrita" aponta bug ou falha de segurança) ou **descartada com justificativa**.
   A decisão fica registrada no PR do módulo.
3. Regras que mudam comportamento visível ao usuário exigem aprovação explícita
   antes da implementação.

## Achados transversais mais graves

- Autorização feita só nos templates em vários módulos (mural, chat, material_delivery,
  backup/restore de disciplinas, reordenação de tópicos).
- API mobile identifica o usuário pelo campo `email` do JSON, e não pelo token.
- `ExternalLoginMiddleware` autentica qualquer GET com `?token=` sem verificar expiração.
- Credenciais padrão e segredos versionados (`SECRET_KEY`, SMTP, admin `admin/admin`, `.env`).
- `log_context` como atributo de classe mutável, compartilhado entre requisições.
- Todo `Log.save()` indexa de forma síncrona no Elasticsearch; a remoção exige
  reimplementar 18 consultas em PostgreSQL (ver seção "Substituição do Elasticsearch").
