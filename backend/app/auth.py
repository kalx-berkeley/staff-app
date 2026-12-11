"""Authentication and authorization utilities."""

import logging

from fastapi import Header, HTTPException, Request, status, Depends
from sqlalchemy.orm import Session
import ipaddress

from app.database import get_db
from app.models.staff import Staff
from app.config import settings

logger = logging.getLogger(__name__)

PAID_STAFF_STATUS = "Paid Staff"
# The Airtable "Status" value that marks a student, for students-only tabler passes
STUDENT_STATUS = "Student"
# Values of Airtable's "Lifecycle" field (Staff.lifecycle). A Recruit has
# finished recruitment and is in their first 3 months (probation); a Staffer has
# completed them. Recruits can use everything Staffers can, except claiming
# staff passes, being a site admin and the Sublist DJ actions, which stay
# Staffer-only. The other two values, "Lapsed" (a Recruit who left) and "Alum"
# (a Staffer who left), aren't current staff.
RECRUIT = "Recruit"
STAFFER = "Staffer"
CURRENT_LIFECYCLES = frozenset({RECRUIT, STAFFER})
PROMOTIONS_DEPARTMENT = "Promotions"
# Publicity staff the KALX Co-Announce Table at co-announce shows
PUBLICITY_DEPARTMENT = "Publicity"
SUBLIST_DJ_STATUS = "Sublist DJ"
DJ_IN_TRAINING_STATUS = "DJ in training"
# Statuses that make a staff member a DJ (see _is_sublist_dj)
DJ_STATUSES = frozenset({SUBLIST_DJ_STATUS, DJ_IN_TRAINING_STATUS})


def is_ip_in_network(ip_address: str, network: str) -> bool:
    """
    Check if an IP address is within a CIDR network range.

    :param ip_address: IP address to check (e.g., "192.168.1.50")
    :param network: CIDR network (e.g., "192.168.1.0/24")
    :returns: True if IP is in network, False otherwise
    """
    try:
        ip = ipaddress.ip_address(ip_address)
        net = ipaddress.ip_network(network, strict=False)
        return ip in net
    except (ValueError, ipaddress.AddressValueError):
        return False


def check_apache_auth_layer(
    request: Request,
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: str | None = Header(None, alias="X-Forwarded-For"),
    x_dj_network: str | None = Header(None, alias="X-DJ-Network"),
    x_station_office_network: str | None = Header(None, alias="X-Station-Office-Network"),
) -> None:
    """
    Defense-in-depth: verify that Apache authenticated this API request.

    Apache guarantees that every proxied /api/ request carries one of:
    - X-Forwarded-User (OIDC email from mod_auth_openidc), OR
    - X-DJ-Network: 1 (set by Apache for DJ studio network requests), OR
    - X-Station-Office-Network: 1 (set by Apache for station office network requests)

    Client-supplied values are stripped early by Apache to prevent spoofing.
    X-Forwarded-For IP matching is kept as a fallback for the test environment,
    where Apache is not in the path and tests inject the header directly.

    Apache passes /api/ requests without a session through from any network
    (OIDCUnAuthAction pass), so a request with none of the above but with
    X-Forwarded-For, which mod_proxy always adds, is someone signed out
    elsewhere, usually after their session expired. They get a 401, which the
    frontend answers by reloading the page so Apache asks them to sign in.
    Without X-Forwarded-For too, the request didn't come through Apache at all
    — this indicates a server misconfiguration.

    :param request: Incoming HTTP request (for logging the path)
    :param x_forwarded_user: OIDC email set by Apache mod_auth_openidc
    :param x_forwarded_for: Real client IP set by Apache mod_proxy (fallback)
    :param x_dj_network: Set to "1" by Apache for DJ studio network requests
    :param x_station_office_network: Set to "1" by Apache for station office network
        requests
    :raises HTTPException: 401 if Apache forwarded a request with no recognized
        identity or network, or 400 if the request didn't come through Apache
    """
    has_google_identity = bool(x_forwarded_user)
    from_dj_network = x_dj_network == "1"
    from_station_office = x_station_office_network == "1"

    client_ip = x_forwarded_for.split(",")[0].strip() if x_forwarded_for else None
    if not from_dj_network and client_ip:
        from_dj_network = is_ip_in_network(client_ip, settings.dj_studio_network)
    if not from_station_office and client_ip:
        from_station_office = is_ip_in_network(client_ip, settings.station_office_network)

    if has_google_identity or from_dj_network or from_station_office:
        return

    if client_ip:
        logger.info(
            "API request from %s with no Google session outside the trusted networks. "
            "Path: %s",
            client_ip,
            request.url.path,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in required",
        )

    logger.critical(
        "SECURITY: API request received with no X-Forwarded-For. "
        "Apache authentication layer may have been bypassed. Path: %s",
        request.url.path,
    )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Request did not pass through the expected authentication layer",
    )


