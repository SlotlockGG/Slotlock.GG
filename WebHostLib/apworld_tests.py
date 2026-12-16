"""Apworld submission form, test status pages and the Discord-protected admin pages."""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import re
import secrets
import zipfile
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode, urlparse
from uuid import UUID

import requests
from flask import abort, flash, redirect, render_template, request, send_file, session, url_for
from pony.orm import commit, count, desc, select

from Utils import __version__ as core_version, local_path, utcnow
from . import app, apworld_index, apworld_tester, limiter, release_inclusion
from .models import (AdminSession, ApworldSubmission, ReleaseInclusion, PASSED_STATES, SUBMISSION_ADMIN_PASSED,
                     SUBMISSION_REPLACED, version_key, SUBMISSION_ERROR, SUBMISSION_FAILED, SUBMISSION_PASSED,
                     SUBMISSION_QUEUED, SUBMISSION_RUNNING)

STATE_NAMES = {SUBMISSION_QUEUED: "Queued", SUBMISSION_RUNNING: "Testing", SUBMISSION_PASSED: "Passed",
               SUBMISSION_FAILED: "Failed", SUBMISSION_ERROR: "Tester error", SUBMISSION_ADMIN_PASSED: "Passed by Admin",
               SUBMISSION_REPLACED: "Replaced by a newer version"}
BUILTIN_WORLDS = {"generic", "tracker", "tracker_addons"}
ADMIN_SESSION_DAYS = 7
DISCORD_API = "https://discord.com/api/v10"


class InvalidApworld(ValueError):
    pass


