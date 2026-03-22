import json
import os
import urllib.request
import urllib.error

ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "*")

AGENT_IDS = {
    "parent":     os.environ.get("AGENT_PARENT_ID",     "fvtkcg8b9rj65ac0t0k6"),
    "abiturient": os.environ.get("AGENT_ABITURIENT_ID", "fvtkfecn52pkjnnv0mgc"),
    "student":    os.environ.get("AGENT_STUDENT_ID",    "fvt6tqe1mm4n7drgrh5u"),
}

API_URL = "https://ai.api.cloud.yandex.net/v1/responses"


def _cors_headers():
    return {
        "Access-Control-Allow-Origin":  "*",
        "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization",
        "Access-Control-Max-Age":       "86400",
        "Content-Type": "application/json; charset=utf-8",
    }


def _response(status, body):
    return {
        "statusCode": status,
        "headers": _cors_headers(),
        "body": json.dumps(body, ensure_ascii=False),
        "isBase64Encoded": False,
    }


def _extract_text(result):
    """Извлекаем текст из ответа агента.
    Структура: output[] -> type==message -> content[] -> type==output_text -> text
    """
    for item in result.get("output", []):
        if item.get("type") == "message":
            for block in item.get("content", []):
                if block.get("type") == "output_text":
                    return block.get("text", "")
    # fallback
    return result.get("output_text") or result.get("text") or ""


def _handle_chat(body):
    api_key   = os.environ.get("YC_API_KEY", "")
    folder_id = os.environ.get("YC_FOLDER_ID", "")

    if not api_key:
        return _response(500, {"error": "YC_API_KEY не задан"})
    if not folder_id:
        return _response(500, {"error": "YC_FOLDER_ID не задан"})

    role    = body.get("role", "abiturient")
    message = (body.get("message") or "").strip()

    if not message:
        return _response(400, {"error": "Поле 'message' обязательно"})

    agent_id = AGENT_IDS.get(role, AGENT_IDS["abiturient"])

    payload = {
        "prompt": {"id": agent_id},
        "input": message,
    }

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req  = urllib.request.Request(
        API_URL,
        data=data,
        method="POST",
        headers={
            "Content-Type":  "application/json",
            "Authorization": f"Api-Key {api_key}",
            "x-folder-id":   folder_id,
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            answer = _extract_text(result)
            return _response(200, {"answer": answer})
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        return _response(502, {"error": f"YC API {e.code}: {err}"})


def handler(event, context):
    method = event.get("httpMethod", "POST").upper()

    if method == "OPTIONS":
        return {
            "statusCode": 200,
            "headers": _cors_headers(),
            "body": "",
            "isBase64Encoded": False,
        }

    if method != "POST":
        return _response(405, {"error": "Только POST"})

    raw_body = event.get("body", "") or ""
    if event.get("isBase64Encoded", False):
        import base64
        raw_body = base64.b64decode(raw_body).decode("utf-8")

    try:
        body = json.loads(raw_body) if raw_body else {}
    except json.JSONDecodeError:
        return _response(400, {"error": "Некорректный JSON"})

    try:
        return _handle_chat(body)
    except Exception as e:
        return _response(500, {"error": str(e)})
