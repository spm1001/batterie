"""
Forms extractor — pure function converting Forms API JSON to markdown.

No I/O, no API calls. Takes the dict from forms.get and returns readable markdown.
"""

from typing import Any


def form_settings_summary(form_data: dict[str, Any]) -> dict[str, Any]:
    """Extract form settings and publish state cleanly.

    Google omits false booleans in publishSettings.publishState ({} means
    unpublished and not accepting responses — forms/QUIRKS.md Q3).
    """
    settings = form_data.get("settings") or {}
    pub_settings = form_data.get("publishSettings")
    pub_state = (pub_settings or {}).get("publishState") or {}
    return {
        "is_quiz": bool((settings.get("quizSettings") or {}).get("isQuiz", False)),
        "email_collection": settings.get("emailCollectionType"),
        "has_publish_settings": isinstance(pub_settings, dict),
        "is_published": bool(pub_state.get("isPublished", False)),
        "is_accepting_responses": bool(pub_state.get("isAcceptingResponses", False)),
    }


def _question_title_map(form_data: dict[str, Any]) -> dict[str, str]:
    """Map Forms API questionId -> human-readable question title (including grid rows)."""
    titles: dict[str, str] = {}
    for item in form_data.get("items") or []:
        item_title = item.get("title") or "Question"
        q_item = item.get("questionItem")
        if q_item:
            qid = (q_item.get("question") or {}).get("questionId")
            if qid:
                titles[qid] = item_title
        g_item = item.get("questionGroupItem")
        if g_item:
            for q in g_item.get("questions") or []:
                qid = q.get("questionId")
                row = (q.get("rowQuestion") or {}).get("title") or ""
                if qid:
                    titles[qid] = f"{item_title} — {row}" if row else item_title
    return titles


def _format_answer(ans: dict[str, Any]) -> str:
    """Render one Forms API Answer object as concise text."""
    text_ans = (ans.get("textAnswers") or {}).get("answers") or []
    if text_ans:
        return ", ".join(str(a.get("value", "")) for a in text_ans if a.get("value") is not None)
    file_ans = (ans.get("fileUploadAnswers") or {}).get("answers") or []
    if file_ans:
        return ", ".join(
            f"{a.get('fileName') or 'file'} ({a.get('fileId') or ''})".strip()
            for a in file_ans
        )
    return ""


def _render_responses(
    lines: list[str],
    form_data: dict[str, Any],
    responses: list[dict[str, Any]],
    *,
    truncated: bool = False,
) -> None:
    """Append a readable Responses section mapped back to question titles."""
    titles = _question_title_map(form_data)
    note = " (truncated)" if truncated else ""
    lines.append("")
    lines.append(f"## Responses ({len(responses)}{note})")
    for idx, resp in enumerate(responses, 1):
        when = resp.get("lastSubmittedTime") or resp.get("createTime") or ""
        who = resp.get("respondentEmail")
        header = f"### Response {idx}"
        meta_parts = [p for p in (who, when) if p]
        if meta_parts:
            header += f" — {' · '.join(meta_parts)}"
        lines.append("")
        lines.append(header)
        answers = resp.get("answers") or {}
        for qid, ans in answers.items():
            label = titles.get(qid, qid)
            val = _format_answer(ans)
            lines.append(f"- **{label}:** {val}")


def extract_form_content(
    form_data: dict[str, Any],
    responses: list[dict[str, Any]] | None = None,
    *,
    responses_truncated: bool = False,
) -> str:
    """Convert Forms API response (and optional submitted responses) to markdown."""
    lines: list[str] = []
    info = form_data.get("info", {})

    lines.append(f"# {info.get('title', 'Untitled Form')}")
    if info.get("description"):
        lines.append("")
        lines.append(info["description"])

    summary = form_settings_summary(form_data)
    is_quiz = summary["is_quiz"]
    status_parts: list[str] = []
    if summary["has_publish_settings"]:
        if not summary["is_published"]:
            status_parts.append("Status: Unpublished (not accepting responses)")
        elif summary["is_accepting_responses"]:
            status_parts.append("Status: Published (accepting responses)")
        else:
            status_parts.append("Status: Published (not accepting responses)")
    if summary["email_collection"]:
        status_parts.append(f"Email collection: {summary['email_collection']}")
    if responses is not None:
        n = len(responses)
        noun = "response" if n == 1 else "responses"
        suffix = "+" if responses_truncated else ""
        status_parts.append(f"Responses: {n}{suffix} {noun}")
    if status_parts:
        lines.append("")
        lines.append(" · ".join(status_parts))
    if is_quiz:
        lines.append("")
        lines.append("*This form is a quiz with scored answers.*")

    question_number = 0
    for item in form_data.get("items", []):
        lines.append("")
        question_number = _render_item(lines, item, question_number, is_quiz)

    if responses:
        _render_responses(lines, form_data, responses, truncated=responses_truncated)

    lines.append("")
    return "\n".join(lines)


