from django.conf import settings
from django.contrib.postgres.indexes import BrinIndex
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class ImmutableLogError(Exception):
    """Tentativa de alterar ou apagar um registro de ação pela instância."""


class ActionLog(models.Model):
    """Registro de uma ação no sistema (trilha de auditoria e base dos indicadores).

    Substitui `log.Log` da v1 (docs/legado/05-comunicacao-analytics.md, app `log`),
    sem espelhamento no Elasticsearch. Diferenças em relação à v1:

    - **Somente inserção**: um registro nunca é alterado nem apagado pela aplicação
      (a v1 alterava o log para fechar o tempo de permanência).
    - **Colunas promovidas**: `category_id`, `subject_id`, `topic_id`, `resource_id` e
      `resource_type` ficam em colunas indexadas, em vez de só no JSON `context`. As
      consultas de analytics viram `GROUP BY` sobre essas colunas.
    - **Ator** como chave estrangeira (`SET_NULL`), com cópia do e-mail e do nome para
      o histórico sobreviver à exclusão do usuário. Eventos de sistema não têm ator.

    Grave sempre por `amadeus.audit.services.record`, nunca direto no modelo.
    """

    created_at = models.DateTimeField(_("data e hora"), default=timezone.now, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("usuário"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        db_index=False,  # coberto pelo índice (actor, -created_at)
    )
    actor_email = models.CharField(_("e-mail do usuário"), max_length=254, blank=True)
    actor_name = models.CharField(_("nome do usuário"), max_length=200, blank=True)

    component = models.CharField(_("componente"), max_length=50)
    action = models.CharField(_("ação"), max_length=50)
    resource = models.CharField(_("recurso"), max_length=50)

    category_id = models.PositiveBigIntegerField(_("categoria"), null=True, blank=True)
    subject_id = models.PositiveBigIntegerField(_("disciplina"), null=True, blank=True)
    topic_id = models.PositiveBigIntegerField(_("tópico"), null=True, blank=True)
    resource_id = models.PositiveBigIntegerField(_("id do recurso"), null=True, blank=True)
    resource_type = models.CharField(_("tipo do recurso"), max_length=50, blank=True)

    context = models.JSONField(_("contexto"), default=dict, blank=True)

    class Meta:
        verbose_name = _("registro de ação")
        verbose_name_plural = _("registros de ações")
        ordering = ["-created_at", "-id"]
        indexes = [
            # Última interação e atividade por usuário.
            models.Index(fields=["actor", "-created_at"], name="audit_actor_created_idx"),
            # Indicadores por disciplina e por categoria (painéis, tabela de acessos).
            models.Index(
                fields=["subject_id", "created_at"],
                name="audit_subject_created_idx",
                condition=models.Q(subject_id__isnull=False),
            ),
            models.Index(
                fields=["category_id", "created_at"],
                name="audit_category_created_idx",
                condition=models.Q(category_id__isnull=False),
            ),
            # Acessos a recursos (nuvem de tags, recursos mais acessados).
            models.Index(
                fields=["resource_type", "resource_id", "created_at"],
                name="audit_resource_created_idx",
                condition=models.Q(component="resources"),
            ),
            # Contagens por tipo de ação.
            models.Index(
                fields=["component", "action", "created_at"], name="audit_action_created_idx"
            ),
            # Varreduras por período (log diário, período geral, expurgo).
            BrinIndex(fields=["created_at"], name="audit_created_brin"),
        ]

    def __str__(self):
        who = self.actor_email or _("sistema")
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {who} {self.event}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableLogError(_("Registros de ações não podem ser alterados."))
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableLogError(
            _("Registros de ações só são apagados pela retenção (purge_audit_logs).")
        )

    @property
    def event(self) -> str:
        return f"{self.component}/{self.action}/{self.resource}"
