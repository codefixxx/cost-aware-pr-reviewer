from app.core.config import ExecutionMode, ModelsConfig, Settings
from app.domain.models import LLMResponse
from app.integrations.llm.base import LLMProvider
from app.integrations.llm.errors import LLMModelUnavailableError
from app.integrations.llm.groq import GroqProvider
from app.integrations.llm.mock import MockLLMProvider
from app.integrations.llm.openai_compat import OpenAICompatProvider
from app.integrations.llm.replay import ReplayLLMProvider


class TieredLLMProvider:
    """Routes generate() calls to different providers per model_id (e.g. Gemini + Groq)."""

    def __init__(self, model_providers: dict[str, LLMProvider]) -> None:
        self._model_providers = model_providers

    async def generate(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
        timeout_seconds: float,
    ) -> LLMResponse:
        provider = self._model_providers.get(model)
        if provider is None:
            raise LLMModelUnavailableError(f"No provider configured for model '{model}'.")
        return await provider.generate(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_output_tokens=max_output_tokens,
            timeout_seconds=timeout_seconds,
        )


def _build_single_provider(
    provider_name: str,
    settings: Settings,
    allowed: set[str],
) -> LLMProvider:
    if provider_name == "groq":
        if settings.groq_api_key is None:
            raise RuntimeError("Live GroqProvider requires GROQ_API_KEY.")
        return GroqProvider(
            api_key=settings.groq_api_key.get_secret_value(),
            base_url=settings.groq_base_url,
            allowed_model_ids=allowed,
        )

    if provider_name == "gemini":
        if settings.gemini_api_key is None:
            raise RuntimeError("Live Gemini provider requires GEMINI_API_KEY.")
        return OpenAICompatProvider(
            provider_name="gemini",
            api_key=settings.gemini_api_key.get_secret_value(),
            base_url=settings.gemini_base_url,
            allowed_model_ids=allowed,
        )

    raise RuntimeError(f"Unsupported live LLM provider: '{provider_name}'.")


def build_llm_provider(
    settings: Settings,
    models_cfg: ModelsConfig,
    *,
    fixtures: dict[str, LLMResponse] | None = None,
) -> LLMProvider:
    """Construct the execution-mode-appropriate LLMProvider (supports hybrid tiers)."""
    if settings.execution_mode == ExecutionMode.TEST:
        return MockLLMProvider()

    if settings.execution_mode == ExecutionMode.EVALUATION:
        return ReplayLLMProvider(fixtures=fixtures)

    if not settings.allows_live_inference:
        raise RuntimeError("Live inference requires EXECUTION_MODE=LIVE.")

    settings.validate_against_models_config(models_cfg)
    default_provider = (settings.llm_provider or models_cfg.provider).lower()
    small_provider = (settings.small_provider or default_provider).lower()
    large_provider = (settings.large_provider or default_provider).lower()
    allowed = set(models_cfg.allowed_model_ids)

    if small_provider == large_provider:
        return _build_single_provider(small_provider, settings, allowed)

    small_impl = _build_single_provider(small_provider, settings, {models_cfg.tiers.small.model_id})
    large_impl = _build_single_provider(large_provider, settings, {models_cfg.tiers.large.model_id})
    return TieredLLMProvider(
        {
            models_cfg.tiers.small.model_id: small_impl,
            models_cfg.tiers.large.model_id: large_impl,
        }
    )
