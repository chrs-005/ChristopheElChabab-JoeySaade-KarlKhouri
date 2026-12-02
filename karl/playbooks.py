import asyncio
import json
import logging
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI
from pydantic import BaseModel, ConfigDict, Field

from joey.common import api_error_handler, current_user, db, error, now, queue_audit, require_role, row_dict, token_secret

from .common import PREFIX, SEVERITIES, fetch_rows, init_db, json_response, parse_time

CATEGORIES = ("Malware", "Phishing", "Ransomware", "Unauthorized Access", "Data Breach", "Denial of Service", "Insider Threat", "Vulnerability Remediation", "Other")
STATUSES = ("Pending", "In Progress", "Completed")
NEXT_STATUS = {"Pending": "In Progress", "In Progress": "Completed"}
EDITORS = ("Security Administrator", "Security Analyst")
READERS = ("Security Administrator", "Security Analyst", "Security Auditor")
ASSIGNABLE = ("Security Administrator", "Security Analyst")


log = logging.getLogger("karl.playbooks.alerts")


def alert_settings():
    """Read and check the alert settings, so a bad value stops the service at startup."""
    try:
        minutes = float(os.getenv("PLAYBOOK_ALERT_PENDING_MINUTES", "1440"))
        interval = float(os.getenv("PLAYBOOK_ALERT_INTERVAL_SECONDS", "300"))
    except ValueError:
        raise RuntimeError("PLAYBOOK_ALERT_PENDING_MINUTES and PLAYBOOK_ALERT_INTERVAL_SECONDS must be numbers") from None
    if minutes <= 0 or interval < 0:
        raise RuntimeError("PLAYBOOK_ALERT_PENDING_MINUTES must be above 0 and PLAYBOOK_ALERT_INTERVAL_SECONDS 0 or more")
    return minutes, interval


def waited(since, current):
    seconds = int((current - since).total_seconds())
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    return f"{minutes // 1440}d {minutes % 1440 // 60}h {minutes % 60}m" if minutes >= 1440 else f"{minutes // 60}h {minutes % 60}m"


