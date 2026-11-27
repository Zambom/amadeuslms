# Como contribuir

1. Crie uma branch a partir de `next`: `feat/<modulo>`, `fix/<assunto>`, `docs/<assunto>`.
2. Antes de implementar um módulo da v1, leia a seção dele em `docs/legado/`.
3. Para cada regra da v1, decida: preservar, corrigir ou descartar. Mudanças de
   comportamento entram em `docs/mudancas-de-comportamento.md` como "Pendente".
4. Inclua testes para regras e permissões. Rode `make check` antes do push.
5. Abra o PR contra `next` descrevendo o que mudou e as regras cobertas.

Veja também o [guia de desenvolvimento](docs/desenvolvimento.md).