def _staff_statuses(staff: Staff) -> set[str]:
    return {s.status for s in staff.statuses}


def _staff_departments(staff: Staff) -> set[str]:
    return {d.department for d in staff.departments}


def is_current_staff(staff: Staff | None) -> bool:
    """Return True if *staff* is a Recruit or a Staffer."""
    return staff is not None and staff.lifecycle in CURRENT_LIFECYCLES


def is_student(staff: Staff | None) -> bool:
    """Return True if *staff*'s Airtable "Status" includes "Student"."""
    return staff is not None and STUDENT_STATUS in _staff_statuses(staff)


def is_staffer(staff: Staff | None) -> bool:
    """Return True if *staff* is a Staffer, not a Recruit or former staff."""
    return staff is not None and staff.lifecycle == STAFFER


def current_staff_filter():
    """A query filter matching Staff who are Recruits or Staffers."""
    return Staff.lifecycle.in_(CURRENT_LIFECYCLES)


def can_claim_staff_passes(staff: Staff | None) -> bool:
    """
    Return True if *staff* may claim staff passes, enter the staff pass lottery
    and join the alternate queue. Only Staffers can, not Recruits.
    """
    return is_staffer(staff)


def can_claim_tabler_passes(staff: Staff | None) -> bool:
    """
    Return True if *staff* may claim a tabler pass for the KALX Co-Announce
    Table: current staff (Recruit or Staffer) in the Publicity department.
    """
    return is_current_staff(staff) and PUBLICITY_DEPARTMENT in _staff_departments(staff)


def _is_promotions_staff(staff: Staff) -> bool:
    """
    Return True if a staff member qualifies for the promotions role.

    Promotions role is granted when:
    - They're a Staffer and Status contains 'Paid Staff', OR
    - They're a Recruit or Staffer and Department contains 'Promotions'
    """
    if is_paid_staff(staff):
        return True

    if PROMOTIONS_DEPARTMENT in _staff_departments(staff) and is_current_staff(staff):
        return True

    return False


def _get_promotions_staff_by_email(db: Session, email: str) -> Staff | None:
    """Return the Staff record if the user qualifies for the promotions role, else None."""
    staff = db.query(Staff).filter(Staff.email == email).first()
    if staff and _is_promotions_staff(staff):
        return staff
    return None


def get_current_user_email(
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    db: Session = Depends(get_db),
) -> str | None:
    """
    Extract the current user's effective email from the X-Forwarded-User header,
    honoring an active staging impersonation session.

    :param x_forwarded_user: Email from Apache mod_auth_openidc Google authentication
    :param db: Database session
    :returns: The impersonated user's email if actively impersonating in staging,
        the authenticated email otherwise, or None if not authenticated.
    """
    if not x_forwarded_user:
        return None
    return resolve_effective_email(x_forwarded_user, db)


def require_authentication(
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User")
) -> str:
    """
    Require authentication and return user email.

    :param x_forwarded_user: Email from Apache mod_auth_openidc Google authentication
    :returns: User email
    :raises HTTPException: If not authenticated
    """
    if not x_forwarded_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    return x_forwarded_user