def scan_overdue_actions(current=None):
    """Alert the responsible user of every response action still Pending beyond the threshold, once.

    The responsible user is the assignee, or the playbook's creator when the action is unassigned. For each new
    alert, one transaction writes the action_alerts row, the notification into the outbox and an audit event. The
    UNIQUE(original_action_id, user_id) row makes a repeat a no-op, so scans may overlap or run on several workers.
    """
    threshold, _ = alert_settings()
    current = current or datetime.now(timezone.utc)
    cutoff = current - timedelta(minutes=threshold)
    summary = {"checked_at": current.isoformat(), "threshold_minutes": threshold, "pending": 0, "overdue": 0,
               "alerted": [], "already_alerted": 0}
    with db() as conn:
        rows = conn.execute("SELECT a.*, p.name AS playbook_name, p.severity AS playbook_severity, p.created_by AS playbook_creator "
                            "FROM response_actions a JOIN playbooks p ON p.id = a.playbook_id WHERE a.status = 'Pending' ORDER BY a.id").fetchall()
        summary["pending"] = len(rows)
        for action in rows:
            since = datetime.fromisoformat(action["created_at"])
            since = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
            if since > cutoff:
                continue
            summary["overdue"] += 1
            user_id, recipient = (action["assigned_to"], "assignee") if action["assigned_to"] is not None else (action["playbook_creator"], "playbook creator")
            event_id = f"playbook-action-{action['id']}-overdue-{user_id}"
            stamp = now()
            inserted = conn.execute(
                "INSERT OR IGNORE INTO action_alerts(action_id,original_action_id,playbook_id,original_playbook_id,user_id,recipient,pending_since,threshold_minutes,alerted_at,event_id) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (action["id"], action["id"], action["playbook_id"], action["playbook_id"], user_id, recipient, action["created_at"], threshold, stamp, event_id)).rowcount
            if not inserted:
                summary["already_alerted"] += 1
                continue
            age = waited(since, current)
            payload = {"event_id": event_id, "user_id": user_id, "title": "Response action overdue", "type": "Security Alert", "severity": action["playbook_severity"],
                       "message": f"Step {action['step_order']} of playbook '{action['playbook_name']}' ({action['title']}) has been Pending for {age}, "
                                  f"over the {threshold:g}-minute limit." + ("" if recipient == "assignee" else " It has no assignee; you created this playbook.")}
            conn.execute("INSERT OR IGNORE INTO outbox(event_id,destination,payload_json,created_at) VALUES(?,?,?,?)", (event_id, "notification", json.dumps(payload), stamp))
            queue_audit(conn, "response_action_overdue", None, "playbook-alerts", related_service="playbooks", subject_id=action["id"], severity="Warning",
                        description=f"Action {action['id']} Pending for {age}; {recipient} {user_id} notified")
            summary["alerted"].append({"action_id": action["id"], "playbook_id": action["playbook_id"], "step_order": action["step_order"],
                                       "user_id": user_id, "recipient": recipient, "pending_for": age, "event_id": event_id})
    if summary["alerted"]:
        log.warning("overdue response actions: %d alerted, %d already alerted", len(summary["alerted"]), summary["already_alerted"])
    return summary


async def alert_loop(interval):
    """Run the scan every interval seconds; a failure is logged and the next run tries again."""
    from joey.outbox import deliver_pending
    while True:
        await asyncio.sleep(interval)
        try:
            if (await asyncio.to_thread(scan_overdue_actions))["alerted"]:
                await asyncio.to_thread(deliver_pending)
        except Exception:
            log.exception("overdue-action scan failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    token_secret(); init_db()
    _, interval = alert_settings()
    task = asyncio.create_task(alert_loop(interval)) if interval > 0 else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="Karl Khouri — Security Playbook and Response Automation", lifespan=lifespan)
api_error_handler(app, validation_status=400, database_unavailable_status=503)


class StepCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_order: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    assigned_to: int | None = None


class ActionCreate(StepCreate):
    # The handout's required information for a new response action: action description and step number.
    step_order: int = Field(ge=1)


class PlaybookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    category: str
    severity: str
    steps: list[StepCreate] = Field(default_factory=list, max_length=50)


class StatusUpdate(BaseModel):
    # The handout's possible updates: status, assigned user and completion date.
    model_config = ConfigDict(extra="forbid")
    status: str | None = None
    assigned_to: int | None = None
    completion_date: str | None = None
    note: str | None = Field(default=None, max_length=2000)


def check_assignee(conn, user_id):
    user = conn.execute("SELECT role, status FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        error(400, f"Assignee {user_id} does not exist")
    if user["role"] not in ASSIGNABLE or user["status"] != "Active":
        error(400, f"Assignee {user_id} must be an active analyst or administrator")


def notify_assignee(conn, playbook, order, title, user_id, event_id):
    payload = {"event_id": event_id, "user_id": user_id, "title": "Response action assigned", "message": f"Step {order} of playbook '{playbook['name']}': {title}", "type": "Security Alert", "severity": playbook["severity"]}
    conn.execute("INSERT INTO outbox(event_id,destination,payload_json,created_at) VALUES(?,?,?,?)", (event_id, "notification", json.dumps(payload), now()))


def insert_step(conn, playbook, step, order, actor):
    if step.assigned_to is not None:
        check_assignee(conn, step.assigned_to)
    description = step.description.strip()
    title = step.title.strip() if step.title else description[:80]
    cur = conn.execute("INSERT INTO response_actions(playbook_id,step_order,title,description,assigned_to,status,created_at) VALUES(?,?,?,?,?,?,?)", (playbook["id"], order, title, description, step.assigned_to, "Pending", now()))
    conn.execute("INSERT INTO action_history(action_id,original_action_id,playbook_id,original_playbook_id,from_status,to_status,changed_by,changed_by_label,changed_at,note) VALUES(?,?,?,?,?,?,?,?,?,?)", (cur.lastrowid, cur.lastrowid, playbook["id"], playbook["id"], None, "Pending", actor["id"], actor["username"], now(), "Step created"))
    if step.assigned_to is not None:
        notify_assignee(conn, playbook, order, title, step.assigned_to, f"playbook-action-{cur.lastrowid}-assigned")
    queue_audit(conn, "response_action_created", actor["id"], actor["username"], related_service="playbooks", subject_id=cur.lastrowid)
    return cur.lastrowid


def with_execution(playbook, actions):
    """A playbook dict plus its ordered steps and the execution state derived from them."""
    done = sum(a["status"] == "Completed" for a in actions)
    state = "Completed" if actions and done == len(actions) else "In Progress" if done or any(a["status"] == "In Progress" for a in actions) else "Not Started"
    return {**playbook, "execution_status": state, "completed_steps": done, "total_steps": len(actions), "actions": actions}


def playbook_detail(conn, playbook_id):
    playbook = fetch_rows(conn, "SELECT * FROM playbooks WHERE id=?", (playbook_id,))
    if not playbook:
        error(404, "Playbook not found")
    return with_execution(playbook[0], fetch_rows(conn, "SELECT * FROM response_actions WHERE playbook_id=? ORDER BY step_order", (playbook_id,)))


def deliver_later(background_tasks):
    from joey.outbox import deliver_pending
    background_tasks.add_task(deliver_pending)


@app.post(f"{PREFIX}/playbooks", status_code=201)
def create_playbook(data: PlaybookCreate, background_tasks: BackgroundTasks, actor=Depends(current_user)):
    require_role(actor, "Security Administrator")  # the handout lists playbook creation for administrators only
    if data.category not in CATEGORIES:
        error(400, "Invalid category")
    if data.severity not in SEVERITIES:
        error(400, "Invalid severity")
    orders = [s.step_order if s.step_order is not None else i for i, s in enumerate(data.steps, 1)]
    if orders != list(range(1, len(orders) + 1)):
        error(400, "Steps must be numbered 1, 2, 3 ... in order without gaps or duplicates")
    with db() as conn:
        stamp = now()
        try:
            cur = conn.execute("INSERT INTO playbooks(name,description,category,severity,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (data.name.strip(), data.description.strip(), data.category, data.severity, actor["id"], stamp, stamp))
        except sqlite3.IntegrityError:
            error(409, "A playbook with this name already exists")
        playbook = conn.execute("SELECT * FROM playbooks WHERE id=?", (cur.lastrowid,)).fetchone()
        queue_audit(conn, "playbook_created", actor["id"], actor["username"], related_service="playbooks", subject_id=cur.lastrowid)
        for order, step in zip(orders, data.steps):
            insert_step(conn, playbook, step, order, actor)
        result = playbook_detail(conn, cur.lastrowid)
    deliver_later(background_tasks)
    return result


@app.get(f"{PREFIX}/playbooks")
def list_playbooks(category: str | None = None, severity: str | None = None, actor=Depends(current_user)):
    require_role(actor, *READERS)
    filters = {k: v for k, v in {"category": category, "severity": severity}.items() if v is not None}
    where = " WHERE " + " AND ".join(f"{k}=?" for k in filters) if filters else ""
    args = list(filters.values())
    with db() as conn:
        # Two queries in one read transaction instead of two per playbook (profiling: 2,929 playbook_detail calls).
        conn.execute("BEGIN")
        playbooks = fetch_rows(conn, "SELECT * FROM playbooks" + where + " ORDER BY id", args)
        steps = {}
        for action in fetch_rows(conn, f"SELECT * FROM response_actions WHERE playbook_id IN (SELECT id FROM playbooks{where}) ORDER BY playbook_id, step_order", args):
            steps.setdefault(action["playbook_id"], []).append(action)
    return json_response([with_execution(p, steps.get(p["id"], [])) for p in playbooks])


@app.get(f"{PREFIX}/playbooks/{{id}}")
def get_playbook(id: int, actor=Depends(current_user)):
    require_role(actor, *READERS)
    with db() as conn:
        result = playbook_detail(conn, id)
    return json_response(result)


@app.get(f"{PREFIX}/playbooks/{{id}}/history")
def get_history(id: int, actor=Depends(current_user)):
    require_role(actor, *READERS)
    with db() as conn:
        rows = fetch_rows(conn, "SELECT * FROM action_history WHERE original_playbook_id=? ORDER BY id", (id,))
        if not rows and not conn.execute("SELECT 1 FROM playbooks WHERE id=?", (id,)).fetchone():
            error(404, "Playbook not found")
    return json_response(rows)


@app.post(f"{PREFIX}/playbooks/{{id}}/actions", status_code=201)
def add_action(id: int, data: ActionCreate, background_tasks: BackgroundTasks, actor=Depends(current_user)):
    require_role(actor, *EDITORS)
    with db() as conn:
        playbook = conn.execute("SELECT * FROM playbooks WHERE id=?", (id,)).fetchone()
        if not playbook:
            error(404, "Playbook not found")
        next_order = conn.execute("SELECT COALESCE(MAX(step_order), 0) + 1 FROM response_actions WHERE playbook_id=?", (id,)).fetchone()[0]
        order = data.step_order
        if order < next_order:
            error(409, f"Step {order} already exists; the next step is {next_order}")
        if order > next_order:
            error(400, f"Steps must be added in order; the next step is {next_order}")
        action_id = insert_step(conn, playbook, data, order, actor)
        conn.execute("UPDATE playbooks SET updated_at=? WHERE id=?", (now(), id))
        result = row_dict(conn.execute("SELECT * FROM response_actions WHERE id=?", (action_id,)).fetchone())
    deliver_later(background_tasks)
    return result


@app.put(f"{PREFIX}/actions/{{id}}/status")
def update_action_status(id: int, data: StatusUpdate, background_tasks: BackgroundTasks, actor=Depends(current_user)):
    # The handout lets Security Administrators and Security Analysts update response action status.
    require_role(actor, *EDITORS)
    if data.status is None and data.assigned_to is None:
        error(400, "Provide status and/or assigned_to")
    if data.status is not None and data.status not in STATUSES:
        error(400, "Invalid status")
    if data.completion_date is not None and data.status != "Completed":
        error(400, "completion_date can only be set when the status becomes Completed")
    with db() as conn:
        action = conn.execute("SELECT * FROM response_actions WHERE id=?", (id,)).fetchone()
        if not action:
            error(404, "Response action not found")
        playbook = conn.execute("SELECT * FROM playbooks WHERE id=?", (action["playbook_id"],)).fetchone()
        stamp = now()
        assignee = action["assigned_to"]
        if data.assigned_to is not None:
            if action["status"] == "Completed":
                error(409, "A completed action cannot be reassigned")
            check_assignee(conn, data.assigned_to)
            assignee = data.assigned_to
        if data.status is not None:
            if NEXT_STATUS.get(action["status"]) != data.status:
                error(409, f"Invalid transition {action['status']} -> {data.status}; allowed: Pending -> In Progress -> Completed")
            if assignee is None:
                error(409, "Assign the action to a user before changing its status")
            unfinished = conn.execute("SELECT step_order FROM response_actions WHERE playbook_id=? AND step_order<? AND status!='Completed' ORDER BY step_order", (action["playbook_id"], action["step_order"])).fetchone()
            if unfinished:
                error(409, f"Step {unfinished['step_order']} must be completed first")
        completed_at = stamp
        if data.completion_date is not None:
            completed = parse_time(data.completion_date, "completion_date")
            if completed > datetime.now(timezone.utc) + timedelta(minutes=5):
                error(400, "completion_date cannot be in the future")
            if action["started_at"] and completed < parse_time(action["started_at"], "started_at"):
                error(400, "completion_date cannot be before the action started")
            completed_at = completed.isoformat()
        history = "INSERT INTO action_history(action_id,original_action_id,playbook_id,original_playbook_id,from_status,to_status,changed_by,changed_by_label,changed_at,note) VALUES(?,?,?,?,?,?,?,?,?,?)"
        if data.assigned_to is not None and data.assigned_to != action["assigned_to"]:
            conn.execute("UPDATE response_actions SET assigned_to=? WHERE id=?", (data.assigned_to, id))
            label = conn.execute("SELECT username FROM users WHERE id=?", (data.assigned_to,)).fetchone()["username"]
            conn.execute(history, (id, id, action["playbook_id"], action["playbook_id"], action["status"], action["status"], actor["id"], actor["username"], stamp, f"Assigned to {label}"))
            notify_assignee(conn, playbook, action["step_order"], action["title"], data.assigned_to, f"playbook-action-{id}-reassigned-{uuid.uuid4().hex}")
            queue_audit(conn, "response_action_assigned", actor["id"], actor["username"], related_service="playbooks", subject_id=id, description=f"Action {id} assigned to user {data.assigned_to}")
        if data.status == "In Progress":
            conn.execute("UPDATE response_actions SET status=?, started_at=? WHERE id=?", (data.status, stamp, id))
        elif data.status == "Completed":
            conn.execute("UPDATE response_actions SET status=?, completed_at=?, completed_by=? WHERE id=?", (data.status, completed_at, actor["id"], id))
        if data.status is not None:
            conn.execute(history, (id, id, action["playbook_id"], action["playbook_id"], action["status"], data.status, actor["id"], actor["username"], stamp, data.note))
            queue_audit(conn, "response_action_status_changed", actor["id"], actor["username"], related_service="playbooks", subject_id=id, description=f"Action {id}: {action['status']} -> {data.status}")
        conn.execute("UPDATE playbooks SET updated_at=? WHERE id=?", (stamp, action["playbook_id"]))
        result = row_dict(conn.execute("SELECT * FROM response_actions WHERE id=?", (id,)).fetchone())
    deliver_later(background_tasks)
    return result


@app.get(f"{PREFIX}/actions/alerts")
def list_alerts(user_id: int | None = None, actor=Depends(current_user)):
    """Overdue alerts already sent, newest first, with the action's current status (null once its playbook is deleted)."""
    require_role(actor, *READERS)
    where, args = ("WHERE al.user_id = ?", (user_id,)) if user_id is not None else ("", ())
    with db() as conn:
        rows = fetch_rows(conn, "SELECT al.*, a.status AS current_status FROM action_alerts al LEFT JOIN response_actions a ON a.id = al.action_id "
                                f"{where} ORDER BY al.id DESC", args)
    return json_response(rows)


@app.post(f"{PREFIX}/actions/alerts/scan")
def scan_alerts(background_tasks: BackgroundTasks, actor=Depends(current_user)):
    """Run the overdue-action check now instead of waiting for the next scheduled run."""
    require_role(actor, "Security Administrator")
    summary = scan_overdue_actions()
    deliver_later(background_tasks)
    return summary


@app.delete(f"{PREFIX}/playbooks/{{id}}")
def delete_playbook(id: int, background_tasks: BackgroundTasks, actor=Depends(current_user)):
    require_role(actor, "Security Administrator")
    with db() as conn:
        if not conn.execute("SELECT 1 FROM playbooks WHERE id=?", (id,)).fetchone():
            error(404, "Playbook not found")
        if conn.execute("SELECT 1 FROM response_actions WHERE playbook_id=? AND status='In Progress'", (id,)).fetchone():
            error(409, "Playbook has an action in progress")
        conn.execute("DELETE FROM playbooks WHERE id=?", (id,))
        queue_audit(conn, "playbook_deleted", actor["id"], actor["username"], related_service="playbooks", subject_id=id)
    deliver_later(background_tasks)
    return {"message": "Playbook deleted; its execution history is kept"}
