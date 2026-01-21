import json
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt

from .models import QuizSubmission

from django.http import HttpResponse
from django.template.loader import render_to_string
from weasyprint import HTML
from django.conf import settings
import os
from datetime import date
from .models import QuizSubmission
from pathlib import Path
from django.utils.timezone import localtime


logo_path = Path(settings.BASE_DIR) / "static/images/logo-hustleup.png"
COOKIE_NAME = "quiz_id"




QUIZ_COLUMNS = [
    ("P5B", "q1"),
    ("P6B", "q2"),
    ("P3A", "q3"),
    ("P2D", "q4"),
    ("P4A", "q5"),
    ("P1F", "q6"),
    ("P7A", "q7"),
    ("P8A", "q8"),
    ("P10A", "q9"),
    ("P9B", "q10"),
]

def admin_dashboard(request):
    submissions = QuizSubmission.objects.all().order_by("-created_at")

    rows = []
    total = submissions.count()
    qualified_count = 0

    for sub in submissions:
        payload = sub.payload or {}
        quiz = payload.get("quiz", {}) or {}
        lead = payload.get("lead", {}) or {}
        qualification = payload.get("qualification", {}) or {}

        qualified = bool(payload.get("qualified"))
        if qualified:
            qualified_count += 1

        answers = []
        score = 0

        for code, key in QUIZ_COLUMNS:
            raw = quiz.get(key)  # "OUI", "NON", None
            if raw == "OUI":
                status = "YES"
                score += 1
            elif raw == "NON":
                status = "NO"
            else:
                status = "EMPTY"
            answers.append({
                "code": code,
                "status": status,
            })

        rows.append({
            "id": sub.id,
            "created_at": localtime(sub.created_at).strftime("%Y-%m-%d %H:%M"),
            "name": lead.get("first_name", "-"),
            "email": lead.get("email", "-"),
            "phone": lead.get("phone", "-"),
            "qualified": qualified,
            "role": qualification.get("role", "-"),
            "team": qualification.get("team_size", "-"),
            "revenue": qualification.get("revenue", "-"),
            "score": score,
            "answers": answers,
        })

    return render(
        request,
        "admin/dashboard.html",
        {
            "rows": rows,
            "columns": [c[0] for c in QUIZ_COLUMNS],
            "stats": {
                "total": total,
                "qualified": qualified_count,
                "unqualified": total - qualified_count,
            }
        }
    )


def download_report(request):
    sub = get_submission(request)
    if not sub:
        return redirect("quiz_start")

    payload = sub.payload
    quiz = payload.get("quiz", {})
    score = sum(1 for v in quiz.values() if v == "OUI")

    html = render_to_string(
        "pdf/report.html",
        {
            "payload": payload,
            "score": score,
            "today": date.today().strftime("%d %B %Y"),
            "logo_path": logo_path.as_uri(),
        }
    )

    pdf = HTML(string=html).write_pdf()

    response = HttpResponse(pdf, content_type="application/pdf")
    name = payload.get("lead", {}).get("first_name", "diagnostic")
    response["Content-Disposition"] = (
        f'attachment; filename="diagnostic-{name.lower()}.pdf"'
    )
    return response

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

    payload = sub.payload or {}
    quiz = payload.get("quiz", {})

    # calcul du score : nombre de "OUI"
    score = sum(1 for v in quiz.values() if v == "OUI")

    # 🔍 DEBUG LOG
    print("\n" + "=" * 60)
    print(f"[QUIZ STEP {n}]")
    print("Payload complet :")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"Score : {score}")
    print(f"Qualified : {payload.get('qualified')}")
    print("=" * 60 + "\n")

    return render(
        request,
        f"step_{n}.html",
        {
            "step": n,
            "payload": payload,
            "score": score,
        }
    )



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
