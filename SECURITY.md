# Security Policy

## Reporting Security Vulnerabilities

If you discover a security vulnerability in this project, please report it responsibly:

1. **Do NOT** open a public GitHub issue
2. Email the maintainers directly with details
3. Allow reasonable time for a fix before public disclosure

## Security Best Practices for Deployment

### ⚠️ CRITICAL: Before Production Deployment

This application contains template configuration files with placeholder values. **You MUST update these before deploying to production:**

#### 1. Apache Configuration (`apache/sites/auth.conf` and `apache/sites/staff.conf`)

**Required changes (must be identical in both files):**
- Replace `YOUR_GOOGLE_CLIENT_ID` with your Google OAuth2 client ID
- Replace `YOUR_GOOGLE_CLIENT_SECRET` with your Google OAuth2 client secret
- Replace `YOUR_OIDC_CRYPTO_PASSPHRASE` with a random passphrase: `openssl rand -base64 32`

#### 2. Environment Variables (`backend/.env`)

**Required configuration:**
```bash
# Update with your actual DJ studio network
DJ_STUDIO_NETWORK=192.168.1.0/24  # Example: adjust to your network

# For production, set to your actual domain(s)
CORS_ORIGINS=https://promotions.example.com

# If using Airtable integration
AIRTABLE_API_KEY=your_actual_api_key
AIRTABLE_BASE_ID=your_actual_base_id
```

#### 3. GitHub Secrets and Variables

Ensure all GitHub secrets and variables are properly configured per environment (staging and production):

**Variables:**
- `SITE_DOMAIN` - Your application domain
- `DJ_STUDIO_NETWORK` - DJ studio network CIDR
- `NETBIRD_HOSTNAME` - Netbird hostname (the bare peer hostname, not the FQDN — no domain suffix)

**Secrets:**
- `NETBIRD_SETUP_KEY` - Netbird setup key
- `SSH_PRIVATE_KEY` - SSH private key for deployment
- `AIRTABLE_API_KEY` - Airtable API key (optional)
- `AIRTABLE_BASE_ID` - Airtable base ID (optional)

**Note**: These are configured in GitHub environment settings (staging and production), so they have the same names but different values per environment.

### Security Features

This application implements several security best practices:

#### Authentication & Authorization
- **Three-path authentication**: every request is authenticated at the Apache layer by a valid
  Google OIDC session, a source IP in the DJ studio network, or a source IP in the station office
  network. Requests from anywhere else without a session are redirected to Google login; there is
  no anonymous access from outside those two networks. See
  [Guest Access From Trusted Networks](#guest-access-from-trusted-networks) for what the two
  networks can reach without a login.
- **Role-Based Access Control (RBAC)**: Three distinct roles (promotions, staff, DJ) enforced by
  the backend. The promotions and staff roles need the Airtable lifecycle "Staffer" or "Recruit"
  (in their first 3 months), which the nightly sync imports. Recruits can use everything
  Staffers can except claiming staff passes, entering the staff pass lottery and joining the
  alternate list (`auth.require_staff_pass_claimant`), the Sublist DJ actions and being a site
  admin, which are only for Staffers.
- **Admin groups**: the admin tools check two groups, both worked out from the real signed-in user
  (never anyone they're impersonating):
  - *Site admins* (`auth.get_site_admin`): Staffers who are department heads (from the
    "Department Heads" table), Paid Staff, or listed in `SITE_ADMIN_EMAILS`. They can use all of
    KALX Staff Admin (`/admin/`), including running jobs and staging impersonation, and the pass
    giveaway's admin page.
  - *Promotions admins*: Recruits and Staffers in the Promotions department. They can use the pass
    giveaway's admin page, and in KALX Staff Admin can see the scheduled jobs (without running
    them) and the pass giveaway's audit log entries only (`auth.get_site_or_promotions_admin`,
    with the audit log filtered by its `area` column).
  Both groups can use KALX Staff Analytics (`/analytics/`), which shows pass giveaway winners'
  names and phone numbers, signed-in staff's active days and short link use (counts only).
- **Restricted venue and promoter contacts**: a site admin can restrict a venue's or promoter's
  contacts (`contacts_restricted`). Only site admins and that venue's or promoter's own
  promotions reps then get the contacts in any API response; `GuestRedactingRoute` removes them
  from everyone else's (`pass_giveaway/contacts_visibility.py`). While they're restricted, only
  those people can change the contacts or the reps list, so nobody can add themselves as a rep to
  read them. Unlike the admin groups above, these checks use the impersonated user, so staging
  impersonation shows exactly what that person sees.
- **Defense-in-depth authentication check**: the backend independently verifies that every `/api/`
  request carries a Google identity (`X-Forwarded-User`) or comes from the DJ studio or station
  office network. If neither is present, the request is rejected with HTTP 400 and a CRITICAL
  log entry is emitted, indicating a server misconfiguration or Apache bypass.
