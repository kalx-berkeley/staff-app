"""User service for profile management and Airtable synchronization."""

import logging
import re
from datetime import date
from typing import Any, Awaitable, Callable, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from fastapi import HTTPException, status
import httpx2 as httpx

from app.common.areas import COMMON_AREA
from app.auth import CURRENT_LIFECYCLES, current_staff_filter
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus
from app.models.job_log import JobLog
from app.config import settings
from app.common.services.staff_photo_service import (
    delete_photo,
    download_photo,
    photo_exists,
    save_photo,
    select_photo_attachment,
)

logger = logging.getLogger(__name__)

PROMOTIONS_DEPARTMENT = "Promotions"
# The primary field of the departments table, holding each department's name
DEPARTMENT_NAME_FIELD = "Department"

_AIRTABLE_RECORD_ID_RE = re.compile(r"^rec[A-Za-z0-9]{14}$")

# A Spinitron DJ profile URL, with or without anything after the persona ID
# (Airtable links can be ".../dj/180642", ".../dj/180642/" or ".../dj/180642/Big-Bird")
_SPINITRON_URL_RE = re.compile(r"https?://(?:widgets\.)?spinitron\.com/KALX/dj/(\d+)(?!\w)")


def _text_field(fields: Dict[str, Any], name: str) -> str:
    """Return an Airtable text field's value, stripped, or "" if blank or not text."""
    value = fields.get(name)
    return value.strip() if isinstance(value, str) else ""


def _staff_name(fields: Dict[str, Any]) -> str:
    """Return "First Last" from the "First Name" and "Surname" fields, or "Name" as-is."""
    name = " ".join(
        part
        for part in (_text_field(fields, "First Name"), _text_field(fields, "Surname"))
        if part
    )
    return name or _text_field(fields, "Name")


def _date_field(fields: Dict[str, Any], name: str) -> Optional[date]:
    """Return an Airtable date field's value ("YYYY-MM-DD"), or None if blank or invalid."""
    value = fields.get(name)
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        logger.warning(f"Ignoring invalid {name!r} date from Airtable: {value!r}")
        return None


def _dj_quiz_years(value: Any) -> List[int]:
    """
    The years in the "DJ Quiz" multi-select, sorted; values that aren't a year
    are ignored.
    """
    if not isinstance(value, list):
        return []
    years = set()
    for item in value:
        text = str(item).strip()
        if re.fullmatch(r"\d{4}", text):
            years.add(int(text))
    return sorted(years)