def inspect_apworld(data: bytes) -> tuple[str, dict]:
    """Basic checks before queueing; the tester checks again. Returns (world folder, manifest)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        names = archive.namelist()
    except zipfile.BadZipFile:
        raise InvalidApworld("That file is not a valid .apworld (zip) file.")
    # One world folder, plus optionally the manifest next to it (where Archipelago looks for it first)
    folders = {name.split("/", 1)[0] for name in names if "/" in name.strip("/")}
    root_files = {name for name in names if "/" not in name.strip("/") and not name.endswith("/")}
    if len(folders) != 1 or root_files - {"archipelago.json"}:
        raise InvalidApworld("An .apworld must contain exactly one world folder (and at most an archipelago.json "
                             "next to it).")
    module = folders.pop()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module) or module.startswith("_") or module in BUILTIN_WORLDS:
        raise InvalidApworld(f"The world folder name {module!r} can't be used.")
    if f"{module}/__init__.py" not in names:
        raise InvalidApworld(f"{module}/__init__.py is missing from the .apworld.")
    manifest: dict = {}
    manifest_name = "archipelago.json" if "archipelago.json" in names else f"{module}/archipelago.json"
    if manifest_name in names:
        try:
            manifest = json.loads(archive.read(manifest_name))
        except (ValueError, KeyError, zipfile.BadZipFile):
            raise InvalidApworld("archipelago.json in the .apworld is not valid JSON.")
        if not isinstance(manifest, dict):
            raise InvalidApworld("archipelago.json in the .apworld is not valid.")
    return module, manifest


def parse_result(submission: ApworldSubmission) -> dict | None:
    if not submission.result:
        return None
    try:
        return json.loads(submission.result)
    except ValueError:
        return None


@app.context_processor
def _apworld_test_helpers():
    return {"submission_state_name": lambda state: STATE_NAMES.get(state, "Unknown")}


# Submitting

@app.route("/apworlds/submit", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def submit_apworld():
    enabled = app.config["APWORLD_TESTS_ENABLED"]
    max_mb = app.config["APWORLD_TESTS_MAX_UPLOAD_MB"]
    if request.method == "POST":
        if not enabled:
            abort(404)
        upload = request.files.get("file")
        if upload is None or not upload.filename:
            flash("Choose an .apworld file to submit.")
            return redirect(url_for("submit_apworld"))
        if not upload.filename.lower().endswith(".apworld"):
            flash("Only .apworld files can be submitted.")
            return redirect(url_for("submit_apworld"))
        data = upload.read(max_mb * 1024 * 1024 + 1)
        if len(data) > max_mb * 1024 * 1024:
            flash(f"The file is larger than {max_mb} MB.")
            return redirect(url_for("submit_apworld"))
        try:
            module, manifest = inspect_apworld(data)
        except InvalidApworld as e:
            flash(str(e))
            return redirect(url_for("submit_apworld"))
        owner = session["_id"]
        pending = count(s for s in ApworldSubmission if s.owner == owner
                        and s.state in (SUBMISSION_QUEUED, SUBMISSION_RUNNING))
        if pending >= app.config["APWORLD_TESTS_MAX_PENDING"]:
            flash("You already have the maximum number of submissions waiting to be tested. "
                  "Try again when one of them has finished.")
            return redirect(url_for("submit_apworld"))
        digest = hashlib.sha256(data).hexdigest()
        world_version = str(manifest.get("world_version"))[:50] if manifest.get("world_version") else None
        duplicate = _find_duplicate(module, digest, world_version)
        if duplicate:
            flash(duplicate)
            return redirect(url_for("submit_apworld"))
        submission = ApworldSubmission(
            owner=owner, file_name=upload.filename[-200:], module=module,
            game=str(manifest.get("game"))[:200] if manifest.get("game") else None,
            world_version=world_version,
            contact=request.form.get("contact", "").strip()[:200] or None,
            notes=request.form.get("notes", "").strip()[:5000] or None,
            apworld=data, sha256=digest, file_size=len(data), progress="Waiting in the queue",
        )
        replace_older_versions(submission)
        commit()
        return redirect(url_for("view_apworld_submission", submission=submission.id))

    mine = select(s for s in ApworldSubmission if s.owner == session["_id"]).order_by(
        lambda s: s.created)[:]
    return render_template("apworldSubmit.html", enabled=enabled, max_mb=max_mb, submissions=list(reversed(mine)),
                           settings=_test_settings())


@app.route("/apworlds/test/<suuid:submission>")
def view_apworld_submission(submission: UUID):
    found = ApworldSubmission.get(id=submission)
    if found is None:
        abort(404)
    admin = current_admin()
    queue_position = None
    if found.state == SUBMISSION_QUEUED:
        queue_position = count(s for s in ApworldSubmission if s.state == SUBMISSION_QUEUED
                               and s.created < found.created) + 1
    return render_template("apworldSubmission.html", submission=found, result=parse_result(found),
                           admin=admin, queue_position=queue_position, csrf=_csrf_token(),
                           settings=_test_settings(), inclusion=ReleaseInclusion.get(submission_id=found.id),
                           release_enabled=release_inclusion.enabled(app.config),
                           newer=newer_submission(found) if found.state == SUBMISSION_REPLACED else None)


def _find_duplicate(module: str, digest: str, world_version: str | None) -> str | None:
    """Why this upload duplicates an earlier submission of the same world, or None."""
    current = select(s for s in ApworldSubmission if s.module == module and s.state != SUBMISSION_REPLACED)[:]
    if any(s.sha256 == digest for s in current):
        return "This exact file was already submitted."
    new_key = version_key(world_version)
    if new_key is None:
        return None  # no version number to compare
    for other in current:
        other_key = version_key(other.world_version)
        if other_key is None:
            continue
        if other_key == new_key:
            return (f"Version {other.world_version} of {other.game or module} was already submitted. "
                    f"Raise world_version in archipelago.json to submit a new build.")
        if other_key > new_key:
            return f"A newer version of {other.game or module} ({other.world_version}) was already submitted."
    return None


def replace_older_versions(newest: ApworldSubmission) -> None:
    """Mark older versions of the same world as replaced; one being tested is marked when its test ends."""
    new_key = version_key(newest.world_version)
    if new_key is None:
        return
    for other in select(s for s in ApworldSubmission if s.module == newest.module and s.id != newest.id
                        and s.state not in (SUBMISSION_REPLACED, SUBMISSION_RUNNING)):
        other_key = version_key(other.world_version)
        if other_key is not None and other_key < new_key:
            other.state = SUBMISSION_REPLACED
            other.progress = f"Replaced by version {newest.world_version}"


def newer_submission(found: ApworldSubmission) -> ApworldSubmission | None:
    """The newest current submission of the same world, shown on a replaced one."""
    candidates = [s for s in select(s for s in ApworldSubmission if s.module == found.module and s.id != found.id
                                    and s.state != SUBMISSION_REPLACED)
                  if version_key(s.world_version) is not None]
    return max(candidates, key=lambda s: version_key(s.world_version), default=None)


def _test_settings() -> dict:
    return {"runs_full": app.config["APWORLD_TESTS_RUNS_FULL"], "runs_check": app.config["APWORLD_TESTS_RUNS_CHECK"],
            "timeout": app.config["APWORLD_TESTS_GENERATION_TIMEOUT"],
            "default_limit": f"{(app.config['APWORLD_TESTS_FAILURE_LIMITS'] or {}).get('default', 0.01):.0%}",
            "advisory": list(app.config["APWORLD_TESTS_ADVISORY_CHECKS"] or [])}


# Admin sign-in with Discord

def _discord_configured() -> bool:
    return bool(app.config["DISCORD_CLIENT_ID"] and app.config["DISCORD_CLIENT_SECRET"])


def _redirect_uri() -> str:
    return app.config["DISCORD_REDIRECT_URI"] or url_for("admin_discord_callback", _external=True)


def _admin_ids() -> set[str]:
    return {str(admin_id) for admin_id in app.config["ADMIN_DISCORD_IDS"] or []}


def current_admin() -> AdminSession | None:
    token = session.get("admin_token")
    if not token:
        return None
    admin = AdminSession.get(token_hash=hashlib.sha256(token.encode()).hexdigest())
    if admin is None or admin.expires < utcnow() or admin.discord_id not in _admin_ids():
        return None
    return admin


def _csrf_token() -> str:
    token = session.get("admin_token")
    return hmac.new(token.encode(), b"apworld-admin-csrf", hashlib.sha256).hexdigest() if token else ""


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_admin() is None:
            return redirect(url_for("admin_login", next=request.path))
        if request.method == "POST" and not hmac.compare_digest(request.form.get("csrf", ""), _csrf_token()):
            abort(400)
        return view(*args, **kwargs)
    return wrapper


@app.route("/admin/login")
def admin_login():
    if current_admin():
        return redirect(url_for("admin_apworlds"))
    if not _discord_configured():
        return render_template("adminMessage.html", title="Admin sign-in is not set up",
                               message="Set DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET and ADMIN_DISCORD_IDS in the "
                                       "website's config file to use the admin pages."), 503
    callback_host = urlparse(_redirect_uri()).netloc
    if callback_host and callback_host.lower() != request.host.lower():
        # Discord sends people back to the callback's domain, so the sign-in has to start there to share its cookie.
        return redirect(f"https://{callback_host}{request.full_path.rstrip('?')}")
    state = secrets.token_urlsafe(24)
    session["discord_oauth_state"] = state
    next_path = request.args.get("next", "")
    session["admin_next"] = next_path if next_path.startswith("/admin/") else url_for("admin_apworlds")
    query = urlencode({"response_type": "code", "client_id": app.config["DISCORD_CLIENT_ID"], "scope": "identify",
                       "state": state, "redirect_uri": _redirect_uri(), "prompt": "none"})
    return redirect(f"https://discord.com/oauth2/authorize?{query}")


@app.route("/admin/discord/callback")
def admin_discord_callback():
    expected_state = session.pop("discord_oauth_state", None)
    if not expected_state or not hmac.compare_digest(request.args.get("state", ""), expected_state):
        return render_template("adminMessage.html", title="Sign-in failed",
                               message="The sign-in link expired. Please try again."), 400
    if "code" not in request.args:
        return render_template("adminMessage.html", title="Sign-in cancelled",
                               message="Discord did not sign you in."), 400
    try:
        token_response = requests.post(f"{DISCORD_API}/oauth2/token", timeout=15, data={
            "grant_type": "authorization_code", "code": request.args["code"], "redirect_uri": _redirect_uri()},
            auth=(app.config["DISCORD_CLIENT_ID"], app.config["DISCORD_CLIENT_SECRET"]))
        token_response.raise_for_status()
        user_response = requests.get(f"{DISCORD_API}/users/@me", timeout=15, headers={
            "Authorization": f"Bearer {token_response.json()['access_token']}"})
        user_response.raise_for_status()
        user = user_response.json()
    except (requests.RequestException, KeyError, ValueError):
        app.logger.exception("Discord sign-in failed")
        return render_template("adminMessage.html", title="Sign-in failed",
                               message="Could not reach Discord to sign you in. Please try again."), 502
    discord_id = str(user.get("id", ""))
    if discord_id not in _admin_ids():
        return render_template("adminMessage.html", title="Not an admin",
                               message=f"The Discord account {user.get('username', '')} is not allowed into the "
                                       f"admin pages."), 403
    token = secrets.token_urlsafe(32)
    AdminSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), discord_id=discord_id,
                 discord_name=str(user.get("global_name") or user.get("username") or discord_id)[:100],
                 expires=utcnow() + timedelta(days=ADMIN_SESSION_DAYS))
    session["admin_token"] = token
    return redirect(session.pop("admin_next", None) or url_for("admin_apworlds"))


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    admin = current_admin()
    if admin is not None:
        admin.delete()
    session.pop("admin_token", None)
    return redirect(url_for("landing"))


# Admin pages

ADMIN_FILTERS = {
    "passed": ("Passed", PASSED_STATES),
    "failed": ("Failed", (SUBMISSION_FAILED, SUBMISSION_ERROR)),
    "pending": ("Queued and testing", (SUBMISSION_QUEUED, SUBMISSION_RUNNING)),
    "all": ("All", (SUBMISSION_QUEUED, SUBMISSION_RUNNING, SUBMISSION_PASSED, SUBMISSION_FAILED, SUBMISSION_ERROR,
                     SUBMISSION_ADMIN_PASSED, SUBMISSION_REPLACED)),
    "replaced": ("Replaced by a newer version", (SUBMISSION_REPLACED,)),
    "release": ("In the next release", ()),  # committed with "Include in next release", not released yet
    "released": ("Released", ()),  # included worlds a published release contains
}


@app.route("/admin/apworlds")
@admin_required
def admin_apworlds():
    show = request.args.get("show", "passed")
    if show not in ADMIN_FILTERS:
        show = "passed"
    included = {i.submission_id: i for i in ReleaseInclusion.select(lambda i: i.state == "included")}
    prefix = release_inclusion.RELEASED_PREFIX
    released = {i.submission_id: i for i in ReleaseInclusion.select(lambda i: i.state.startswith(prefix))}
    if show in ("release", "released"):
        chosen = included if show == "release" else released
        submissions = sorted((s for s in (ApworldSubmission.get(id=sid) for sid in chosen) if s),
                             key=lambda s: s.created)
    else:
        states = ADMIN_FILTERS[show][1]
        submissions = select(s for s in ApworldSubmission if s.state in states).order_by(lambda s: s.created)[:]
    counts = {key: count(s for s in ApworldSubmission if s.state in value[1]) for key, value in ADMIN_FILTERS.items()}
    counts["release"] = len(included)
    counts["released"] = len(released)
    return render_template("adminApworlds.html", submissions=list(reversed(submissions)), show=show,
                           filters=ADMIN_FILTERS, counts=counts, admin=current_admin(), csrf=_csrf_token(),
                           results={s.id: parse_result(s) for s in submissions}, included=included,
                           released={sid: release_inclusion.released_tag(i.state) for sid, i in released.items()})


def _get_submission(submission: UUID) -> ApworldSubmission:
    found = ApworldSubmission.get(id=submission)
    if found is None:
        abort(404)
    return found


@app.route("/admin/apworlds/<suuid:submission>/apworld")
@admin_required
def admin_download_apworld(submission: UUID):
    found = _get_submission(submission)
    return send_file(io.BytesIO(found.apworld), as_attachment=True, download_name=f"{found.module}.apworld",
                     mimetype="application/zip")


@app.route("/admin/apworlds/<suuid:submission>/report")
@admin_required
def admin_download_report(submission: UUID):
    found = _get_submission(submission)
    if not found.report:
        abort(404)
    return send_file(io.BytesIO(found.report), as_attachment=True, mimetype="application/gzip",
                     download_name=f"{found.module}-test-report.tar.gz")


@app.route("/admin/apworlds/<suuid:submission>/retest", methods=["POST"])
@admin_required
def admin_retest_apworld(submission: UUID):
    found = _get_submission(submission)
    if found.state not in (SUBMISSION_RUNNING, SUBMISSION_REPLACED):
        found.state = SUBMISSION_QUEUED
        found.progress = "Queued again by an admin"
        found.result = found.error = found.report = found.started = found.finished = None
    return redirect(url_for("view_apworld_submission", submission=found.id))


@app.route("/admin/apworlds/<suuid:submission>/mark-passed", methods=["POST"])
@admin_required
def admin_mark_passed(submission: UUID):
    found = _get_submission(submission)
    if found.state in (SUBMISSION_FAILED, SUBMISSION_ERROR):
        found.state = SUBMISSION_ADMIN_PASSED
        found.progress = f"Passed by Admin ({current_admin().discord_name})"[:200]
    return redirect(url_for("view_apworld_submission", submission=found.id))


@app.route("/admin/apworlds/<suuid:submission>/unmark-passed", methods=["POST"])
@admin_required
def admin_unmark_passed(submission: UUID):
    found = _get_submission(submission)
    if found.state == SUBMISSION_ADMIN_PASSED:
        found.state = SUBMISSION_FAILED
        found.progress = "Failed"
    return redirect(url_for("view_apworld_submission", submission=found.id))


@app.route("/admin/apworlds/<suuid:submission>/stop", methods=["POST"])
@admin_required
def admin_stop_apworld(submission: UUID):
    found = _get_submission(submission)
    if found.state == SUBMISSION_QUEUED:
        found.set(state=SUBMISSION_FAILED, progress="Stopped by an admin", error=apworld_tester.STOPPED_ERROR,
                  finished=utcnow())
        flash("Taken out of the queue.")
    elif found.state == SUBMISSION_RUNNING:
        found.progress = apworld_tester.STOPPING_PROGRESS
        commit()
        apworld_tester.request_stop(app.config, found.id)
        flash("Stopping the test. The queue moves on to the next world.")
    return redirect(url_for("view_apworld_submission", submission=found.id))


@app.route("/admin/apworlds/<suuid:submission>/delete", methods=["POST"])
@admin_required
def admin_delete_apworld(submission: UUID):
    found = _get_submission(submission)
    if found.state == SUBMISSION_RUNNING:
        flash("This submission is being tested right now; delete it when it has finished.")
        return redirect(url_for("view_apworld_submission", submission=found.id))
    found.delete()
    return redirect(url_for("admin_apworlds"))


# Next release

@app.route("/admin/apworlds/<suuid:submission>/include", methods=["POST"])
@admin_required
def admin_include_apworld(submission: UUID):
    found = _get_submission(submission)
    if found.state not in PASSED_STATES:
        flash("Only worlds that passed their tests can be included in the next release.")
        return redirect(url_for("view_apworld_submission", submission=found.id))
    admin = current_admin()
    game = found.game or found.module
    try:
        commit_id, changed = release_inclusion.include(app.config, found.apworld, found.module, game,
                                                       found.world_version, str(found.id), admin.discord_name)
    except (release_inclusion.ReleaseError, InvalidApworld, ValueError, OSError) as e:
        app.logger.exception("Including %s in the next release failed", found.module)
        flash(f"Could not add the world to the repository: {e}")
        return redirect(url_for("view_apworld_submission", submission=found.id))
    for other in ReleaseInclusion.select(lambda i: i.module == found.module and i.state == "included"):
        if other.submission_id != found.id:
            other.state = "replaced"
    inclusion = ReleaseInclusion.get(submission_id=found.id)
    if inclusion is None:
        inclusion = ReleaseInclusion(submission_id=found.id, module=found.module, game=game, marked_by=admin.discord_name)
    inclusion.set(state="included", commit=commit_id, world_version=found.world_version,
                  marked_by=admin.discord_name, marked_at=utcnow())
    flash(f"{game} is in the repository for the next release." if changed else
          f"The repository already had exactly this version of {game}; it is marked for the next release.")
    return redirect(url_for("view_apworld_submission", submission=found.id))


@app.route("/admin/apworlds/<suuid:submission>/exclude", methods=["POST"])
@admin_required
def admin_exclude_apworld(submission: UUID):
    found = _get_submission(submission)
    inclusion = ReleaseInclusion.get(submission_id=found.id)
    if inclusion is None or inclusion.state != "included":
        return redirect(url_for("view_apworld_submission", submission=found.id))
    try:
        commit_id = release_inclusion.remove(app.config, found.module, inclusion.game, current_admin().discord_name)
    except (release_inclusion.ReleaseError, OSError) as e:
        app.logger.exception("Removing %s from the next release failed", found.module)
        flash(f"Could not remove the world from the repository: {e}")
        return redirect(url_for("view_apworld_submission", submission=found.id))
    inclusion.set(state="removed", commit=commit_id or inclusion.commit)
    flash(f"{inclusion.game} was removed from the repository." if commit_id else
          f"{inclusion.game} was no longer in the repository; it is unmarked.")
    return redirect(url_for("view_apworld_submission", submission=found.id))


# Updateable APWorlds: bundled worlds compared with the Archipelago Index

def _installed_worlds(refresh: bool) -> list[dict]:
    def fetch():
        if release_inclusion.enabled(app.config):
            return release_inclusion.list_worlds(app.config)  # what the next release ships
        return release_inclusion.list_worlds(app.config, local_path("worlds"))
    return apworld_index._cached("installed", fetch, refresh)


def _update_rows(refresh: bool = False) -> list[dict]:
    rows = apworld_index.compare(_installed_worlds(refresh), app.config, core_version, refresh)
    for row in rows:
        row["test"] = None
        if row["index_version"]:
            row["test"] = select(s for s in ApworldSubmission if s.module == row["module"]
                                 and s.world_version == row["index_version"]).order_by(
                lambda s: desc(s.created)).first()
    return rows


@app.route("/admin/apworlds/updates")
@admin_required
def admin_updates():
    refresh = request.args.get("refresh") == "1"
    rows, error = [], None
    try:
        rows = _update_rows(refresh)
    except (apworld_index.IndexError_, release_inclusion.ReleaseError, OSError, KeyError, ValueError) as e:
        app.logger.exception("Reading the Archipelago Index failed")
        error = str(e)
    if refresh:
        return redirect(url_for("admin_updates"))
    order = {"update": 0, "current": 1, "different": 2, "no_release": 3, "missing": 4, "error": 5}
    rows.sort(key=lambda row: (order.get(row["status"], 9), row["display_name"].lower()))
    return render_template("adminUpdates.html", rows=rows, error=error, admin=current_admin(), csrf=_csrf_token(),
                           index_repo=app.config["APWORLD_INDEX_REPO"], core_version=core_version,
                           updates=sum(1 for row in rows if row["status"] == "update" and row["test"] is None))


def _queue_index_update(row: dict) -> str:
    """Download the Index's newest release of a bundled world and queue it for testing. Returns a message."""
    if row.get("test") is not None:
        return f"{row['display_name']} {row['index_version']} is already submitted."
    data = apworld_index.download(row["url"], row["sha256"], app.config["APWORLD_TESTS_MAX_UPLOAD_MB"] * 1024 * 1024)
    module, manifest = inspect_apworld(data)
    if module != row["module"]:
        return (f"{row['display_name']}: the Index's apworld uses the folder {module!r}, not {row['module']!r}, "
                f"so it can't replace the bundled world.")
    digest = hashlib.sha256(data).hexdigest()
    if select(s for s in ApworldSubmission if s.sha256 == digest).exists():
        return f"{row['display_name']} {row['index_version']}: this file was already submitted."
    submission = ApworldSubmission(
        owner=session["_id"], file_name=row["url"].rsplit("/", 1)[-1][:200], module=module,
        game=str(manifest.get("game") or row.get("index_game") or row["display_name"])[:200],
        # the Index's version, so newer and older builds compare correctly even without a manifest version
        world_version=str(manifest.get("world_version") or row["index_version"])[:50],
        contact="Archipelago Index update",
        notes=f"Update from the Archipelago Index ({row['index_name']}): {row['url']}\n"
              f"Requested by {current_admin().discord_name}.",
        apworld=data, sha256=digest, file_size=len(data), progress="Waiting in the queue",
    )
    replace_older_versions(submission)
    commit()
    return f"{row['display_name']} {row['index_version']} is queued for testing."


@app.route("/admin/apworlds/updates/test", methods=["POST"])
@admin_required
def admin_test_update():
    wanted = request.form.get("module", "")
    try:
        rows = [row for row in _update_rows() if row["status"] == "update" and row["url"] and row["test"] is None
                and (wanted == "*" or row["module"] == wanted)]
    except (apworld_index.IndexError_, release_inclusion.ReleaseError, OSError) as e:
        flash(f"Could not read the Archipelago Index: {e}")
        return redirect(url_for("admin_updates"))
    if not rows:
        flash("There is no update to test.")
    for row in rows:
        try:
            flash(_queue_index_update(row))
        except (apworld_index.IndexError_, InvalidApworld) as e:
            flash(f"{row['display_name']} {row['index_version']}: {e}")
    return redirect(url_for("admin_updates"))