def get_user_role(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> str:
    """
    Determine user role from email.

    Role mapping (checked in order):
    - Staffer with the 'Paid Staff' status → promotions
    - Recruit or Staffer in the 'Promotions' department → promotions
    - Recruit or Staffer → staff
    - otherwise → dj

    :param email: User email from authentication
    :param db: Database session
    :returns: User role: "promotions", "staff", or "dj"
    """
    staff = db.query(Staff).filter(Staff.email == email).first()
    if not staff:
        return "dj"

    if not is_current_staff(staff):
        return "dj"

    if _is_promotions_staff(staff):
        return "promotions"

    return "staff"


def get_user_role_or_dj(
    email: str | None = Depends(get_current_user_email), db: Session = Depends(get_db)
) -> str:
    """
    Determine user role from email, returning "dj" for unauthenticated requests.

    Used on endpoints that must be reachable by unauthenticated DJ studio network
    users.  Any unauthenticated request that reaches this dependency has already
    passed check_apache_auth_layer, so it originates from the DJ studio network.

    Role mapping is identical to get_user_role when an email is present. `email`
    is already impersonation-resolved by `get_current_user_email`, so a
    promotions staff member impersonating another account in staging gets that
    account's role.

    :param email: User's effective email (optional)
    :param db: Database session
    :returns: User role: "promotions", "staff", or "dj"
    """
    if not email:
        return "dj"

    staff = db.query(Staff).filter(Staff.email == email).first()
    if not staff:
        return "dj"

    if not is_current_staff(staff):
        return "dj"

    if _is_promotions_staff(staff):
        return "promotions"

    return "staff"


def resolve_effective_email(email: str, db: Session) -> str:
    """
    Resolve *email* to the identity actually being acted as, honoring an active
    staging impersonation session (a promotions staff member impersonating
    another account to test their view/permissions).

    :param email: The real, authenticated user's email.
    :param db: Database session.
    :returns: The impersonated user's email if *email* has an active
        impersonation session in staging, else *email* unchanged.
    """
    if settings.environment != "staging":
        return email

    from app.models.impersonation_session import ImpersonationSession

    imp = (
        db.query(ImpersonationSession)
        .filter(ImpersonationSession.real_email == email)
        .first()
    )
    return imp.impersonated_email if imp and imp.impersonated_email else email


def get_promotions_staff(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> Staff:
    """
    Get promotions staff member from authenticated user.

    :param email: User email from authentication
    :param db: Database session
    :returns: Staff record for the promotions staff member
    :raises HTTPException: If user does not have the promotions role
    """
    promotions = _get_promotions_staff_by_email(db, email)
    if not promotions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only promotions staff can perform this action",
        )
    return promotions


def _is_department_head(db: Session, staff: Staff) -> bool:
    """Return True if *staff* heads a department (from the Department Heads table)."""
    from app.models.workform_department import DepartmentHead

    return bool(staff.airtable_record_id) and (
        db.query(DepartmentHead)
        .filter(DepartmentHead.staff_airtable_record_id == staff.airtable_record_id)
        .first()
        is not None
    )


def _site_admin_emails() -> set[str]:
    """The emails listed in SITE_ADMIN_EMAILS, lowercased."""
    return {e.strip().lower() for e in settings.site_admin_emails.split(",") if e.strip()}


def is_site_admin(db: Session, staff: Staff | None) -> bool:
    """
    Return True if *staff* is a site admin.

    Site admins are Staffers who head a department, have the Paid Staff
    status, or are listed in SITE_ADMIN_EMAILS. They can use all of KALX Staff
    Admin and the pass giveaway's admin tools.
    """
    if not is_staffer(staff):
        return False
    return (
        PAID_STAFF_STATUS in _staff_statuses(staff)
        or staff.email.lower() in _site_admin_emails()
        or _is_department_head(db, staff)
    )


def is_paid_staff(staff: Staff | None) -> bool:
    """
    Return True if *staff* is a Staffer with the "Paid Staff" status.

    Only they can edit other people's KALX Staff Directory profiles.
    """
    return is_staffer(staff) and PAID_STAFF_STATUS in _staff_statuses(staff)


def is_promotions_admin(staff: Staff | None) -> bool:
    """
    Return True if *staff* is a promotions admin: a Recruit or Staffer in
    the Promotions department.

    Promotions admins can use the pass giveaway's admin tools, and in KALX Staff
    Admin can see the scheduled jobs (without running them) and the pass
    giveaway's audit log entries.
    """
    if not is_current_staff(staff):
        return False
    return PROMOTIONS_DEPARTMENT in _staff_departments(staff)


def get_site_admin(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> Staff:
    """
    Get the site admin making the request.

    Checks the real, signed-in user rather than anyone they are impersonating,
    so a site admin keeps the admin tools while impersonating someone else.

    :param email: User email from authentication
    :param db: Database session
    :returns: Staff record for the site admin
    :raises HTTPException: If the user is not a site admin
    """
    staff = db.query(Staff).filter(Staff.email == email).first()
    if not is_site_admin(db, staff):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only site admins can perform this action",
        )
    return staff


def get_site_or_promotions_admin(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> Staff:
    """
    Get the site admin or promotions admin making the request.

    Checks the real, signed-in user rather than anyone they are impersonating,
    like `get_site_admin`.

    :param email: User email from authentication
    :param db: Database session
    :returns: Staff record for the admin
    :raises HTTPException: If the user is neither a site admin nor a promotions admin
    """
    staff = db.query(Staff).filter(Staff.email == email).first()
    if not (is_site_admin(db, staff) or is_promotions_admin(staff)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only site admins and promotions admins can perform this action",
        )
    return staff


def get_staff_member(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> Staff:
    """
    Get staff member (Recruit or Staffer) from authenticated user.

    In staging, resolves any active impersonation session so that a promotions
    staff member impersonating a staff account acts as that staff member.

    :param email: User email from authentication
    :param db: Database session
    :returns: Staff record
    :raises HTTPException: If user does not have the staff or promotions role
    """
    from app.models.impersonation_session import ImpersonationSession

    effective_email = email
    if settings.environment == "staging":
        imp = (
            db.query(ImpersonationSession)
            .filter(ImpersonationSession.real_email == email)
            .first()
        )
        if imp and imp.impersonated_email:
            effective_email = imp.impersonated_email

    staff = db.query(Staff).filter(Staff.email == effective_email).first()
    if not is_current_staff(staff):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only staff members can perform this action",
        )
    return staff


def _impersonating_dj_network(db: Session, real_email: str | None) -> bool:
    """
    Whether *real_email* is impersonating the DJ studio network in KALX Staff
    Admin. Only in staging, where impersonation exists.
    """
    if not real_email or settings.environment != "staging":
        return False
    from app.models.impersonation_session import ImpersonationSession

    imp = (
        db.query(ImpersonationSession)
        .filter(ImpersonationSession.real_email == real_email)
        .first()
    )
    return bool(imp and imp.impersonate_dj_network)


def check_dj_access(
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: str | None = Header(None, alias="X-Forwarded-For"),
    db: Session = Depends(get_db),
) -> bool:
    """
    Check if user has DJ access.

    DJ access is granted if:
    1. Request is from DJ studio network (no authentication required), OR
    2. User is authenticated and has the promotions role (for testing/support), OR
    3. In staging, user is an authenticated staff member with active Sublist DJ
       status (lets Sublist DJ staff test the DJ view remotely before this is
       rolled out to production), OR
    4. In staging, the signed-in user is impersonating the DJ studio network
       (KALX Staff Admin), as `check_dj_giveaway_access` allows, so caller ID
       can be tried with the studio agent's simulated lines

    :param x_forwarded_user: Email from Apache mod_auth_openidc Google authentication
        (optional)
    :param x_forwarded_for: IP address from proxy
    :param db: Database session
    :returns: True if access is allowed
    :raises HTTPException: If access is denied
    """
    if x_forwarded_for:
        client_ip = x_forwarded_for.split(",")[0].strip()
        if is_ip_in_network(client_ip, settings.dj_studio_network):
            return True

    if x_forwarded_user:
        if _get_promotions_staff_by_email(db, x_forwarded_user):
            return True

        if settings.environment == "staging":
            staff = db.query(Staff).filter(Staff.email == x_forwarded_user).first()
            if staff and _is_sublist_dj(staff):
                return True

        if _impersonating_dj_network(db, x_forwarded_user):
            return True

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=(
            "DJ view requires DJ studio network access or promotions staff authentication"
        ),
    )


def check_dj_giveaway_access(
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: str | None = Header(None, alias="X-Forwarded-For"),
    db: Session = Depends(get_db),
) -> bool:
    """
    Check if user has access to actually record a pass giveaway or attempt.

    Only DJs actually at the station can perform this action. Unlike
    check_dj_access, authenticating as promotions staff is not sufficient —
    promotions staff can view the DJ view (to preview how a show they're
    promoting will appear on-air) but aren't physically in the DJ studio.

    Access is granted if:
    1. Request is from DJ studio network (no authentication required — this
       is the normal path, since DJs on-air don't log in), OR
    2. In staging, the signed-in user is impersonating the DJ studio network
       (KALX Staff Admin), so the impersonator can test the real giveaway
       flow, win frequency checks included, OR
    3. In staging, user is an authenticated staff member with active Sublist DJ
       status, or is impersonating one (lets Sublist DJ staff test the full
       giveaway flow remotely before this is rolled out to production)

    :param x_forwarded_user: Email from Apache mod_auth_openidc Google authentication
        (optional)
    :param x_forwarded_for: IP address from proxy
    :param db: Database session
    :returns: True if access is allowed
    :raises HTTPException: If access is denied
    """
    if x_forwarded_for:
        client_ip = x_forwarded_for.split(",")[0].strip()
        if is_ip_in_network(client_ip, settings.dj_studio_network):
            return True

    if x_forwarded_user and settings.environment == "staging":
        from app.models.impersonation_session import ImpersonationSession

        if _impersonating_dj_network(db, x_forwarded_user):
            return True
        imp = (
            db.query(ImpersonationSession)
            .filter(ImpersonationSession.real_email == x_forwarded_user)
            .first()
        )
        effective_email = (
            imp.impersonated_email if imp and imp.impersonated_email else x_forwarded_user
        )
        staff = db.query(Staff).filter(Staff.email == effective_email).first()
        if staff and _is_sublist_dj(staff):
            return True

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Recording a giveaway requires DJ studio network access",
    )


