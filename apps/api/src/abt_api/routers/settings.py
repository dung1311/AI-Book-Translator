"""Model profile settings endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from abt_api.container import Services, services
from abt_api.schemas import (
    CloudIo,
    ConnectionResult,
    ConnectionTest,
    LocalIo,
    ProbeLevelOut,
    ProbeOut,
    ProbeRequest,
    SettingsIn,
    SettingsOut,
)
from abt_library.errors import InvalidRequestError
from abt_library.services.probe import ConcurrencyProbe
from abt_library.services.profiles import ProfileState
from abt_translation.errors import ProviderError
from abt_translation.providers.openai_compatible import list_models
from abt_translation.settings import load_translation_settings

router = APIRouter(prefix="/api/settings")
_MAX_PROBE_LEVEL = 64

ServicesDep = Annotated[Services, Depends(services)]


def _settings_out(app: Services) -> SettingsOut:
    """Return the saved profiles as an API model."""
    state = app.profiles.load()
    return SettingsOut(
        default_profile=state.default_profile,
        local=LocalIo.model_validate(state.local.model_dump()),
        cloud=CloudIo.model_validate(state.cloud.model_dump()),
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


@router.delete("/api-key")
def delete_api_key(app: ServicesDep) -> SettingsOut:
    """Remove the saved cloud API key and return the model profiles."""
    app.profiles.delete_api_key()
    return _settings_out(app)


@router.post("/probe")
def probe(app: ServicesDep, request: ProbeRequest) -> ProbeOut:
    """Measure the request concurrency an endpoint serves fastest.

    Raises:
        InvalidRequestError: If the address or the model is empty.
    """
    if not request.base_url.strip() or not request.model.strip():
        raise InvalidRequestError("API address and model must not be empty")
    api_key = request.api_key
    if request.profile == "cloud" and api_key is None:
        api_key = app.profiles.api_key()
    settings, _saved_key = app.profiles.translation_settings(
        load_translation_settings(None), request.profile, request.model.strip(), "English"
    )
    provider = settings.provider.model_copy(update={"base_url": request.base_url.strip()})
    result = ConcurrencyProbe(app.settings.probe).run(provider, api_key, _MAX_PROBE_LEVEL)
    return ProbeOut(
        levels=[ProbeLevelOut(**vars(level)) for level in result.levels],
        suggested=result.suggested,
    )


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
