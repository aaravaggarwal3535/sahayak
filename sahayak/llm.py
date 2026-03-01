"""
sahayak.llm
~~~~~~~~~~~
Centralized LLM factory – all agents import from here so model config
is read from .env in a single place.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_aws import ChatBedrock

load_dotenv()

_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-haiku-20240307-v1:0")
_REGION = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")


def get_llm(*, temperature: float = 0.0, max_tokens: int = 512) -> ChatBedrock:
    """Return a ChatBedrock client with centralised config."""
    return ChatBedrock(
        model_id=_MODEL_ID,
        model_kwargs={"temperature": temperature, "max_tokens": max_tokens},
        region_name=_REGION,
    )
