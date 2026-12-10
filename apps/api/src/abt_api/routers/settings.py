"""Model profile settings endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from abt_api.container import Services, services
from abt_api.schemas import (
    ConnectionResult,
    ConnectionTest,
    EndpointIo,
    LocalIo,
    SettingsIn,
    SettingsOut,
)
from abt_library.errors import InvalidRequestError
from abt_library.services.profiles import ProfileState
from abt_translation.errors import ProviderError
from abt_translation.providers.openai_compatible import list_models

router = APIRouter(prefix="/api/settings")

ServicesDep = Annotated[Services, Depends(services)]


def _settings_out(app: Services) -> SettingsOut:
    """Return the saved profiles as an API model."""
    state = app.profiles.load()
    return SettingsOut(
        default_profile=state.default_profile,
        local=LocalIo.model_validate(state.local.model_dump()),
        cloud=EndpointIo.model_validate(state.cloud.model_dump()),
        has_api_key=app.profiles.api_key() is not None,
    )


@router.get("")
def get_settings(app: ServicesDep) -> SettingsOut:
    """Return the model profiles."""
    return _settings_out(app)


@router.put("")
def save_settings(app: ServicesDep, request: SettingsIn) -> SettingsOut:
    """Save the model profiles and, when given, the cloud API key."""
    state = ProfileState.model_validate(request.model_dump(exclude={"api_key"}), strict=False)
    if state.default_profile == "cloud" and not (state.cloud.base_url and state.cloud.model):
        raise InvalidRequestError("Configure the cloud API before making it the default")
    app.profiles.save(state, request.api_key)
    return _settings_out(app)


@router.post("/test")
def test_connection(app: ServicesDep, request: ConnectionTest) -> ConnectionResult:
    """List the models of an endpoint to check that it is reachable."""
    if not request.base_url.strip():
        return ConnectionResult(ok=False, models=[], error="API address is empty")
    api_key = request.api_key
    if request.profile == "cloud" and api_key is None:
        api_key = app.profiles.api_key()
    try:
        models = list_models(
            request.base_url.strip(), api_key, app.settings.profiles.models_timeout_s
        )
    except ProviderError as exc:
        return ConnectionResult(ok=False, models=[], error=str(exc))
    return ConnectionResult(ok=True, models=models, error=None)