- **Header-Based Identity**: Apache removes any client-supplied `X-Forwarded-User`,
  `X-Forwarded-For`, `X-DJ-Network` and `X-Station-Office-Network` headers, then sets
  `X-Forwarded-User` only from a verified OIDC email claim and the network headers only from the
  real source IP. `backend/tests/common/test_apache_config.py` checks both staff VirtualHosts
  still do this.

#### Network Security
- **HTTPS Enforcement**: All HTTP traffic redirected to HTTPS
- **Security Headers**: HSTS, X-Frame-Options, X-Content-Type-Options, etc.
- **Service Isolation**: Backend binds to 127.0.0.1 only
- **Reverse Proxy**: Apache handles SSL termination, authentication, and request routing

#### Application Security
- **Input Validation**: Pydantic schemas with length constraints
- **SQL Injection Protection**: SQLAlchemy ORM with parameterized queries
- **CORS Configuration**: Configurable allowed origins
- **Error Handling**: Sanitized error messages without internal details

#### Infrastructure Security
- **User Separation**: Backend service runs as non-root `staff-app` user
- **Systemd Hardening**: NoNewPrivileges, PrivateTmp, ProtectSystem
- **Netbird Mesh Network**: Secure deployment without exposing SSH to internet
- **Automated Deployments**: GitHub Actions with secrets management

### DJ Studio Network Configuration

The `DJ_STUDIO_NETWORK` setting (set in both Apache and the backend `.env`) allows DJs to access
the system from specific IP addresses without a Google login. This is critical for live broadcast
workflow where the studio computer is shared and signing in with a personal account is impractical.

Both Apache and the backend check this CIDR independently:
- **Apache**: serves DJ-accessible paths without requiring an OIDC session
  (`OIDCUnAuthAction pass`) and marks DJ studio network requests for the backend (`X-DJ-Network`).
- **Backend**: verifies the originating IP in the defense-in-depth check and grants DJ-specific
  endpoint access (`check_dj_access`) for requests from this range.

**Security considerations:**
- Use the most restrictive CIDR range possible
- Single IP: `192.168.1.100/32`
- Small subnet: `192.168.1.0/28` (16 addresses)
- Larger subnet: `192.168.1.0/24` (256 addresses)

**Avoid:**
- Using public IP ranges
- Using overly broad ranges (e.g., `0.0.0.0/0`)
- Exposing this to untrusted networks

### Public Health Check

`GET /api/health` is the only API route open to everyone, with no login or trusted network, so
an uptime monitor outside the server can call it. It answers only `{"status": "ok"}`, or
`{"status": "failing"}` with a 503. The reason is only in the backend's log.

### Guest Access From Trusted Networks

Two networks can use parts of the Radio Pass Giveaway without a Google login. Apache lets their
requests through, and the backend decides what each request may do.

| Network | Setting | Pages | Why |
|---|---|---|---|
| DJ studio | `DJ_STUDIO_NETWORK` | `/pass-giveaway/dj` and the KALX Staff Guide (`/guide/`) only (Apache redirects every other page to `/pass-giveaway/dj`) | DJs give away passes on air from a shared studio computer |
| Station office | `STATION_OFFICE_NETWORK` | `/pass-giveaway/` pages, the home page (`/`) and the KALX Staff Guide (`/guide/`); other pages ask for a login | Office staff look up winners by phone when they collect passes, and find the pass giveaway from the home page |

Each network's range is set twice, and both must match: in the backend's `.env` (the Setting
column) and in Apache's `kalx-variables.conf` (`KALX_DJ_STUDIO_NETWORK` and
`KALX_STATION_OFFICE_NETWORK` for production, `KALXSTAGE_*` for staging, each read only by that
environment's site files).

The home page is the same public `index.html` as every other page. A guest there sees only the
Radio Pass Giveaway and KALX Staff Guide cards, and the station office a "Staff? Sign in" link;
it calls no API a guest couldn't already call from `/pass-giveaway/`.

The KALX Staff Guide is static pages with no data from the app in them: its recordings are made
from invented seed data (`backend/scripts/seed_guide.py`), never from real staff or shows.

Without a login, guests from these networks can:
- see who they are to the app (`GET /api/users/me` reports a guest);
- see the deployed version (`GET /api/version`), so an open tab knows when to reload;
- browse shows, venues, Specialty Music Shows and Talk & Info Shows, including each show's passes (with contact details
  removed, as described below);
- search winners by phone and release a winner (winner search);
- record a guest session for KALX Staff Analytics (`POST /api/pass-giveaway/analytics/session`).

DJ studio guests can also:
- give away passes, record failed giveaway attempts and check winner eligibility;
- correct the name, phone and email of a winner recorded while the same persona or show was
  on air, within 4 hours of the giveaway and before the show closes;
