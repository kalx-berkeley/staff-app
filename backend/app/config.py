"""Configuration management for the application."""

import os
from typing import Optional
from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict

# The test suite ignores .env so it runs with the same settings locally as in
# CI, where there is no .env.
ENV_FILE: Optional[str] = None if os.getenv("TESTING") == "1" else ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Unknown keys are ignored rather than stopping the backend from starting,
    # so a leftover line in .env can't take a deploy down. main.py logs them
    # as errors at startup (unknown_env_file_keys).
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    # Database
    database_url: str = "sqlite:///./staff-app.db"

    # Airtable
    airtable_api_key: Optional[str] = None
    airtable_base_id: Optional[str] = None
    airtable_table_name: str = "Online Staff App Directory"
    # Table that the staff table's "Department" linked-record field links to.
    # Its "Department" (primary) field holds each department's name.
    airtable_departments_table_name: str = "Department Heads"
    # Whether the app may change the staff table (AIRTABLE_TABLE_NAME): staff
    # editing their details on the Staff Directory's profile page (and Paid
    # Staff anyone's), and department heads adding people to their department
    # from the workforms People page. Those controls are always shown, but
    # greyed out while this is off. Turn it on only once AIRTABLE_API_KEY can
    # write to the staff table.
    airtable_staff_edit_enabled: bool = False
    # Where the Airtable sync stores resized staff directory photos. Relative
    # paths are relative to the backend's working directory; in deployments
    # that's backend/, so this is backend/data/staff_photos alongside the
    # database, which deploys leave in place.
    staff_photo_dir: str = "data/staff_photos"
    # KALX Workforms: the table submitted workforms are written to. Staging uses
    # "Testing Workforms"; production sets "Workforms" (same structure).
    airtable_workforms_table_name: str = "Testing Workforms"
    # Maps each department (the "Department" primary field, its name) to its
    # heads ("Department Heads", linked to the staff table). Its departments
    # are the departments a workform can report hours in.
    airtable_department_heads_table_name: str = "Department Heads"

    # Whether the KALX Workforms sub-site is on: its API, scheduled jobs and
    # Airtable syncs, and its home page card. Off by default; deploy.yml turns
    # it on in staging only while the sub-site is under construction.
    workforms_enabled: bool = False
    # Whether the DJ pages on the DJ studio network connect to the studio agent
    # for caller ID (docs/pass-giveaway/studio-agent.md). Off by default, so
    # releases can go out before the agent is installed and calibrated: with
    # it off, the pages never connect to localhost or report the agent's
    # status. The abusive callers list works either way.
    caller_id_enabled: bool = False
    # KALX Workforms: a month's workform is due by the end of this day of the
    # following month (Pacific time); later submissions are marked late.
    workforms_deadline_day: int = 5
    # Whether to send the workforms reminder and review emails. Off while the
    # sub-site is under construction and not the official way to submit.
    workforms_emails_enabled: bool = False
    # The department whose heads review departments that have no head, and
    # department heads' own hours.
    workforms_operations_department: str = "Operations"
    # Whether the KALX Staff Directory sub-site is on: its API, scheduled jobs,
    # home page card and KALX Staff Admin section. Off by default; deploy.yml
    # turns it on in staging only while the sub-site is under construction.
    directory_enabled: bool = False

    # Spinitron
    spinitron_api_key: Optional[str] = None

    # Spinitron persona IDs that represent a rotating slot rather than a specific DJ
    # (e.g. "DJ Trainee", "KALX Overnights") — comma-separated. A show hosted by one
    # of these is treated the same as a show with no persona listed at all: the
    # on-air schedule sync stores no DJ name for it, and the DJ pages treat its
    # slot as no one on air, so giveaways then are unattributed. This list, not
    # Spinitron's playlist `automation` flag, is how the app knows a slot has no
    # live DJ (KALX Overnights is pre-recorded).
    # Current list: DJ Trainee (176287), Special Events Staff (186839),
    # KALX Overnights (169919), Sports Staff (195674), Campus Podcasts (176342),
    # Rotating Dj (193517).
    spinitron_placeholder_persona_ids: str = "176287,186839,169919,195674,176342,193517"
    # Spinitron show titles that aren't a DJ or specialty show anyone could be
    # pre-assigned passes for — comma-separated, matched case-insensitively.
    # FREEFORM is the default title Spinitron gives a regular DJ's show, used
    # when the DJ hasn't named it (DJs are encouraged to, so most regular shows
    # have their own titles; a title other than FREEFORM doesn't make a show a
    # specialty show). OVERNIGHTS is pre-recorded with no live DJ. They're left
    # out of every DJ name suggestion and autocomplete.
    spinitron_non_dj_show_titles: str = "FREEFORM,OVERNIGHTS"
    # Spinitron show titles of the slots with no DJ in the studio, the only
    # time the station ID lookup calls MusicBrainz (station ID spec, decision
    # 7) — comma-separated, matched case-insensitively. OVERNIGHTS is
    # pre-recorded.
    station_id_lookup_show_titles: str = "OVERNIGHTS"

    # Authentication
    dj_studio_network: str = "192.168.1.0/24"
    station_office_network: str = "192.168.0.0/16"
    # Extra site admins, besides department heads and Paid Staff: a
    # comma-separated list of emails, matched case-insensitively. They must
    # still be Active staff. Set per environment via SITE_ADMIN_EMAILS.
    site_admin_emails: str = ""

    # CORS - comma-separated list of allowed origins
    # For production, set to your actual domain(s)
    # Example: "https://promotions.example.com,https://www.example.com"
    cors_origins: str = "http://localhost:3000,http://localhost:3001"

    # Environment - controls staging-only features
    environment: str = "production"

    # The deployed build: the release tag in production, the commit in staging.
    # Deploys set this to match the frontend's build-time version, and open tabs
    # reload when the two differ (see useNewVersionCheck.ts). Unset in local dev.
    app_version: Optional[str] = None

    # Contact URL included in User-Agent for external API requests
    api_contact_url: str = "https://cs.cementhorizon.com/contact/"

    # Email notifications via the OS's local SMTP relay
    email_from_address: str = "noreply@kalx.berkeley.edu"
    # Display name shown with the From address, as "Name <address>"
    email_from_name: str = "KALX Staff App"
    local_smtp_host: str = "localhost"
    local_smtp_port: int = 25

    # Venue logo storage directory (must be writable)
    venue_logo_dir: str = "./data/venue-logos"

    # Base URL for frontend links included in emails. Must be set per-environment
    # (deploy.yml derives this from SITE_DOMAIN: https://staff.<SITE_DOMAIN> in
    # production, https://staff.stage.<SITE_DOMAIN> in staging) — otherwise emails
    # sent from staging link back to production, or vice versa.
    frontend_base_url: str = "https://staff.kalx.berkeley.edu"

    # Webmaster email address for receiving user feedback
    webmaster_email: Optional[str] = None

    # Feature bin (KALX music library new-arrivals) Google Sheet, fetched nightly.
    # Not given a default here since the sheet ID isn't public data and this repo
    # is public — set via the FEATURE_BIN_SHEET_ID/FEATURE_BIN_SHEET_GID env vars.
    # FeatureBinService treats the feature as disabled when either is unset.
    # Currently a public sheet fetched via CSV export; no auth required. If it
    # becomes restricted, FeatureBinService.fetch_sheet_csv is the only place that
    # needs to change (e.g. to an authenticated Sheets API v4 call).
    feature_bin_sheet_id: Optional[str] = None
    feature_bin_sheet_gid: Optional[str] = None

    # KALX Live! (weekly in-studio live band performances) public Google
    # Calendar, fetched nightly as an ICS export. Not given a default here
    # since this repo is public — set via the KALX_LIVE_CALENDAR_ID env var.
    # KalxLiveService treats the feature as disabled when unset.
    kalx_live_calendar_id: Optional[str] = None


def unknown_env_file_keys(env_file: Optional[str] = ENV_FILE) -> list[str]:
    """
    The keys in a .env file that aren't settings, which the backend ignores.

    :param env_file: The .env file to check, or None for none
    :returns: The unknown keys, sorted, as written in the file
    """
    if env_file is None or not os.path.exists(env_file):
        return []
    known = set(Settings.model_fields)
    return sorted(key for key in dotenv_values(env_file) if key.lower() not in known)


# Global settings instance
settings = Settings(_env_file=ENV_FILE)
