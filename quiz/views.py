import json
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt

from .models import QuizSubmission

COOKIE_NAME = "quiz_id"

def deep_merge(a: dict, b: dict):
    out = dict(a or {})
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out

def get_submission(request):
    qid = request.COOKIES.get(COOKIE_NAME)
    if not qid:
        return None
    try:
        return QuizSubmission.objects.get(id=qid)
    except QuizSubmission.DoesNotExist:
        return None

def compute_qualified(payload: dict) -> bool:
    """
    Sticky disqualification:
    - Start qualified=True (eligible)
    - If any gating answer fails => qualified becomes False forever
    - We still ask all questions; this only controls the gate at the end.
    """

    q = payload.get("qualification") or {}

    role = (q.get("role") or "").strip().upper()
    team = (q.get("team_size") or "").strip()
    rev  = (q.get("revenue") or "").strip().upper()

    # If qualified already False, never recover
    if payload.get("qualified") is False:
        return False

    # If we don't have an answer yet for a question, don't disqualify yet
    # (so the user can keep answering)
    if role and role != "CEO":
        return False

    if team and team not in {"11-50", "51+"}:
        return False

    if rev and rev != "2M+":
        return False

    return True



def start(request):
    sub = QuizSubmission.objects.create(payload={"step": 1})
    resp = redirect("quiz_step", n=1)
    resp.set_cookie(COOKIE_NAME, str(sub.id), max_age=60*60*24*30, samesite="Lax")
    return resp

def step(request, n: int):
    sub = get_submission(request)
    if not sub:
        return redirect("quiz_start")

    # routing simple après qualif: si step "result" (ex: 7), template decide
    return render(request, f"step_{n}.html", {"step": n, "payload": sub.payload})

@csrf_exempt
@require_http_methods(["PATCH", "POST"])
def api_patch(request):
    sub = get_submission(request)
    if not sub:
        return HttpResponseBadRequest("Missing quiz_id cookie")

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    payload = deep_merge(sub.payload, data)

    # recalcul qualified à chaque patch (dès que qualif existe)
    print(compute_qualified(payload))
    payload["qualified"] = compute_qualified(payload)

    sub.payload = payload
    sub.save(update_fields=["payload"])

    return JsonResponse({"ok": True, "id": str(sub.id), "payload": sub.payload})


def privacy(request):
    return render(request, "privacy.html")