- see the on-air identity's giveaways and pre-assigned passes, and who is on air;
- see and dismiss spin matches;
- see and dismiss station ID notifications (`/api/dj/station-id-matches`), and vote on them:
  whether the spin's artist is the same band as the station ID's, a different one, or the
  station ID isn't from an artist. Votes are credited to who is on air (and the signed-in
  staff member, if any), count once per persona, and only change which notifications
  show; recordings and names come from admins' uploads;
- look up a calling number's current staff (`GET /api/dj/caller-lookup`), for caller ID: it
  returns only the staff members' names and DJ names, never a phone number or email, and only
  for a full 10-digit number;
- see the abusive (prohibited) callers list, with its notes, and add numbers and notes, remove
  a number, and edit or delete the notes written while the same persona or show was on air
  (`/api/dj/prohibited-callers`). Changes are credited to who is on air and audit-logged; a
  removed number stays in the database, and only a site or promotions admin can restore it or
  change a number;
- reserve an unclaimed pass pair for today for the on-air persona (a current staff member's),
  Specialty Music Show or Talk & Info Show ("Clothespin"), and remove a pre-assignment to it;
- record visits to a show's "I'm off the mic" page, for KALX Staff Analytics
  (`/api/pass-giveaway/analytics/giveaway-visits`).

Caller ID itself never goes through the server: the studio agent on the DJ studio Mac
(`studio-agent/`, `docs/pass-giveaway/studio-agent.md`) sends calls to the DJ pages over
`wss://localhost`. It listens on loopback only, so other computers can't reach it, and accepts
WebSocket connections only from the staff site's production and staging origins, so other
websites open on the Mac can't read callers' numbers. Its TLS certificate comes from a CA the
agent created on that Mac, trusted in that login keychain; the CA's key never leaves the Mac.

Who is on air is decided by the server from the Spinitron schedule and recent spins
(`backend/app/pass_giveaway/services/on_air_identity.py`), never from anything the page types.
The page can only ask to switch early to the next slot (the `X-DJ-Switch-To` header), which the
server honours only in the last 10 minutes before that slot starts.

The KALX Staff Analytics tracking routes only record an event. They accept a few short,
validated fields, return nothing, and are rate-limited per IP address. The metrics themselves
(`/api/analytics`) need a login as a site admin or promotions admin.

Guests cannot reach anything else, including the KALX Staff Directory, KALX Workforms, user
profiles and preferences, promoters, the admin pages, or any create/edit/delete action for shows, venues and
promoters. Those require a Google login, and the backend checks the role.

The exact list of routes each kind of guest can reach is the allowlist in
`backend/tests/common/test_guest_access.py`. That test calls every API route as each kind of
guest and fails if the routes that answer differ from the allowlist, so a route can't be opened
to guests by accident. Opening a route to guests means updating that allowlist and this section.

**Contact details guests get:** responses to guests are shared with signed-in users, so
`backend/app/pass_giveaway/guest_redaction.py` removes the contact details guests don't need
before a response goes out:
- Every guest: staff phones and emails, winner emails, and the promotions, venue and
  specialty-show owner contacts. Also each show's staff instructions and each venue's default
  staff instructions, which promotions reps write for staff only, never for DJs.
- Station office guests: winner phone numbers too, except in winner search results.
- DJ studio guests keep winner names and phone numbers, which the DJ view shows for each show's
  previous winners and the DJ's own giveaways.
- DJ studio guests also get the winner's email from `GET /api/passes/{pass_id}/winner`, which
  answers only while the persona or show credited with the giveaway is on air, within 4 hours,
  so the DJ can correct it. Anyone at the studio computer during that time can read it.

Every pass giveaway router applies this, so new endpoints are covered. The redaction tests in
`backend/tests/common/test_guest_access.py` seed contact details and fail if any guest-reachable
route returns them.

### Regular Security Maintenance

#### SSL/TLS Certificates
- Certificates are automatically renewed by certbot
- Verify renewal: `sudo certbot renew --dry-run`
- Monitor expiration dates

#### Dependency Updates
- Regularly update Python dependencies: `pip install --upgrade -r requirements.txt`
- Update Node.js dependencies: `npm update`
- Monitor security advisories for dependencies

#### Log Monitoring
- Review Apache logs: `/var/log/apache2/promotions-*.log`
- Review backend logs: `journalctl --user -u staff-app-backend-production` (staging: `staff-app-backend-staging`)
- Backend log lines from requests show the signed-in user's email and IP address, or `not-logged-in` and the IP address for guests, so the journal records who requested which URLs. Limit who can read it accordingly.
- The app emails `WEBMASTER_EMAIL` about errors (see "Problem emails" in `README.md`), with email addresses, phone numbers and URL query strings removed. The full errors are only in the log
- Look for suspicious patterns, failed authentication attempts, unusual traffic

#### Database Backups
- Implement automated daily backups
- Test backup restoration regularly
- Store backups securely off-site

#### Access Review
- Regularly review Google Workspace/Airtable user accounts
- Remove accounts for departed staff in Airtable (Airtable sync will revoke access)
- Audit role assignments, including the site admins listed in `SITE_ADMIN_EMAILS` for each
  GitHub environment

### Security Checklist

Before deploying to production, verify:

- [ ] Configured Google OAuth2 client ID and secret in Apache config
- [ ] Generated and set `OIDCCryptoPassphrase` in Apache config
- [ ] Registered correct redirect URI in Google Cloud Console
- [ ] Updated all domain placeholders to actual production domain
- [ ] Configured actual DJ studio network CIDR range
- [ ] Configured CORS_ORIGINS for production domain
- [ ] Set up all required GitHub secrets
- [ ] Verified SSL certificates are valid and auto-renewing
- [ ] Configured firewall to only allow ports 80, 443, and 22
- [ ] Enabled and tested automated database backups
- [ ] Reviewed and tested all authentication flows
- [ ] Verified backend service is running as non-root user
- [ ] Tested DJ network access from actual DJ studio
- [ ] Reviewed Apache security headers configuration
- [ ] Set up log monitoring and alerting
- [ ] Documented incident response procedures

### Known Security Considerations

#### DJ Network Bypass
The DJ studio network bypass is intentional to support live broadcast workflow. This means:
- Anyone on the DJ studio network can access DJ endpoints without authentication (see
  [Guest Access From Trusted Networks](#guest-access-from-trusted-networks); the same applies to
  winner search from the station office network)
- Ensure the DJ studio network is physically secure
- Consider additional network segmentation if needed
- Monitor DJ endpoint access in logs

#### SQLite Database
The application uses SQLite for simplicity. For production:
- SQLite is appropriate for this use case (low concurrent writes)
- Database file permissions are restricted to the `staff-app` user
- Regular backups are essential (no built-in replication)
- Consider PostgreSQL for higher-scale deployments

#### Airtable Integration
If using Airtable sync:
- API keys are stored in environment variables (acceptable practice)
- Sync process can add/remove users automatically
- Ensure Airtable access is properly secured
- Monitor sync logs for unexpected changes
- KALX Workforms writes to the base: the token needs write access to the workforms table
  (`AIRTABLE_WORKFORMS_TABLE_NAME`). Every workforms endpoint requires a Google login and
  being a Recruit or Staffer; review endpoints also require being a department head (from the "Department Heads"
  table), and a head can't decide on their own hours unless they head Operations. Every
  submission and decision is recorded in `audit_log`.
- Staff Directory profile pages (`/api/directory/{id}/profile`, which include the Sublist DJ
  checklist and the person's workforms hours) are visible only to that person and to site admins,
  as are the read-only workforms views at `/api/workforms/staff/...`. The site admin check uses
  the real signed-in user, never someone they're impersonating.
- Profile editing writes to the staff table and is off until `AIRTABLE_STAFF_EDIT_ENABLED` is
  set; it then needs a token with write access to `AIRTABLE_TABLE_NAME`. Staff can edit only
  their own profile, and Staffers with Paid Staff status anyone's (other site admins can see other people's
  profiles but not edit them). The Paid Staff check uses the real signed-in user. Every change is recorded in `audit_log`.

### Incident Response

If you suspect a security incident:

1. **Immediate Actions:**
   - Review recent logs for suspicious activity
   - Check Apache auth logs for unauthorized access attempts
   - Verify database integrity
   - Review recent deployments

2. **Containment:**
   - Revoke Google OAuth credentials if compromised
   - Block suspicious IP addresses at firewall level
   - Consider taking the service offline if actively exploited

3. **Investigation:**
   - Preserve logs for analysis
   - Identify scope of compromise
   - Determine attack vector
   - Document timeline of events

4. **Recovery:**
   - Restore from clean backup if needed
   - Rotate Google OAuth credentials
   - Apply security patches
   - Verify system integrity before bringing back online

5. **Post-Incident:**
   - Document lessons learned
   - Update security procedures
   - Implement additional controls if needed
   - Notify affected users if required

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.x.x   | :white_check_mark: |

## Security Updates

Security updates will be released as needed. Monitor the repository for:
- Security advisories
- Dependency updates
- Configuration recommendations

## Additional Resources

- [Setup Guide](SETUP_GUIDE.md) - Complete setup, security, and deployment guide
- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [FastAPI Security](https://fastapi.tiangolo.com/tutorial/security/)
- [Apache Security Tips](https://httpd.apache.org/docs/2.4/misc/security_tips.html)
- [mod_auth_openidc](https://github.com/OpenIDC/mod_auth_openidc)
