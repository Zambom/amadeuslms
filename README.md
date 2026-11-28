# Amadeus LMS

Sistema de Gestão de Aprendizagem (LMS) com foco em analytics, usabilidade e desempenho.
O objetivo é oferecer um ambiente onde estudantes e professores acompanham e
autoavaliam o próprio desempenho.

> **Versão 2 em construção.** Esta branch (`next`) é uma reescrita completa.
> O código da versão 1 (Django 1.11) continua na branch `master` apenas como referência;
> as regras de negócio dele estão inventariadas em [`docs/legado/`](docs/legado/README.md).

## Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.13 |
| Framework | Django 5.2 LTS |
| Interface | Templates Django + HTMX |
| API | Django REST Framework + OpenAPI (drf-spectacular) |
| Banco de dados | PostgreSQL 17 |
| Cache | Redis 7 |
| Contêineres | Docker + Docker Compose |
| Dependências | uv |

O Elasticsearch **não** faz parte da nova arquitetura: os indicadores passam a ser
calculados no PostgreSQL.

## Início rápido (Docker)

Pré-requisitos: Docker 24+ com o plugin Compose.

```bash
git clone -b next https://github.com/amadeusproject/amadeuslms.git
cd amadeuslms
cp .env.example .env
docker compose up --build          # http://localhost:8000
docker compose run --rm web python manage.py createsuperuser
```

Documentação interativa da API: <http://localhost:8000/api/docs/>.
pgAdmin (visualizar o banco): <http://localhost:5050>.

Produção:

```bash
cp .env.example .env   # defina DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, POSTGRES_PASSWORD, DJANGO_DEBUG=0
docker compose -f compose.yaml -f compose.prod.yaml up -d --build
```

Detalhes em [docs/instalacao.md](docs/instalacao.md).

## Documentação

- [Instalação e implantação](docs/instalacao.md)
- [Guia de desenvolvimento](docs/desenvolvimento.md)
- [Arquitetura e decisões](docs/arquitetura.md)
- [Roteiro da reescrita](docs/roadmap.md)
- [API REST](docs/api.md)
- [Mudanças de comportamento em relação à v1](docs/mudancas-de-comportamento.md)
- [Inventário de regras de negócio da v1](docs/legado/README.md)
- [Como contribuir](CONTRIBUTING.md)

## Licença

GPL-2.0. Copyright 2016-2026 UFPE - Universidade Federal de Pernambuco. Veja [LICENSE](LICENSE).
