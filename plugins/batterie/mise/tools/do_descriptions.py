"""do()'s two tool descriptions — server.py picks one at decoration time.

Split from tools/dispatch.py (its 500-line cap) when Sheets row inserts and
deletes landed. Claude Code's description ceiling moved from 2,048 characters
to 4,096 upfront / 16,384 via tool search (measured 23 Dec 2026 on 2.1.357;
mise-en-space-detozu). Keeping DO_DESCRIPTION_FULL comfortably under 4,096
keeps every word visible even on upfront loads and ensures every search term
sits in the first 4,096 characters.
"""

DO_DESCRIPTION_FULL = """\
Act on Google Workspace. Pass operation= plus the parameters below. Full reference: mise://docs/do.

Preview-first (call without confirm=, show the message, then repeat with confirm=True): share, unshare, create_event with guests, structural update_event (time, recurrence, guests, Meet), delete_event, and Sheet trash with range=.

Create:
  create: title= and content= (or file_path= from disk, or source= to replay a .mise deposit with base_path=). doc_type=: 'doc' (default, markdown/HTML), 'sheet' (CSV), 'file', 'folder', or 'form' (YAML/JSON). Optional: folder_id=, page_setup= ('pageless'/'a4' for docs; 'plain' for sheets), properties={k: v} public tags.

Edit Docs, Sheets, and files (all target file_id=):
  overwrite: replaces the whole file (or Sheet range=) via content=, file_path=, or source=. restore_comment=False skips overwrite's Doc comment (ignored with a note on prepend/append/replace_text).
  prepend / append: add plain text to a Doc; append tab='Title' creates a NEW Doc/Sheet tab (cannot target an existing Doc tab).
  replace_text: replaces find= with content= (or remove=True to delete) across Doc tabs, Forms (keeps responses), files, Sheets, or Gmail drafts (draft ID). count=N guards exact matches (Docs, Forms, files, drafts).
  Docs suggestions: suggest=True on prepend/append/replace_text; suggest with action='accept'|'reject' and find='s2' resolves IDs from fetch(suggestions='markup').
  Sheets: CSV in content= with A1 range= ('Tab' or 'Tab!F9:F15'). With range='Tab!33', append inserts after row 33 and prepend before row 33 ('Tab!C' for cols; count=N instead of content= inserts blank rows/cols). Links: [label](url); chips: @url. format: action='tidy'|'table'|'plain', optional range=.

Calendar:
  create_event: title=, time_min=, time_max= (ISO; bare times use calendar timezone). Optional: content= (agenda/description), location=, attendees=, optional_attendees=, include= (Drive file IDs to attach), meet= (default True with guests), recurrence= (RRULE), send_updates= ('all' default | 'externalOnly' | 'none'), properties={k: v} (private tags), color= (name or '1'-'11'), visibility= ('default'|'public'|'private'), transparency= ('opaque' busy | 'transparent' free).
  update_event: file_id= (event ID or invite thread) plus any fields above.
  delete_event: deletes your own guest-less event by event ID.
  freebusy: attendees=, time_min=, time_max=, optional duration= (minimum minutes).
  respond: file_id= (event ID or invite thread), action='accept'|'decline'|'tentative'.

Email (content= is markdown; to=/cc= are comma-separated):
  draft: to=, subject=, content= (optional cc=, include= Drive IDs to link). file_id=draft_id rewrites an existing draft (prefer replace_text for small edits).
  reply_draft: file_id= (thread) + content= (optional reply_all=True, to=, cc=, include=, supersede=True). Signature and quote append automatically (quote='none' skips quote); omit sign-off.
  archive, star, label: file_id= (string or list); label adds label='Name' and optional remove=True.

Comments:
  comment: new thread on file_id= with content=, optional anchor= ('slide 3', 'Tab!B12', or Doc quote) and to= (assign).
  comment_reply: file_id=, comment_id=, content= and/or action='resolve'|'reopen'. Prefixed with '[agent] '.

Share and file ops:
  share: file_id=, to=, role='reader'|'writer'|'commenter', optional expires=ISO (updates/downgrades existing). unshare: file_id=, to= (email, 'anyone', or 'domain').
  copy / move: file_id= (string or list) + folder_id= (copy: title=). rename: file_id= + title=.
  trash: Drive file_id=(s) to bin (recoverable), Gmail draft permanently, or Sheet rows/cols with range='Tab!34:36'.
  setup_oauth: refreshes OAuth credentials (force=True to re-authorise)."""

DO_DESCRIPTION_REMOTE = """\
Act on Google Workspace (remote mode — safe operations only).

Args:
    operation: What to do. One of: 'create', 'draft', 'reply_draft', 'archive', 'star', 'label'
    content: Text content (required for create, draft, reply_draft).
        Drafts auto-append the user's Gmail signature — don't write a sign-off.
    title: Document title (for create)
    doc_type: 'doc' | 'sheet' | 'file' | 'folder' | 'form' (for create). form: content is YAML/JSON spec
    folder_id: Optional destination folder (for create)
    file_id: Target thread ID (for reply_draft, archive, star, label)
    to: Recipient email address(es), comma-separated (for draft)
    subject: Email subject (for draft)
    cc: CC address(es), comma-separated (for draft, reply_draft)
    include: List of Drive file IDs to include as links in the email body (for draft, reply_draft)
    reply_all: If True, infer Cc from all recipients on the last message (for reply_draft)
    quote: 'none' leaves the reply bare; default quotes the message answered beneath the signature (for reply_draft)
    label: Label name to add/remove (for label operation; resolved to ID automatically)
    remove: If True, remove the label instead of adding it (for label operation)

Returns:
    file_id: File ID, draft ID, or thread ID
    web_link: URL to view/edit"""