def check_station_office_access(
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: str | None = Header(None, alias="X-Forwarded-For"),
    x_station_office_network: str | None = Header(None, alias="X-Station-Office-Network"),
    db: Session = Depends(get_db),
) -> bool:
    """
    Check if user has station office access (required for winner search).

    Access is granted if:
    1. Request is from station office network (no authentication required), OR
    2. User is authenticated and has the promotions role (for testing/support)

    :param x_forwarded_user: Email from Apache mod_auth_openidc Google authentication
        (optional)
    :param x_forwarded_for: IP address from proxy
    :param x_station_office_network: Set to "1" by Apache for station office network
        requests
    :param db: Database session
    :returns: True if access is allowed
    :raises HTTPException: If access is denied
    """
    if x_station_office_network == "1":
        return True

    if x_forwarded_for:
        client_ip = x_forwarded_for.split(",")[0].strip()
        if is_ip_in_network(client_ip, settings.station_office_network):
            return True

    if x_forwarded_user:
        if _get_promotions_staff_by_email(db, x_forwarded_user):
            return True

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=(
            "Winner search requires station office network access or promotions staff"
            " authentication"
        ),
    )


def _is_sublist_dj(staff: Staff) -> bool:
    """
    Return True if a staff member is a Staffer and a DJ.

    Both the "Sublist DJ" and "DJ in training" statuses count.

    :param staff: Staff record
    :returns: True if they are a Staffer with a DJ status
    """
    return is_staffer(staff) and bool(DJ_STATUSES & _staff_statuses(staff))


