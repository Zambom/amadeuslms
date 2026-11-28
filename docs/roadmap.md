# Roteiro da reescrita

Cada etapa é entregue em um PR próprio para a branch `next`, com: modelos, regras
(com referência ao inventário em `docs/legado/`), telas, endpoints da API, testes e
documentação. Mudanças de comportamento em relação à v1 são listadas em
[mudancas-de-comportamento.md](mudancas-de-comportamento.md) e precisam de aprovação.

| Etapa | Escopo | Inventário | Status |
|---|---|---|---|
| 0 | Inventário de regras da v1 | todos | Concluída |
| 1 | Fundação: Django 5.2, Docker Compose, PostgreSQL, Redis, CI, usuários, login, perfil, configurações do sistema (catálogo chave-valor), API de usuários e de configurações | 01 | Concluída |
| 2 | Auditoria (log de ações) no PostgreSQL, com colunas indexadas para analytics | 05 (log) | A fazer |
| 3 | Estrutura acadêmica: categorias, disciplinas (inscrição, replicação), grupos de estudo, tópicos, notícias | 02 | A fazer |
| 4 | Sistema de permissões: papéis derivados + permissões configuráveis por categoria/disciplina | 01, 02 | A fazer |
| 5 | Recursos de conteúdo: arquivo, link, PDF, página web, YouTube, webconferência, H5P | 03 | A fazer |
| 6 | Pendências e notificações (tarefas agendadas) | 02, 05 | A fazer |
| 7 | Avaliações e metas: entrega de material, questionário, banco de questões, metas, boletim | 04 | A fazer |
| 8 | Comunicação: mural e chat (tempo real com Channels + Redis) | 05 | A fazer |
| 9 | Analytics, dashboards e relatórios em PostgreSQL (substituição das 18 consultas do Elastic) | 05 | A fazer |
| 10 | Temas: paleta, logos e tipografia configuráveis sobre os tokens CSS | 01 (themes) | A fazer |
| 11 | E-mail configurável pelo admin, backup/restauração, importação em massa de usuários | 01, 02 | A fazer |

Pendências conhecidas da etapa 1, que dependem de etapas posteriores:

- Registro de log nas ações de usuário (login, logout, perfil, exclusão): etapa 2.
- Bloqueio de exclusão por vínculo de coordenador/professor/estudante: cada módulo
  registra a verificação em `amadeus/accounts/services_deletion.py` (etapa 3).
- Aplicação da visibilidade de e-mail (`show_email`) nas telas que exibem usuários: etapa 3.
- Tela própria de gestão de usuários com HTMX (hoje: Django admin + API): etapa 4.
- Presença online/offline: etapa 8.