def _render_item(
    lines: list[str],
    item: dict[str, Any],
    question_number: int,
    is_quiz: bool,
) -> int:
    """Render a single form item. Returns updated question number."""
    if "pageBreakItem" in item:
        lines.append(f"## {item.get('title', 'Section')}")
        if item.get("description"):
            lines.append("")
            lines.append(item["description"])
        return question_number

    if "textItem" in item:
        if item.get("title"):
            lines.append(f"**{item['title']}**")
        if item.get("description"):
            lines.append("")
            lines.append(item["description"])
        return question_number

    if "imageItem" in item:
        alt = item.get("imageItem", {}).get("image", {}).get("altText", "image")
        lines.append(f"*[Image: {alt}]*")
        return question_number

    if "videoItem" in item:
        caption = item.get("videoItem", {}).get("caption", "video")
        lines.append(f"*[Video: {caption}]*")
        return question_number

    if "questionGroupItem" in item:
        question_number += 1
        _render_grid(lines, item, question_number, is_quiz)
        return question_number

    if "questionItem" in item:
        question_number += 1
        _render_question(lines, item, question_number, is_quiz)
        return question_number

    return question_number


def _render_question(
    lines: list[str],
    item: dict[str, Any],
    number: int,
    is_quiz: bool,
) -> None:
    """Render a single-question item."""
    question = item["questionItem"]["question"]
    required = " *(required)*" if question.get("required") else ""
    lines.append(f"**{number}. {item.get('title', 'Question')}**{required}")

    if item.get("description"):
        lines.append("")
        lines.append(item["description"])

    _render_question_body(lines, question, is_quiz)


def _render_question_body(
    lines: list[str],
    question: dict[str, Any],
    is_quiz: bool,
) -> None:
    """Render the question type details."""
    if "choiceQuestion" in question:
        cq = question["choiceQuestion"]
        choice_type = cq.get("type", "RADIO")
        marker = "- [ ]" if choice_type == "CHECKBOX" else "-"
        lines.append("")
        for opt in cq.get("options", []):
            label = opt.get("value", "")
            if opt.get("isOther"):
                label = "Other…"
            suffix = ""
            if opt.get("goToAction"):
                suffix = f" → {opt['goToAction'].replace('_', ' ').lower()}"
            elif opt.get("goToSectionId"):
                suffix = f" → section {opt['goToSectionId']}"
            lines.append(f"  {marker} {label}{suffix}")
        if choice_type == "DROP_DOWN":
            lines.append("")
            lines.append("  *(dropdown)*")

    elif "textQuestion" in question:
        kind = "paragraph" if question["textQuestion"].get("paragraph") else "short answer"
        lines.append("")
        lines.append(f"  *[{kind}]*")

    elif "scaleQuestion" in question:
        sq = question["scaleQuestion"]
        low_label = sq.get("lowLabel", str(sq.get("low", 1)))
        high_label = sq.get("highLabel", str(sq.get("high", 5)))
        lines.append("")
        lines.append(f"  *[{sq.get('low', 1)}–{sq.get('high', 5)}: {low_label} → {high_label}]*")

    elif "dateQuestion" in question:
        dq = question["dateQuestion"]
        parts = []
        if dq.get("includeYear"):
            parts.append("year")
        if dq.get("includeTime"):
            parts.append("time")
        qualifier = f" (includes {', '.join(parts)})" if parts else ""
        lines.append("")
        lines.append(f"  *[date{qualifier}]*")

    elif "timeQuestion" in question:
        kind = "duration" if question["timeQuestion"].get("duration") else "time"
        lines.append("")
        lines.append(f"  *[{kind}]*")

    elif "ratingQuestion" in question:
        rq = question["ratingQuestion"]
        icon = rq.get("iconType", "STAR").lower()
        level = rq.get("ratingScaleLevel", 5)
        lines.append("")
        lines.append(f"  *[{level}-{icon} rating]*")

    elif "fileUploadQuestion" in question:
        fu = question["fileUploadQuestion"]
        types = ", ".join(t.lower() for t in fu.get("types", ["any"]))
        max_files = fu.get("maxFiles", 1)
        lines.append("")
        lines.append(f"  *[file upload: {types}, max {max_files}]*")

    if is_quiz and "grading" in question:
        grading = question["grading"]
        points = grading.get("pointValue", 0)
        lines.append(f"  *({points} points)*")


def _render_grid(
    lines: list[str],
    item: dict[str, Any],
    number: int,
    is_quiz: bool,
) -> None:
    """Render a grid/checkbox-grid question as a markdown table."""
    group = item["questionGroupItem"]
    grid = group.get("grid", {})
    columns = grid.get("columns", {})
    col_options = [opt.get("value", "") for opt in columns.get("options", [])]
    questions = group.get("questions", [])
    grid_type = columns.get("type", "RADIO")

    any_required = any(q.get("required") for q in questions)
    required = " *(required)*" if any_required else ""
    lines.append(f"**{number}. {item.get('title', 'Grid')}**{required}")

    if item.get("description"):
        lines.append("")
        lines.append(item["description"])

    if grid_type == "CHECKBOX":
        lines.append("")
        lines.append("*(select all that apply per row)*")

    # Table header
    lines.append("")
    header = "| |" + "|".join(f" {c} " for c in col_options) + "|"
    separator = "|---|" + "|".join("---" for _ in col_options) + "|"
    lines.append(header)
    lines.append(separator)

    for q in questions:
        row_title = q.get("rowQuestion", {}).get("title", "")
        cells = "|".join(" " for _ in col_options)
        lines.append(f"| {row_title} |{cells}|")