def get_sublist_dj_staff(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> Staff:
    """
    Get staff member with Sublist DJ status from authenticated user.

    In staging, resolves any active impersonation session so that a promotions
    staff member impersonating a Sublist DJ account can test the feature.

    :param email: User email from authentication
    :param db: Database session
    :returns: Staff record for the Sublist DJ
    :raises HTTPException: If user does not have Sublist DJ status
    """
    from app.config import settings
    from app.models.impersonation_session import ImpersonationSession

    effective_email = email
    if settings.environment == "staging":
        imp = (
            db.query(ImpersonationSession)
            .filter(ImpersonationSession.real_email == email)
            .first()
        )
        if imp and imp.impersonated_email:
            effective_email = imp.impersonated_email

    staff = db.query(Staff).filter(Staff.email == effective_email).first()
    if not staff or not _is_sublist_dj(staff):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Sublist DJ staff can perform this action",
        )
    return staff


def require_promotions_or_staff(
    email: str = Depends(require_authentication), db: Session = Depends(get_db)
) -> tuple[str, Staff]:
    """
    Require that user is either promotions staff or staff member.

    In staging, resolves any active impersonation session so that a promotions
    staff member impersonating a staff account acts as that staff member.

    :param email: User email from authentication
    :param db: Database session
    :returns: Tuple of (role, user_record) where role is "promotions" or "staff"
    :raises HTTPException: If user is neither promotions staff nor current staff member
    """
    from app.models.impersonation_session import ImpersonationSession

    effective_email = email
    if settings.environment == "staging":
        imp = (
            db.query(ImpersonationSession)
            .filter(ImpersonationSession.real_email == email)
            .first()
        )
        if imp and imp.impersonated_email:
            effective_email = imp.impersonated_email

    staff = db.query(Staff).filter(Staff.email == effective_email).first()
    if not staff:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires promotions staff or staff member authentication",
        )

    if _is_promotions_staff(staff):
        return ("promotions", staff)

    if is_current_staff(staff):
        return ("staff", staff)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="This action requires promotions staff or staff member authentication",
    )


def require_staff_pass_claimant(
    user_info: tuple[str, Staff] = Depends(require_promotions_or_staff),
) -> tuple[str, Staff]:
    """
    Like `require_promotions_or_staff`, but only for staff who may claim staff
    passes (see `can_claim_staff_passes`). Guards claiming a staff pass,
    entering the staff pass lottery and joining the alternate queue.

    :param user_info: (role, staff) from `require_promotions_or_staff`
    :returns: The same (role, staff) tuple
    :raises HTTPException: 403 if the staff member is a Recruit, not yet a Staffer
    """
    if not can_claim_staff_passes(user_info[1]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff passes open to you once you're a Staffer",
        )
    return user_info