def _birth_year(value: Any) -> Optional[int]:
    """
    The year in the "Birth year" field (a number or text), or None if blank or
    not a plausible birth year.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and float(value).is_integer():
        year = int(value)
    elif isinstance(value, str) and re.fullmatch(r"\d{4}", value.strip()):
        year = int(value.strip())
    else:
        if value not in (None, ""):
            logger.warning('Ignoring a "Birth year" from Airtable that isn\'t a year')
        return None
    if not 1900 <= year <= date.today().year:
        logger.warning('Ignoring an implausible "Birth year" from Airtable')
        return None
    return year


def _extract_spinitron_ids(raw: str) -> List[int]:
    """Extract Spinitron persona IDs from Spinitron DJ profile URLs in a markdown string."""
    return [int(m.group(1)) for m in _SPINITRON_URL_RE.finditer(raw)]


# Run after each staff sync, with the database session and the sync result.
# Sub-sites register these (in main.py) for data that depends on staff, so
# common code needn't import them. A hook reports problems in result["errors"].
PostSyncHook = Callable[[Session, Dict[str, Any]], Awaitable[None]]
_post_sync_hooks: List[PostSyncHook] = []


def register_post_sync_hook(hook: PostSyncHook) -> None:
    """Run *hook* after every Airtable staff sync."""
    if hook not in _post_sync_hooks:
        _post_sync_hooks.append(hook)


class UserService:
    """Service for managing user profiles and Airtable synchronization."""

    @staticmethod
    async def fetch_airtable_records(
        table_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch all records from an Airtable table.

        :param table_name: Table to fetch; defaults to the staff directory
            table, whose records have an "Email address" field and a
            "Department" linked-record field
        :type table_name: str or None
        :returns: List of Airtable records, each a dict with the record's "id"
            and its "fields" dict
        :rtype: list

        Raises:
            HTTPException: If Airtable API call fails
        """
        if not settings.airtable_api_key or not settings.airtable_base_id:
            logger.warning("Airtable credentials not configured, returning empty list")
            return []

        table_name = table_name or settings.airtable_table_name
        url = f"https://api.airtable.com/v0/{settings.airtable_base_id}/{table_name}"
        headers = {
            "Authorization": f"Bearer {settings.airtable_api_key}",
            "Content-Type": "application/json",
        }

        records = []
        try:
            async with httpx.AsyncClient() as client:
                offset = None
                while True:
                    params = {}
                    if offset:
                        params["offset"] = offset

                    response = await client.get(
                        url, headers=headers, params=params, timeout=30.0
                    )
                    response.raise_for_status()

                    data = response.json()
                    for record in data.get("records", []):
                        records.append(
                            {"id": record.get("id"), "fields": record.get("fields", {})}
                        )

                    offset = data.get("offset")
                    if not offset:
                        break

            logger.info(f"Fetched {len(records)} records from Airtable {table_name!r}")
            return records

        except httpx.HTTPStatusError as e:
            logger.error(
                f"Airtable API error: {e.response.status_code} - {e.response.text}"
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to fetch records from Airtable: {str(e)}",
            )
        except Exception as e:
            logger.error(f"Error fetching records from Airtable: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to fetch records from Airtable: {str(e)}",
            )

    @staticmethod
    async def fetch_department_names() -> Dict[str, str]:
        """
        Fetch the departments table and map each record ID to its name.

        The staff table's "Department" field links to this table, so the
        Airtable API returns its values as record IDs rather than names.

        :returns: Dict of department record ID to department name
        :rtype: dict
        :raises HTTPException: If the Airtable API call fails
        """
        records = await UserService.fetch_airtable_records(
            settings.airtable_departments_table_name
        )
        names = {}
        for record in records:
            name = _text_field(record.get("fields", {}), DEPARTMENT_NAME_FIELD)
            if record.get("id") and name:
                names[record["id"]] = name
        return names

    @staticmethod
    async def sync_from_airtable(db: Session, trigger: str = "manual") -> Dict[str, Any]:
        """
        Synchronize users from Airtable into the local database.

        Fetches the "Online Staff App Directory" table (configurable via
        AIRTABLE_TABLE_NAME). Only records whose "Lifecycle" is "Recruit" or
        "Staffer" are imported; the rest ("Lapsed", "Alum" or blank) are
        skipped as if absent. Each record's "Department"
        field links to records in the "Department Heads" table (configurable
        via AIRTABLE_DEPARTMENTS_TABLE_NAME); the API returns their record
        IDs, which are resolved to department names. Membership of the
        "Promotions" department grants the promotions role. If a record's
        departments can't all be resolved, its departments are left unchanged
        rather than replaced with record IDs, and an error is reported.

        Extracts Spinitron persona IDs from URLs in the "DJ Name" column and
        stores them in staff.spinitron_ids. Then calls the Spinitron API to
        resolve the DJ name for each persona ID and stores the result in
        staff.dj_name.

        Existing DB records not present in Airtable (or present but neither a
        Recruit nor a Staffer) are left in place so that historical show/pass
        associations are preserved. The one exception is their lifecycle: a
        staff member who no longer appears in Airtable as a Recruit or Staffer
        has it cleared (see the deactivation step below), since
        access-control checks (`is_current_staff`, `can_claim_staff_passes`)
        treat them as gates. Everything else about
        the record — the Staff row itself, statuses, departments, venue/
        promoter/specialty-show ownership, passes, lottery entries — is left
        untouched, both because it may still be needed for historical
        display and because none of those foreign keys cascade on delete.

        :returns: Dict with promotions_upserted, staff_upserted, deactivated,
            and errors lists
        """
        result: Dict[str, Any] = {
            "promotions_upserted": [],
            "staff_upserted": [],
            "deactivated": [],
            "errors": [],
            "_trigger": trigger,
        }

        try:
            records = await UserService.fetch_airtable_records()
        except HTTPException as e:
            result["errors"].append(str(e.detail))
            return result

        # Resolve linked "Department" record IDs to names. Only fetched when
        # some record has record IDs, so a "Department" field holding names
        # (e.g. a lookup field) needs no access to the departments table.
        department_names: Dict[str, str] = {}
        if any(
            isinstance(d, str) and _AIRTABLE_RECORD_ID_RE.match(d)
            for record in records
            for d in record.get("fields", {}).get("Department") or []
        ):
            try:
                department_names = await UserService.fetch_department_names()
            except HTTPException as e:
                result["errors"].append(str(e.detail))

        from app.common.services.audit_service import log_event

        # (staff ID, "Photo" attachment or None) for each upserted record,
        # reconciled with the photos on disk after the loop.
        photo_updates: List[tuple[int, Optional[Dict[str, Any]]]] = []
        # Emails of the Recruit and Staffer records Airtable returned, for the
        # deactivation step below.
        seen_emails: set[str] = set()

        for record in records:
            UserService._upsert_record(
                db, record, department_names, result, photo_updates, seen_emails
            )

        # Deactivate staff who no longer appear in Airtable as a Recruit or
        # Staffer. The loop above only updates the records it imported, so
        # someone removed from the table, or now neither a Recruit nor a
        # Staffer in it, would otherwise keep whatever access they already
        # had, indefinitely.
        # Guarded on a non-empty `seen_emails`: if Airtable returned nothing
        # (e.g. credentials misconfigured — see fetch_airtable_records), an
        # empty set here would otherwise match every current staff member
        # and deactivate the entire directory.
        if seen_emails:
            vanished = (
                db.query(Staff)
                .filter(current_staff_filter(), ~Staff.email.in_(seen_emails))
                .all()
            )
            for staff_record in vanished:
                try:
                    staff_record.lifecycle = None
                    db.commit()
                    result["deactivated"].append(staff_record.email)
                    log_event(
                        db,
                        event_type="airtable_sync_deactivated",
                        area=COMMON_AREA,
                        actor_role="system",
                        entity_type="staff",
                        entity_id=staff_record.id,
                        details={
                            "email": staff_record.email,
                            "reason": "no longer a Recruit or Staffer in Airtable",
                        },
                    )
                except SQLAlchemyError as e:
                    db.rollback()
                    error_msg = f"DB error deactivating {staff_record.email}: {str(e)}"
                    logger.error(error_msg)
                    result["errors"].append(error_msg)

        # Phase 2: Resolve DJ names from Spinitron API
        await UserService._resolve_dj_names(db, result["staff_upserted"], result)

        # Phase 3: Bring the staff directory photos on disk up to date
        await UserService._sync_photos(db, photo_updates, result)

        # Phase 4: Sub-site data that depends on staff
        for hook in _post_sync_hooks:
            try:
                await hook(db, result)
            except Exception as e:
                db.rollback()
                error_msg = f"Post-sync step {hook.__qualname__} failed: {str(e)}"
                logger.error(error_msg, exc_info=True)
                result["errors"].append(error_msg)

        # Record sync event for admin display
        try:
            db.add(
                JobLog(
                    job_id="airtable_user_sync", trigger=result.get("_trigger", "manual")
                )
            )
            db.commit()
        except Exception:
            db.rollback()

        logger.info(
            f"Sync completed: {len(result['promotions_upserted'])} promotions, "
            f"{len(result['staff_upserted'])} staff, {len(result['deactivated'])} "
            f"deactivated, {len(result['errors'])} errors"
        )
        return result

    @staticmethod
    def _upsert_record(
        db: Session,
        record: Dict[str, Any],
        department_names: Dict[str, str],
        result: Dict[str, Any],
        photo_updates: List[tuple[int, Optional[Dict[str, Any]]]],
        seen_emails: set[str],
    ) -> None:
        """
        Insert or update the staff row for one Airtable record.

        Records without an email, or whose Lifecycle is neither "Recruit" nor
        "Staffer", are skipped. See `sync_from_airtable` for the rest.

        :param db: Database session.
        :param record: The Airtable record ("id" and "fields").
        :param department_names: Department record ID to name.
        :param result: Sync result dict, added to as in `sync_from_airtable`.
        :param photo_updates: Gets (staff ID, "Photo" attachment or None) appended.
        :param seen_emails: Gets the record's email added when it's current staff.
        """
        from app.common.services.audit_service import log_event

        fields = record.get("fields", {})
        record_id = record.get("id")
        email = fields.get("Email address") or fields.get("email") or fields.get("Email")
        if not email or not isinstance(email, str):
            return
        email = email.strip().lower()

        statuses = fields.get("Status", [])
        if isinstance(statuses, str):
            statuses = [s.strip() for s in statuses.split(",")]
        elif not isinstance(statuses, list):
            statuses = []
        lifecycle = _text_field(fields, "Lifecycle")
        if lifecycle not in CURRENT_LIFECYCLES:
            return
        seen_emails.add(email)

        name = _staff_name(fields)
        first_name = _text_field(fields, "First Name") or None
        surname = _text_field(fields, "Surname") or None
        dj_quiz_years = _dj_quiz_years(fields.get("DJ Quiz"))
        pronouns = _text_field(fields, "Pronouns") or None
        birth_year = _birth_year(fields.get("Birth year"))
        loa_start = _date_field(fields, "LOA start")
        loa_end = _date_field(fields, "LOA end")
        phone = (fields.get("Phone") or "").strip()
        titles_and_roles = fields.get("Titles and Roles")
        if not isinstance(titles_and_roles, str) or not titles_and_roles.strip():
            titles_and_roles = None
        else:
            titles_and_roles = titles_and_roles.strip()
        photo_attachment = select_photo_attachment(fields.get("Photo"))

        departments: Optional[List[str]] = fields.get("Department", [])
        if isinstance(departments, str):
            departments = [d.strip() for d in departments.split(",")]
        elif not isinstance(departments, list):
            departments = []
        departments = [department_names.get(d, d) for d in departments]
        unresolved = [
            d for d in departments if isinstance(d, str) and _AIRTABLE_RECORD_ID_RE.match(d)
        ]
        if unresolved:
            # Storing record IDs as department names would revoke roles
            # (e.g. Promotions), so leave this member's departments as-is.
            error_msg = (
                f"Could not resolve departments {unresolved} for {email}; "
                "left their departments unchanged"
            )
            logger.error(error_msg)
            result["errors"].append(error_msg)
            departments = None

        # Extract Spinitron persona IDs from URLs in the "DJ Name" field
        raw_dj_field = fields.get("DJ Name", "")
        spinitron_ids: Optional[List[int]] = None
        if raw_dj_field and isinstance(raw_dj_field, str):
            ids = _extract_spinitron_ids(raw_dj_field)
            if ids:
                spinitron_ids = ids

        try:
            # Everyone goes into the staff table. Match on the Airtable
            # record ID so an email change in Airtable updates the existing
            # row; rows synced before record IDs were stored match by email.
            existing_staff = None
            if record_id:
                existing_staff = (
                    db.query(Staff).filter(Staff.airtable_record_id == record_id).first()
                )
            if existing_staff is None:
                existing_staff = db.query(Staff).filter(Staff.email == email).first()
            elif existing_staff.email != email:
                email_taken = (
                    db.query(Staff)
                    .filter(Staff.email == email, Staff.id != existing_staff.id)
                    .first()
                )
                if email_taken:
                    error_msg = (
                        f"Can't change {existing_staff.email} to {email}: another "
                        "staff record already has that email"
                    )
                    logger.error(error_msg)
                    result["errors"].append(error_msg)
                    return
            if existing_staff:
                # Detect field changes for audit logging
                changed: Dict[str, Any] = {}
                if existing_staff.email != email:
                    changed["email"] = {"before": existing_staff.email, "after": email}
                if existing_staff.name != name:
                    changed["name"] = {"before": existing_staff.name, "after": name}
                if existing_staff.phone != phone:
                    changed["phone"] = {"before": existing_staff.phone, "after": phone}
                if existing_staff.lifecycle != lifecycle:
                    changed["lifecycle"] = {
                        "before": existing_staff.lifecycle,
                        "after": lifecycle,
                    }
                old_ids = existing_staff.spinitron_ids or []
                new_ids = spinitron_ids or []
                if old_ids != new_ids:
                    changed["spinitron_ids"] = {"before": old_ids, "after": new_ids}
                if (existing_staff.dj_quiz_years or []) != dj_quiz_years:
                    changed["dj_quiz_years"] = {
                        "before": existing_staff.dj_quiz_years or [],
                        "after": dj_quiz_years,
                    }
                if existing_staff.pronouns != pronouns:
                    changed["pronouns"] = {
                        "before": existing_staff.pronouns,
                        "after": pronouns,
                    }
                if existing_staff.titles_and_roles != titles_and_roles:
                    changed["titles_and_roles"] = {
                        "before": existing_staff.titles_and_roles,
                        "after": titles_and_roles,
                    }
                if existing_staff.birth_year != birth_year:
                    # Birth years are private, so the audit log doesn't record them
                    changed["birth_year"] = "changed"
                for field, value in (("loa_start", loa_start), ("loa_end", loa_end)):
                    before = getattr(existing_staff, field)
                    if before != value:
                        changed[field] = {
                            "before": before and before.isoformat(),
                            "after": value and value.isoformat(),
                        }
                existing_staff.email = email
                existing_staff.name = name
                existing_staff.first_name = first_name
                existing_staff.surname = surname
                existing_staff.dj_quiz_years = dj_quiz_years or None
                existing_staff.pronouns = pronouns
                existing_staff.birth_year = birth_year
                existing_staff.phone = phone
                existing_staff.lifecycle = lifecycle
                existing_staff.titles_and_roles = titles_and_roles
                existing_staff.loa_start = loa_start
                existing_staff.loa_end = loa_end
                existing_staff.spinitron_ids = spinitron_ids
                if record_id:
                    existing_staff.airtable_record_id = record_id
                staff_record = existing_staff
                is_new = False
            else:
                staff_record = Staff(
                    airtable_record_id=record_id,
                    email=email,
                    name=name,
                    first_name=first_name,
                    surname=surname,
                    dj_quiz_years=dj_quiz_years or None,
                    pronouns=pronouns,
                    birth_year=birth_year,
                    phone=phone,
                    lifecycle=lifecycle,
                    titles_and_roles=titles_and_roles,
                    loa_start=loa_start,
                    loa_end=loa_end,
                    spinitron_ids=spinitron_ids,
                )
                db.add(staff_record)
                db.flush()
                changed = {}
                is_new = True
            result["staff_upserted"].append(email)

            # Sync department memberships
            existing_depts = {
                d.department
                for d in (
                    db.query(StaffDepartment)
                    .filter(StaffDepartment.staff_id == staff_record.id)
                    .all()
                )
            }
            if departments is None:
                departments = sorted(existing_depts)
            depts_added = []
            depts_removed = []
            for dept in departments:
                if dept and dept not in existing_depts:
                    db.add(StaffDepartment(staff_id=staff_record.id, department=dept))
                    depts_added.append(dept)
            # Remove departments no longer present
            for old_dept in existing_depts:
                if old_dept not in departments:
                    db.query(StaffDepartment).filter(
                        StaffDepartment.staff_id == staff_record.id,
                        StaffDepartment.department == old_dept,
                    ).delete()
                    depts_removed.append(old_dept)

            if depts_added:
                changed["departments_added"] = depts_added
            if depts_removed:
                changed["departments_removed"] = depts_removed

            # Sync status values
            existing_statuses = {
                s.status
                for s in (
                    db.query(StaffStatus)
                    .filter(StaffStatus.staff_id == staff_record.id)
                    .all()
                )
            }
            statuses_added = []
            statuses_removed = []
            for stat in statuses:
                if stat and stat not in existing_statuses:
                    db.add(StaffStatus(staff_id=staff_record.id, status=stat))
                    statuses_added.append(stat)
            for old_stat in existing_statuses:
                if old_stat not in statuses:
                    db.query(StaffStatus).filter(
                        StaffStatus.staff_id == staff_record.id,
                        StaffStatus.status == old_stat,
                    ).delete()
                    statuses_removed.append(old_stat)

            if statuses_added:
                changed["statuses_added"] = statuses_added
            if statuses_removed:
                changed["statuses_removed"] = statuses_removed

            # Track promotions department members for the result summary
            if PROMOTIONS_DEPARTMENT in departments:
                result["promotions_upserted"].append(email)

            db.commit()
            photo_updates.append((staff_record.id, photo_attachment))

            # Audit log after successful commit
            if is_new:
                log_event(
                    db,
                    event_type="airtable_sync_added",
                    area=COMMON_AREA,
                    actor_role="system",
                    entity_type="staff",
                    entity_id=staff_record.id,
                    details={"email": email, "name": name, "departments": departments},
                )
            elif changed:
                log_event(
                    db,
                    event_type="airtable_sync_changed",
                    area=COMMON_AREA,
                    actor_role="system",
                    entity_type="staff",
                    entity_id=staff_record.id,
                    details={"email": email, "changes": changed},
                )
        except SQLAlchemyError as e:
            db.rollback()
            error_msg = f"DB error upserting {email}: {str(e)}"
            logger.error(error_msg)
            result["errors"].append(error_msg)

    @staticmethod
    async def sync_one(db: Session, airtable_record_id: str) -> Dict[str, Any]:
        """
        Re-sync one staff member from Airtable, as `sync_from_airtable` does
        for everyone: their fields, departments, statuses, DJ names and photo.

        Used after the app writes to their record. Unlike the full sync, it
        doesn't deactivate anyone, run the post-sync hooks or log a job run.

        :param db: Database session.
        :param airtable_record_id: The staff member's Airtable record ID.
        :returns: A sync result dict, as `sync_from_airtable` returns.
        :raises HTTPException: 503 if Airtable isn't configured, 502 if the
            call fails.
        """
        from app.common.services.staff_airtable import get_staff_record

        result: Dict[str, Any] = {
            "promotions_upserted": [],
            "staff_upserted": [],
            "deactivated": [],
            "errors": [],
        }
        record = await get_staff_record(airtable_record_id)
        if record is None:
            result["errors"].append(f"Airtable record {airtable_record_id} not found")
            return result

        department_names: Dict[str, str] = {}
        if any(
            isinstance(d, str) and _AIRTABLE_RECORD_ID_RE.match(d)
            for d in record["fields"].get("Department") or []
        ):
            try:
                department_names = await UserService.fetch_department_names()
            except HTTPException as e:
                result["errors"].append(str(e.detail))

        photo_updates: List[tuple[int, Optional[Dict[str, Any]]]] = []
        UserService._upsert_record(
            db, record, department_names, result, photo_updates, set()
        )
        await UserService._resolve_dj_names(db, result["staff_upserted"], result)
        await UserService._sync_photos(db, photo_updates, result)
        return result

    @staticmethod
    async def _resolve_dj_names(
        db: Session, emails: List[str], result: Dict[str, Any]
    ) -> None:
        """
        Look up the Spinitron persona names for these staff members'
        spinitron_ids, and store them in dj_name and dj_personas.

        :param db: Database session.
        :param emails: The staff members to update.
        :param result: Sync result dict; a failure is added to its "errors".
        """
        if not settings.spinitron_api_key or not emails:
            return
        from app.common.services.spinitron_service import SpinitronService

        try:
            persona_map = await SpinitronService.fetch_all_personas()
            for email in emails:
                staff_record = db.query(Staff).filter(Staff.email == email).first()
                if staff_record is None:
                    continue
                ids = staff_record.spinitron_ids or []
                personas = [
                    {"id": sid, "name": persona_map[sid]}
                    for sid in ids
                    if sid in persona_map
                ]
                staff_record.dj_name = (
                    ", ".join(p["name"] for p in personas) if personas else None
                )
                staff_record.dj_personas = personas or None
            db.commit()
            logger.info("Updated DJ names from Spinitron for %d staff records", len(emails))
        except Exception as e:
            db.rollback()
            error_msg = f"Spinitron DJ name resolution failed: {str(e)}"
            logger.error(error_msg)
            result["errors"].append(error_msg)

    @staticmethod
    async def _sync_photos(
        db: Session,
        photo_updates: List[tuple[int, Optional[Dict[str, Any]]]],
        result: Dict[str, Any],
    ) -> None:
        """
        Download new or changed staff photos from Airtable and remove deleted ones.

        A photo is downloaded only when its Airtable attachment ID differs from
        the one stored on the staff record, or its files are missing from disk.
        A failed download leaves the previous photo, if any, in place so the
        next sync retries it.

        :param db: Database session.
        :param photo_updates: (staff ID, "Photo" attachment or None) pairs.
        :param result: Sync result dict; failures are added to its "errors".
        """
        for staff_id, attachment in photo_updates:
            staff_record = db.get(Staff, staff_id)
            if staff_record is None:
                continue

            if attachment is None:
                if staff_record.photo_attachment_id:
                    delete_photo(staff_id)
                    staff_record.photo_attachment_id = None
                    db.commit()
                continue

            if staff_record.photo_attachment_id == attachment["id"] and photo_exists(
                staff_id
            ):
                continue

            try:
                image_bytes = await download_photo(attachment["url"])
                save_photo(staff_id, image_bytes)
            except Exception as e:
                error_msg = f"Failed to update photo for {staff_record.email}: {str(e)}"
                logger.error(error_msg)
                result["errors"].append(error_msg)
                continue

            staff_record.photo_attachment_id = attachment["id"]
            db.commit()

    @staticmethod
    def get_or_create_profile(db: Session, email: str) -> Staff:
        """
        Get or create a staff profile by email.

        Used for both promotions-department members and general staff — the
        underlying `Staff` row is identical either way.

        Args:
            db: Database session
            email: User email from authentication

        Returns:
            Staff profile

        Raises:
            HTTPException: If database error occurs
        """
        try:
            profile = db.query(Staff).filter(Staff.email == email).first()
            if profile:
                return profile

            profile = Staff(email=email, name="", phone="")
            db.add(profile)
            db.commit()
            db.refresh(profile)
            return profile
        except SQLAlchemyError as e:
            db.rollback()
            logger.error(f"Database error getting/creating profile for {email}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database error occurred while accessing profile",
            )
