import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

API_URL = "https://api.context.dev/v1/web/scrape"
ROOT = Path(__file__).resolve().parents[1]


def load_local_env():
    env_file = ROOT / ".env.local"
    if not env_file.exists():
        return

    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class ContextDevError(RuntimeError):
    pass


def scrape_url(
    url,
    formats=None,
    params=None,
    api_key=None,
    timeout=90,
    retries=2,
    session=None,
):
    load_local_env()

    key = os.getenv("CONTEXT_DEV_API_KEY") if api_key is None else api_key
    if not key:
        raise ContextDevError("CONTEXT_DEV_API_KEY is not configured.")

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("A valid HTTP or HTTPS URL is required.")

    formats = formats or {"html": True}
    if not isinstance(formats, dict) or not any(
        value is True for value in formats.values()
    ):
        raise ValueError("Enable at least one output format.")

    payload = {"url": url, "formats": formats}

    if params:
        if not isinstance(params, dict):
            raise ValueError("params must be a dictionary.")
        if "url" in params or "formats" in params:
            raise ValueError("Pass URL and formats separately.")
        payload.update(params)

    client = session or requests.Session()
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    for attempt in range(retries + 1):
        try:
            response = client.post(
                API_URL,
                headers=headers,
                json=payload,
                timeout=timeout,
            )

            if response.status_code == 429 or response.status_code >= 500:
                if attempt < retries:
                    time.sleep(min(2 ** attempt, 4))
                    continue

            response.raise_for_status()

            try:
                result = response.json()
            except ValueError as exc:
                raise ContextDevError("Context.dev returned invalid JSON.") from exc

            if not isinstance(result, dict):
                raise ContextDevError("Unexpected API response structure.")

            return result

        except requests.RequestException as exc:
            if attempt < retries:
                time.sleep(min(2 ** attempt, 4))
                continue
            raise ContextDevError(
                f"Context.dev HTTP status: {exc.response.status_code}" if exc.response is not None else f"Context.dev request failed: {type(exc).__name__}"
            ) from exc

    raise ContextDevError("Context.dev request failed after retries.")


def save_result(result, output_dir=None):
    output_dir = Path(output_dir or ROOT / "context-output")
    output_dir.mkdir(parents=True, exist_ok=True)

    response_file = output_dir / "context.dev.response.json"
    response_file.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    html_output = result.get("html") or {}
    html_data = html_output.get("data")

    if html_output.get("requested") and html_output.get("success") is True:
        if isinstance(html_data, str) and html_data:
            html_file = output_dir / "context.dev.html"
            html_file.write_text(html_data, encoding="utf-8")
            return html_file

    return None


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "https://context.dev"

    try:
        result = scrape_url(url, formats={"html": True})
        html_file = save_result(result)

        html_status = result.get("html") or {}
        print("Request ID:", result.get("request_id", "not supplied"))
        print("Partial response:", result.get("isPartial", False))
        print("HTML success:", html_status.get("success"))
        print("HTML error:", html_status.get("error_code", "none"))
        print("Response saved: context-output/context.dev.response.json")

        if html_file:
            print("HTML saved:", html_file)
        else:
            print("HTML is empty or unavailable.")
            if html_status.get("message"):
                print("Reason:", html_status["message"])
            return 2

        return 0

    except (ContextDevError, ValueError) as exc:
        print("ERROR:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
