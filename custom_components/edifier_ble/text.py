"""Speaker firmware name and custom EQ profile name."""

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.const import EntityCategory
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import EdifierConfigEntry
from .const import DOMAIN
from .entity import EdifierEntity

# One speaker, one BLE link: Home Assistant must not start two entity writes at once.
PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: EdifierConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([EdifierText(entry, "device_name"), EdifierText(entry, "eq_profile_name")])


class EdifierText(EdifierEntity, TextEntity):
    """Editable stored names; neither changes HA's Device Registry label."""

    _attr_native_max = 35
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: EdifierConfigEntry, field: str) -> None:
        super().__init__(entry, field)
        self._field = field
        # Both models can report an unnamed EQ profile, but writes require a name.
        self._attr_native_min = 0 if field == "eq_profile_name" else 1

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> str | None:
        value = self.state_field(self._field)
        return value if isinstance(value, str) else None

    async def async_set_value(self, value: str) -> None:
        if not value:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="empty_name")
        await self.coordinator.async_change(self._field, value)
