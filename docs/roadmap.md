# Roteiro da reescrita

Cada etapa é entregue em um PR próprio para a branch `next`, com: modelos, regras
(com referência ao inventário em `docs/legado/`), telas, endpoints da API, testes e
documentação. Mudanças de comportamento em relação à v1 são listadas em
[mudancas-de-comportamento.md](mudancas-de-comportamento.md) e precisam de aprovação.

| Etapa | Escopo | Inventário | Status |
|---|---|---|---|
| 0 | Inventário de regras da v1 | todos | Concluída |
| 1 | Fundação: Django 5.2, Docker Compose, PostgreSQL, Redis, CI, usuários, login, perfil, configurações do sistema (catálogo chave-valor), API de usuários e de configurações | 01 | Concluída |
| 2 | Auditoria (log de ações) no PostgreSQL, com colunas indexadas para analytics; aviso e expiração de sessão por inatividade | 05 (log), 01 | Concluída |
| 3 | Papéis e permissões: catálogo de permissões por app, papéis configuráveis com escopo (sistema, categoria, disciplina), vínculos, papéis padrão da v1 (Administrador, Suporte, Coordenador, Professor, Estudante), telas e API de papéis e vínculos. Desenho em [arquitetura.md](arquitetura.md#papéis-e-permissões). Coordenador, Professor e Estudante ficam para a etapa 4 | 01, 02 | Concluída |
| 4 | Estrutura acadêmica: categorias, disciplinas (inscrição, replicação), grupos de estudo, tópicos, notícias; registra as permissões e os escopos `category` e `subject` e cria os papéis Coordenador, Professor e Estudante | 02 | A fazer |
| 5 | Recursos de conteúdo: arquivo, link, PDF, página web, YouTube, webconferência, H5P | 03 | A fazer |
| 6 | Pendências e notificações (tarefas agendadas) | 02, 05 | A fazer |
| 7 | Avaliações e metas: entrega de material, questionário, banco de questões, metas, boletim | 04 | A fazer |
| 8 | Comunicação: mural e chat (tempo real com Channels + Redis) | 05 | A fazer |
| 9 | Analytics, dashboards e relatórios em PostgreSQL (substituição das 18 consultas do Elastic) | 05 | A fazer |
| 10 | Temas: paleta, logos e tipografia configuráveis sobre os tokens CSS | 01 (themes) | A fazer |
| 11 | E-mail configurável pelo admin, backup/restauração, importação em massa de usuários | 01, 02 | A fazer |

Pendências conhecidas, que dependem de etapas posteriores:

- Aplicação da visibilidade de e-mail (`show_email`) nas telas que exibem usuários: etapa 4.
- Caixa de suporte compartilhada entre os atendentes: etapa 8.
- Presença online/offline: etapa 8. Na v1 ela vinha do último log do usuário; na v2
  terá fonte própria.
- Tempo de permanência em recursos (na v1, o log era alterado para fechar o tempo):
  evento ou coluna própria na etapa 5.
- Conclusão automática de pendências (na v1, efeito colateral do log): regra explícita
  na etapa 6.
- Agendamento diário do `purge_audit_logs`: etapa 6. Até lá, por cron no servidor.
- Registro de `user/session_expired/system` para sessões vencidas que o usuário não
  reabriu (tarefa agendada sobre a tabela de sessões): etapa 6.
- Tela de consulta dos registros e indicadores: etapa 9.
- Papéis em categorias e disciplinas na tela de usuários, filtros de queryset por
  permissão (`Subject.objects.with_perm`) e permissão de vincular em escopo acadêmico
  (coordenador vinculando professores): etapa 4.
- Auditoria das alterações feitas pelo Django admin (hoje só o cadastro de usuários é
  editável lá): avaliar se o admin de usuários vira só leitura agora que existe a tela
  `/usuarios/`. Sem etapa definida; precisa de decisão.
- Botão "falar com o suporte" e aviso de suporte não designado: etapa 8, usando
  `accounts.services.support_attendants()`.
