"""Model profiles saved on the Settings page."""

from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.ir.common import StrictModel
from abt_contracts.ir.translation import ProviderSettings, TranslationSettings
from abt_library.errors import InvalidRequestError
from abt_library.settings import AppSettings, CloudEndpoint, Endpoint, LocalProfile, ProfileKey
from abt_storage.models import Book, Setting

_PROFILE_KEYS: tuple[ProfileKey, ...] = ("local", "cloud")
_PROFILES_KEY = "profiles"
_API_KEY_KEY = "cloud_api_key"
_API_KEY_FIELD = "key"


def profile_key(value: str) -> ProfileKey:
    """Validate a stored profile key.

    Raises:
        InvalidRequestError: If the value is not a profile key.
    """
    for key in _PROFILE_KEYS:
        if key == value:
            return key
    raise InvalidRequestError(f"Unknown profile {value}")


class ProfileState(StrictModel):
    """Saved model profiles.

    Attributes:
        default_profile: Profile preselected when adding a book.
        local: Local runtime profile.
        cloud: Cloud endpoint.
    """

    default_profile: ProfileKey
    local: LocalProfile
    cloud: CloudEndpoint


class ProfileStore:
    """Read and write the model profiles and the cloud API key."""

    def __init__(self, sessions: sessionmaker[Session], settings: AppSettings) -> None:
        """Create a store.

        Args:
            sessions: Database session factory.
            settings: Application settings holding the initial profiles.
        """
        self._sessions = sessions
        self._settings = settings

    def load(self) -> ProfileState:
        """Return the saved profiles, or the configured profiles when none are saved.

        Concurrency and cloud limits missing from saved profiles take their configured
        values.

        Raises:
            InvalidRequestError: If the saved value does not match the schema.
        """
        with self._sessions() as session:
            row = session.get(Setting, _PROFILES_KEY)
        if row is None:
            initial = self._settings.profiles
            return ProfileState(
                default_profile=initial.default_profile, local=initial.local, cloud=initial.cloud
            )
        value = dict(row.value)
        configured = self._settings.profiles
        value["cloud"] = {**configured.cloud.model_dump(), **dict(value.get("cloud", {}))}
        local = dict(value.get("local", {}))
        saved = dict(local.get("runtimes", {}))
        local["runtimes"] = {
            name: {
                **endpoint.model_dump(),
                **{key: item for key, item in dict(saved.get(name, {})).items() if item != ""},
            }
            for name, endpoint in configured.local.runtimes.items()
        }
        value["local"] = local
        try:
            return ProfileState.model_validate(value, strict=False)
        except ValidationError as exc:
            raise InvalidRequestError(f"Saved profiles are invalid: {exc}") from exc

    def apply_startup_runtime(self) -> None:
        """Select and save the configured startup runtime when it differs from the saved
        one; books of the local profile switch to its model."""
        runtime = self._settings.profiles.startup_runtime
        if runtime == "":
            return
        state = self.load()
        if state.local.runtime == runtime:
            return
        local = state.local.model_copy(update={"runtime": runtime})
        self.save(state.model_copy(update={"local": local}), None)

    def api_key(self) -> str | None:
        """Return the saved cloud API key, or ``None`` when none is saved."""
        with self._sessions() as session:
            row = session.get(Setting, _API_KEY_KEY)
        return None if row is None else str(row.value[_API_KEY_FIELD])

    def save(self, state: ProfileState, api_key: str | None) -> None:
        """Save the profiles and, when given, a new cloud API key.

        Books of the local profile switch to the model of the selected local runtime
        when that model changes and is not empty.

        Args:
            state: Profiles to save.
            api_key: New API key; ``None`` keeps the saved key, an empty string removes
                it.
        """
        previous = self.endpoint("local").model
        local_model = state.local.runtimes[state.local.runtime].model
        with self._sessions.begin() as session:
            session.merge(Setting(key=_PROFILES_KEY, value=state.model_dump(mode="json")))
            if local_model and local_model != previous:
                session.execute(
                    update(Book).where(Book.profile == "local").values(model=local_model)
                )
            if api_key is not None:
                existing = session.get(Setting, _API_KEY_KEY)
                if api_key == "":
                    if existing is not None:
                        session.delete(existing)
                else:
                    session.merge(Setting(key=_API_KEY_KEY, value={_API_KEY_FIELD: api_key}))

    def delete_api_key(self) -> None:
        """Remove the saved cloud API key; does nothing when none is saved."""
        with self._sessions.begin() as session:
            existing = session.get(Setting, _API_KEY_KEY)
            if existing is not None:
                session.delete(existing)

    def concurrency(self, profile: ProfileKey) -> int:
        """Return the request concurrency of a profile: of the selected local runtime,
        or of the cloud endpoint."""
        state = self.load()
        if profile == "local":
            return state.local.runtimes[state.local.runtime].concurrency
        return state.cloud.concurrency

    def endpoint(self, profile: ProfileKey) -> Endpoint:
        """Return the endpoint of a profile.

        Args:
            profile: Profile key.

        Returns:
            Endpoint of the selected local runtime, or the cloud endpoint.
        """
        state = self.load()
        if profile == "local":
            return state.local.runtimes[state.local.runtime]
        return state.cloud

    def label(self, profile: ProfileKey) -> str:
        """Return the display label of a profile, such as ``AI local · Ollama``."""
        if profile == "local":
            runtime = self.load().local.runtime
            return f"AI local · {'Ollama' if runtime == 'ollama' else 'vLLM'}"
        return "Cloud API"

    def translation_settings(
        self, base: TranslationSettings, profile: ProfileKey, model: str, source_lang: str
    ) -> tuple[TranslationSettings, str | None]:
        """Build the translation settings and API key of a book.

        Args:
            base: Settings loaded from ``translation.yaml``.
            profile: Profile key of the book.
            model: Model identifier of the book.
            source_lang: Source language name of the book.

        Returns:
            Settings with the profile endpoint, model and source language, and the API
            key for cloud profiles.

        Raises:
            InvalidRequestError: If the profile has no base URL or the model is empty.
        """
        endpoint = self.endpoint(profile)
        if not endpoint.base_url or not model:
            raise InvalidRequestError(f"Profile {profile} has no API address or model")
        update: dict[str, object] = {"base_url": endpoint.base_url, "model": model}
        api_key: str | None = None
        if profile == "cloud":
            cloud = self._settings.profiles.cloud_provider
            update |= {
                "reasoning_effort": cloud.reasoning_effort,
                "context_window": cloud.context_window,
                "max_output_tokens": cloud.max_output_tokens,
            }
            api_key = self.api_key()
        provider: ProviderSettings = base.provider.model_copy(update=update)
        return base.model_copy(update={"provider": provider, "source_lang": source_lang}), api_key
