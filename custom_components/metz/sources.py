"""Shared input selection for the media player and the input dropdown."""
from homeassistant.exceptions import HomeAssistantError

from .entity import MetzEntity


class SourceEntity(MetzEntity):
    @property
    def labels(self):
        sources = self.coordinator.data.sources if self.coordinator.data else {}
        names = list(sources.values())
        if len(set(names)) == len(names):
            return sources
        return {i: f"{name} ({i})" for i, name in sources.items()}

    @property
    def selected_input(self):
        data = self.coordinator.data
        return self.labels.get(data.active) if data else None

    async def select_input(self, source):
        for number, name in self.labels.items():
            if name == source:
                await self.coordinator.command(self.coordinator.tv.select, number)
                await self.coordinator.async_request_refresh()
                return
        raise HomeAssistantError(f"Unknown Metz source: {source}")
