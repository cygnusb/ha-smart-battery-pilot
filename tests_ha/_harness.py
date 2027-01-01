"""The Home Assistant test helpers, from whichever package is installed.

`pytest-homeassistant` is Home Assistant's own package and exists since
2026.12. The minimum version in CI predates it and still uses the community
package `pytest-homeassistant-custom-component`, which has the same helpers.
"""

try:
    from pytest_homeassistant.common import (
        MockConfigEntry,
        MockModule,
        async_capture_events,
        mock_integration,
        mock_platform,
    )
except ModuleNotFoundError:
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        MockModule,
        async_capture_events,
        mock_integration,
        mock_platform,
    )

__all__ = [
    "MockConfigEntry",
    "MockModule",
    "async_capture_events",
    "mock_integration",
    "mock_platform",
]
