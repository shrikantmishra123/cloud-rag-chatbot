import time

from google import genai
from google.genai import errors, types
from google.api_core import exceptions
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from backend.app.config import get_settings


def client():
    settings = get_settings()
    return genai.Client(vertexai=True, project=settings.google_cloud_project, location=settings.google_cloud_location, http_options=types.HttpOptions(timeout=60000))


def retryable(error: BaseException) -> bool:
    return isinstance(error, (exceptions.ResourceExhausted, exceptions.ServiceUnavailable, exceptions.DeadlineExceeded)) or (isinstance(error, errors.APIError) and error.code in {429, 500, 502, 503, 504})


@retry(retry=retry_if_exception(retryable), wait=wait_exponential_jitter(initial=1, max=8), stop=stop_after_attempt(3), reraise=True)
def embed(text: str, task: str) -> list[float]:
    settings = get_settings()
    response = client().models.embed_content(model=settings.embedding_model, contents=text, config=types.EmbedContentConfig(task_type=task, output_dimensionality=settings.vector_dimensions))
    return response.embeddings[0].values


@retry(retry=retry_if_exception(retryable), wait=wait_exponential_jitter(initial=1, max=8), stop=stop_after_attempt(3), reraise=True)
def generate(prompt: str, system: str) -> tuple[str, int, float]:
    settings = get_settings()
    start = time.monotonic()
    categories = (types.HarmCategory.HARM_CATEGORY_HARASSMENT, types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT)
    safety_settings = [types.SafetySetting(category=category, threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE) for category in categories]
    response = client().models.generate_content(model=settings.generation_model, contents=prompt, config=types.GenerateContentConfig(system_instruction=system, temperature=settings.temperature, max_output_tokens=settings.max_output_tokens, response_mime_type="application/json", safety_settings=safety_settings))
    usage = response.usage_metadata
    tokens = (usage.total_token_count or 0) if usage else 0
    return response.text or "{}", tokens, (time.monotonic() - start) * 1000