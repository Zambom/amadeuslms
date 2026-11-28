from django import forms

from . import system_config


class SystemConfigForm(forms.Form):
    """Formulário gerado a partir do catálogo, com um campo por configuração."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = system_config.all_values()
        self.groups: dict[str, list[str]] = {}
        for definition in system_config.definitions():
            name = definition.key.replace(".", "__")
            field = definition.form_field()
            field.initial = current[definition.key]
            self.fields[name] = field
            self.groups.setdefault(definition.group, []).append(name)

    def grouped_fields(self):
        return [
            (system_config.group_label(group), [self[name] for name in names])
            for group, names in self.groups.items()
        ]

    def changed_settings(self) -> dict:
        return {name.replace("__", "."): self.cleaned_data[name] for name in self.changed_data}
