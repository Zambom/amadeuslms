from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from amadeus.audit.models import ActionLog
from amadeus.core import system_config

BATCH_SIZE = 10_000


class Command(BaseCommand):
    help = (
        "Apaga registros de ações mais antigos que a configuração "
        "audit.retention_days (0 = não apaga nada)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Só conta, sem apagar.")

    def handle(self, *args, dry_run=False, **options):
        days = system_config.get("audit.retention_days")
        if not days:
            self.stdout.write("Retenção desativada (audit.retention_days = 0). Nada a fazer.")
            return
        cutoff = timezone.now() - timedelta(days=days)
        old = ActionLog.objects.filter(created_at__lt=cutoff)
        if dry_run:
            self.stdout.write(
                f"{old.count()} registro(s) anteriores a {cutoff:%Y-%m-%d} seriam apagados."
            )
            return
        total = 0
        while True:
            ids = list(old.values_list("id", flat=True)[:BATCH_SIZE])
            if not ids:
                break
            deleted, _ = ActionLog.objects.filter(id__in=ids).delete()
            total += deleted
        self.stdout.write(self.style.SUCCESS(f"{total} registro(s) apagado(s)."))
