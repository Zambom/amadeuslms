from . import system_config


def system_settings(request):
    """Expõe as configurações aos templates: `{{ config.accounts.allow_signup }}`."""
    return {"config": system_config.grouped_values()}
