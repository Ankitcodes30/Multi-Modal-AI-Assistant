"""Provider registry and factory."""

from core.providers.anthropic import AnthropicProvider
from core.providers.gemini import GeminiProvider
from core.providers.openai import OpenAIProvider

PROVIDERS = {
    "gemini": GeminiProvider(),
    "anthropic": AnthropicProvider(),
    "openai": OpenAIProvider(),
}


def get_provider(provider_name: str):
    """Return provider instance by name, raising ValueError if unknown."""
    prov = PROVIDERS.get(provider_name)
    if not prov:
        raise ValueError(f"Unknown provider: {provider_name}")
    return prov
