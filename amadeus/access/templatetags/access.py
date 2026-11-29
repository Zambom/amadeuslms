"""Tags de template para checar permissão num objeto.

No sistema, use a variável `perms` do Django: `{% if perms.core.manage_settings %}`.
Num objeto acadêmico::

    {% load access %}
    {% has_perm "subjects.edit" subject as can_edit %}
    {% if can_edit %}...{% endif %}

Elas só escondem botões: quem decide é a view ou a API.
"""

from django import template

from .. import resolver

register = template.Library()


@register.simple_tag(takes_context=True)
def has_perm(context, key, obj=None):
    request = context.get("request")
    user = getattr(request, "user", None) or context.get("user")
    return resolver.has_perm(user, key, obj)


@register.simple_tag(takes_context=True)
def has_perm_anywhere(context, key):
    request = context.get("request")
    user = getattr(request, "user", None) or context.get("user")
    return resolver.has_perm_anywhere(user, key)
