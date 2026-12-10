"""
FSDK Starter — Single-file Flask backend wiring all foundation-sdk domains.

This is a template app demonstrating how to wire every foundation-sdk domain
into a working backend. Clone this, customize, and build your product on top.

Domain wiring order (dependency-driven):
  1. Flask app + config
  2. Database
  3. Audit service (no deps — other services optionally depend on it)
  4. Email
  5. MFA (depends on email)
  6. Auth + Users (depends on MFA for admin wiring)
  7. Lifecycle hooks
  8. Admin user service (depends on MFA, audit)
  9. Media
  10. Reviews (stateless)
  11. Flask-Login
  12. CORS
  13. Flask-Smorest API
  14. Blueprint registration
  15. Optional domains (billing, tenancy, LLM) — env-gated
"""

import os
import sys
from dotenv import load_dotenv


def dotenv_skipped() -> bool:
    """True when ``FOUNDATION_SKIP_DOTENV`` is 1/true/yes/on (same values as foundation-sdk's ``env_flag``).

    The test suite sets it (``server/tests/conftest.py``) so a developer's ``server/.env`` can't override the
    throwaway test settings (DB file, empty mail key, ...). foundation-sdk >= 7ee8a6f1 reads the same variable and
    then skips its own import-time cwd ``.env`` load. Defined here rather than imported, so it also works with an
    older foundation-sdk.
    """
    return os.getenv('FOUNDATION_SKIP_DOTENV', '').strip().lower() in ('1', 'true', 'yes', 'on')


if not dotenv_skipped():
    load_dotenv(override=True)

# ============================================================================
# 1. Flask App + Config
# ============================================================================

from flask import Flask, jsonify
from foundation.core.config import config
from foundation.core.logging_config import setup_logging, get_logger

setup_logging(config)
logger = get_logger('starter')

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-change-in-production')
app.config['DEBUG'] = config.DEBUG
app.config['BASE_URL'] = os.getenv('BASE_URL', 'http://localhost:5001')
app.config['APP_NAME'] = os.getenv('APP_NAME', 'FSDK Starter')

# Session cookies
# SameSite=None requires Secure (HTTPS). In local dev over HTTP, use Lax.
_is_dev = os.getenv('ENVIRONMENT', 'development') == 'development'
app.config['SESSION_COOKIE_SECURE'] = not _is_dev
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax' if _is_dev else 'None'

# ============================================================================
# 2. Database
# ============================================================================

from foundation.database.session import db

app.config['SQLALCHEMY_DATABASE_URI'] = config.SQLALCHEMY_DATABASE_URI
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

# ============================================================================
# 3. Audit Service (no dependencies — others depend on it)
# ============================================================================

from foundation.audit import configure_audit

configure_audit(app, app_id='fsdk-starter')

# ============================================================================
# 4. Email
# ============================================================================

from foundation.email import configure_email
from foundation.email.providers.console_adapter import ConsoleEmailAdapter

# foundation's configure_email() refuses to register an adapter that cannot send
# (email.adapter_dead) or that has no default From address
# (email.no_default_sender); in production it also refuses a sender with no
# dotted domain (noreply@localhost). So the app decides its transport and sender
# explicitly:
#   * RESEND_API_KEY set     -> Resend
#   * unset, dev / testing   -> ConsoleEmailAdapter (emails are LOGGED, not sent)
#   * unset, production      -> refuse to boot
# EMAIL_FROM is the From address for every adapter; production must set it.
_environment = os.getenv('ENVIRONMENT', 'development').strip().lower()
_email_from = os.getenv('EMAIL_FROM', '').strip()
if not _email_from:
    if _environment == 'production':
        raise RuntimeError(
            'EMAIL_FROM must be set in production (a sender on a domain verified '
            'with your email provider, e.g. noreply@yourdomain.com)'
        )
    _email_from = 'noreply@localhost'
app.config['EMAIL_DEFAULT_SENDER'] = _email_from   # Resend
app.config['MAIL_DEFAULT_SENDER'] = _email_from    # Flask-Mail / console

_resend_api_key = os.getenv('RESEND_API_KEY', '').strip()
if _resend_api_key:
    app.config['RESEND_API_KEY'] = _resend_api_key
    configure_email(app)
elif _environment == 'production':
    raise RuntimeError(
        'RESEND_API_KEY must be set in production: without it no email '
        '(password reset, invites, MFA codes) is delivered'
    )
else:
    configure_email(app, adapter=ConsoleEmailAdapter())

# ============================================================================
# 5. MFA (depends on email service)
# ============================================================================

from foundation.mfa import MfaService

_mfa_hmac_key = os.getenv('MFA_HMAC_KEY', '')
if _mfa_hmac_key:
    app.mfa_service = MfaService(
        hmac_key=_mfa_hmac_key.encode(),
        app_name=app.config['APP_NAME'],
    )
    logger.info('MFA service enabled')
else:
    app.mfa_service = None
    logger.info('MFA disabled (no MFA_HMAC_KEY)')

# ============================================================================
# 6. Auth + Users
# ============================================================================

from foundation.auth.auth_service import AuthProvider, get_auth_service
from foundation.users.service import UserService

auth_provider = AuthProvider.from_string(config.DATABASE_TYPE)
auth_service = get_auth_service(auth_provider)

user_service = UserService(auth_provider, auth_service=auth_service)
user_service.init_app(app)

app.user_service = user_service
app.auth_service = user_service.auth_service

# ============================================================================
# 7. Lifecycle Hooks
# ============================================================================

import importlib
from foundation.core.lifecycle import UserLifecycleRegistry

LIFECYCLE_MODULES = [
    'foundation.users.hooks',     # UserApplicationStats + welcome email
    'foundation.sessions.hooks',  # delete session rows when a user is deleted
]

for module_path in LIFECYCLE_MODULES:
    # No ImportError swallow: these modules ship with foundation-sdk, so a missing one is a typo or a
    # version mismatch, and skipping it would silently drop its cleanup (e.g. session rows of deleted users).
    try:
        mod = importlib.import_module(module_path)
        mod.init(UserLifecycleRegistry)
    except Exception as e:
        logger.error(f'Failed to init lifecycle module {module_path}: {e}')
        raise

# ============================================================================
# 8. Admin User Service (depends on MFA, audit)
# ============================================================================

from foundation.admin import AdminUserService

app.admin_user_service = AdminUserService(
    mfa_service=app.mfa_service,
)

# ============================================================================
# 9. Media
# ============================================================================

from foundation.media import MediaService, LocalStorageProvider

_upload_base = os.path.join(os.path.dirname(__file__), 'uploads')
_upload_base = os.path.abspath(_upload_base)

storage_provider = LocalStorageProvider(
    base_path=_upload_base,
    base_url=os.getenv('MEDIA_BASE_URL', f"http://localhost:{os.getenv('PORT', '5001')}"),
)
app.media_service = MediaService(storage_provider)

# ----------------------------------------------------------------------------
# 9a. Media authorization — REQUIRED. Do not delete; extend.
# ----------------------------------------------------------------------------
# The media endpoints take entity_type and entity_id straight from the request.
# MediaService only enforces ownership when an owner_check predicate has been
# injected — with none configured it returns early and ALLOWS the mutation
# (foundation/media/services.py::_check_owner). Registering media_blp without
# this block therefore lets ANY logged-in user upload to, delete from, reorder
# and re-flag media on ANY entity they can name. That is OWASP API1 / BOLA.
#
# The registry below is the gate, and it is DENY-BY-DEFAULT: an entity_type
# with no entry here cannot be mutated at all. When you add a media-bearing
# model to your app, add its rule here. Forgetting to is a 403, never a hole.
#
# Rules to follow when you add one:
#
#   * Key on a real ownership column — a non-nullable FK to users, or a
#     membership row. NEVER on audit metadata such as created_by_user_id: it
#     is nullable, so it denies the real owner on every legacy row.
#   * If your app has roles, membership alone is not the gate. A read-only
#     role that resolves to the right org must still be refused a write.
#   * Return False, never None or a truthy object — the tail below is what
#     makes "I forgot" safe.
#
# A worked example (entity_type 'project', owned through a membership table
# that carries a role):
#
#     def _user_owns_project(user_id, entity_id):
#         membership = ProjectMember.query.filter_by(
#             user_id=user_id, project_id=entity_id
#         ).first()
#         # membership.role is checked, not just membership's existence:
#         # a 'viewer' belongs to the project but must not mutate its media.
#         return membership is not None and membership.role in ('owner', 'editor')
#
#     MEDIA_OWNER_RULES = {'project': _user_owns_project}
#
# fsdk-starter itself registers NOTHING, and that is a finding rather than an
# omission. It ships no media-bearing domain entity of its own: the only
# entity_type its frontend names is 'demo_items' with a string entity_id
# ('demo-1'), which cannot reach these routes at all — the blueprint's routes
# are <int:entity_id> and the upload handler 400s on a non-integer. The one
# FSDK entity a starter app might plausibly attach media to, the user, has a
# TEXT uuid primary key and so cannot be addressed by an integer entity_id
# either. There is no legitimate caller to preserve, so deny-all is the
# correct starting state — not a placeholder.

from typing import Callable

# entity_type -> (user_id, entity_id) -> bool
MEDIA_OWNER_RULES: dict[str, Callable[[str, int], bool]] = {}


def media_owner_check(user_id: str, entity_type: str, entity_id: int) -> bool:
    """Authorize a media mutation. Injected into MediaService below.

    Called for every mutating media operation: upload, update, set-primary,
    delete and reorder. Reads are not gated (the gallery endpoints are public).
    """
    rule = MEDIA_OWNER_RULES.get(entity_type)
    if rule is None:
        # Unknown entity_type — deny. This is the load-bearing line.
        logger.warning(
            'Media mutation refused: no ownership rule for entity_type=%r '
            '(user=%s, entity_id=%s)',
            entity_type, user_id, entity_id,
        )
        return False
    return bool(rule(user_id, entity_id))


MediaService.configure(owner_check=media_owner_check)

# ============================================================================
# 9b. Sessions (active session / device registry)
# ============================================================================
# Default-on backend tracking + per-session revocation gate. Calling
# configure_sessions registers the service for auto-discovery by the auth layer;
# registering sessions_blp (below) surfaces the "your devices" UI.

from foundation.sessions import configure_sessions

# Collaborators (audit/email) are omitted here so they are auto-discovered at
# request time from app.extensions; pass a geo_resolver via SESSION_GEO_RESOLVER
# config to enable approximate locations (FSDK ships none).
configure_sessions(app, app_name=app.config['APP_NAME'])

# ============================================================================
# 10. Flask-Login
# ============================================================================

from flask_login import LoginManager
from foundation.users.models import User

login_manager = LoginManager()
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, user_id)

@login_manager.unauthorized_handler
def unauthorized():
    from flask import request
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Authentication required'}), 401
    return jsonify({'error': 'Authentication required'}), 401

# JWT Bearer token → Flask-Login session bridge.
# See foundation-sdk/foundation/auth/jwt.py for details.
from foundation.auth.jwt import configure_jwt_session_bridge
configure_jwt_session_bridge(app)

# ============================================================================
# 11. CORS
# ============================================================================

from flask_cors import CORS

_cors_origins = [o.strip() for o in os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',') if o.strip()]
CORS(app, origins=_cors_origins, supports_credentials=True, allow_headers=['Content-Type', 'Authorization'])

# ============================================================================
# 12. Flask-Smorest API
# ============================================================================

from flask_smorest import Api

app.config['API_TITLE'] = app.config['APP_NAME'] + ' API'
app.config['API_VERSION'] = 'v1'
app.config['OPENAPI_VERSION'] = '3.0.2'
app.config['OPENAPI_URL_PREFIX'] = '/api-docs'

api = Api(app)

# ============================================================================
# 13. Import All Models (required before create_all)
# ============================================================================
# Import every domain's models so SQLAlchemy registers their tables.

from foundation.users.models import User, UserProfile, UserApplicationStats  # noqa: F811
from foundation.social_auth.models import SocialAuthAccount  # noqa: F401
from foundation.media.models import MediaAsset, MediaAssociation  # noqa: F401
from foundation.reviews.models import Review, ReviewReply, ReviewVote  # noqa: F401
from foundation.mfa.models import MfaEnrollment, MfaChallenge  # noqa: F401
from foundation.audit.models import AuditEntry  # noqa: F401
from foundation.invites.models import PlatformInvite  # noqa: F401
from foundation.sessions.models import UserSession  # noqa: F401

# ----------------------------------------------------------------------------
# 13a. Columns foundation-sdk added to tables an existing database already has
# ----------------------------------------------------------------------------
# db.create_all() creates missing TABLES but never adds a column to an existing
# one. When foundation's models gain a column, every query on that model fails
# against an older database ("no such column"), which takes the whole app down.
# Each entry is added once, nullable, with no default and no backfill.
# Fresh databases already have them (create_all builds from the models).
SDK_COLUMN_PATCHES = [
    # foundation-sdk 138c14f: chosen-vs-seeded password tri-state. NULL means
    # "unknown" and the SDK reads it with `is True`, so nothing is forced on
    # existing users.
    ('users', 'must_change_password', 'BOOLEAN'),
    # Older SDK columns that no consumer database here had been given either
    # (found by diffing the models against the April dev database). Same hazard:
    # login fails with "no such column: users.magic_link_nonce".
    ('users', 'magic_link_nonce', 'VARCHAR(64)'),
    ('user_profiles', 'slug', 'VARCHAR(100)'),
    ('user_profiles', 'verified_phone', 'VARCHAR(20)'),
    ('reviews', 'moderation_reason', 'TEXT'),
    ('reviews', 'moderated_at', 'DATETIME'),
    ('reviews', 'moderated_by', 'TEXT'),
    ('review_replies', 'status', "VARCHAR(20) NOT NULL DEFAULT 'active'"),
    ('review_replies', 'moderation_reason', 'TEXT'),
    ('review_replies', 'moderated_at', 'DATETIME'),
    ('review_replies', 'moderated_by', 'TEXT'),
]

# Indexes create_all would have built with those columns (the model declares
# them unique / indexed). IF NOT EXISTS keeps this idempotent.
SDK_INDEX_PATCHES = [
    'CREATE UNIQUE INDEX IF NOT EXISTS ix_user_profiles_slug ON user_profiles (slug)',
    'CREATE INDEX IF NOT EXISTS ix_user_profiles_verified_phone ON user_profiles (verified_phone)',
]


def patch_sdk_columns():
    """Add any SDK_COLUMN_PATCHES column missing from an existing table."""
    from sqlalchemy import inspect, text

    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    added = False
    for table, column, col_type in SDK_COLUMN_PATCHES:
        if table not in tables:
            continue  # create_all builds it, with the column
        if column in {c['name'] for c in inspector.get_columns(table)}:
            continue
        with db.engine.begin() as conn:
            conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {col_type}'))
        logger.info(f'Added column {table}.{column}')
        added = True
    if added and 'user_profiles' in tables:
        with db.engine.begin() as conn:
            for statement in SDK_INDEX_PATCHES:
                conn.execute(text(statement))


# Run from the __main__ block before any entry point (server or CLI flag) makes
# its first query. Deliberately not at import: the tests import this module and
# must not ALTER whatever database .env points at.

# ============================================================================
# 14. Blueprint Registration
# ============================================================================

# Auth
from foundation.auth.api.smorest_auth_blueprint import auth_blp
api.register_blueprint(auth_blp)

# Google SSO (optional — only if GOOGLE_CLIENT_ID is set)
app.config['GOOGLE_CLIENT_ID'] = os.getenv('GOOGLE_CLIENT_ID', '')
if app.config['GOOGLE_CLIENT_ID']:
    from foundation.social_auth import init_social_auth
    init_social_auth(app, api)
    logger.info('Google SSO enabled')

# User profile
# The keys PUT /api/users/profile may store in profile_data. foundation requires
# this declaration whenever profile_blp is registered
# (users.profile_schema_undeclared at boot) and refuses undeclared keys with 422.
# These are the fields the starter's profile page writes; add a key here when a
# feature starts storing it.
app.config['PROFILE_DATA_ALLOWED_KEYS'] = frozenset({'bio', 'phone'})
from foundation.users.api.smorest_profile_blueprint import profile_blp
api.register_blueprint(profile_blp)

# Media
from foundation.media.api.smorest_media_blueprint import media_blp

# Fail loudly rather than silently serving an unauthorized media API. The
# predicate is class-level state on MediaService, so deleting the configure()
# call in section 9a would otherwise reintroduce the IDOR with no symptom at
# all — every endpoint keeps returning 200/201, just for everybody. Reading the
# private attribute is deliberate: the SDK exposes no public "is it wired?"
# accessor, and a startup crash is the cheapest possible detector.
if MediaService._owner_check is None:
    raise RuntimeError(
        'MediaService.configure(owner_check=...) was not called — refusing to '
        'register media_blp. Without a predicate, MediaService allows every '
        'authenticated user to mutate every entity\'s media. See section 9a.'
    )

api.register_blueprint(media_blp)

# Reviews
from foundation.reviews.api.smorest_reviews_blueprint import reviews_blp
api.register_blueprint(reviews_blp)

# MFA (only if service is configured)
if app.mfa_service:
    from foundation.mfa.api import mfa_blp
    api.register_blueprint(mfa_blp)
    logger.info('MFA blueprint registered')

# Audit
from foundation.audit.api import audit_blp
api.register_blueprint(audit_blp)

# Sessions (active session / device management — "your devices" UI)
from foundation.sessions.api import sessions_blp
api.register_blueprint(sessions_blp)

# Admin user management (session-auth version for the frontend)
from foundation.admin import create_admin_session_blueprint
admin_session_blp = create_admin_session_blueprint()
api.register_blueprint(admin_session_blp)

# Invites
from foundation.invites import PlatformInviteService
app.invite_service = PlatformInviteService()
from foundation.invites.api import invites_blp, invite_token_blp
api.register_blueprint(invites_blp)
api.register_blueprint(invite_token_blp)

# ============================================================================
# 15. Optional Domains (env-gated)
# ============================================================================

_billing_enabled = os.getenv('ENABLE_BILLING', 'false').lower() == 'true'
if _billing_enabled:
    # No try/except ImportError: a wrong import or argument must stop the boot, not turn into a warning
    # (the old block passed auth_decorators=, which create_billing_blueprint does not take, so the flag
    # crashed the boot with a TypeError; the tenancy block had the same swallow and hid a wrong import).
    from foundation.billing.api.smorest_billing_blueprint import create_billing_blueprint
    from flask_login import current_user, login_required
    billing_blp = create_billing_blueprint(
        owner_id_getter=lambda: current_user.user_id,
        read_decorators=[login_required],
        write_decorators=[login_required],
    )
    api.register_blueprint(billing_blp)
    logger.info('Billing domain enabled')

# RBAC for the (optional) tenancy/teams domain. Set unconditionally so that
# flipping ENABLE_TENANCY=true works out of the box — the teams service fails
# CLOSED (RuntimeError) on invite/role-change if app.config['RBAC'] is unset
# (see foundation/teams/service.py create_invite / change_member_role). This is
# a generic owner/admin/editor/viewer default; customize the permission strings
# once you introduce your own require_permission() gates. Reference pattern:
# blogmachine-deploy/blogmachine/config.py (BM_RBAC) + run.py app.config['RBAC'].
from foundation.teams.rbac import RBACConfig
app.config['RBAC'] = RBACConfig(
    {
        'owner':  ['*'],
        'admin':  ['manage_members', 'manage_settings', 'view_dashboard'],
        'editor': ['manage_content', 'view_dashboard'],
        'viewer': ['view_dashboard'],
    },
    role_ranks={'owner': 40, 'admin': 30, 'editor': 20, 'viewer': 10},
)

if os.getenv('ENABLE_TENANCY', 'false').lower() == 'true':
    # No try/except ImportError here: a wrong import used to be swallowed into a
    # warning, so the flag silently registered no team routes. A missing module
    # must stop boot.
    from foundation.billing import validate_wiring as _validate_billing_wiring
    from foundation.billing.service import BillingService
    from foundation.teams.service import TeamInviteService
    from foundation.tenancy.api.smorest_tenancy_blueprint import create_team_blueprint
    from foundation.tenancy.models import (  # noqa: F401  (tables for create_all)
        Tenant,
        TenantInvite,
        TenantMembership,
        TenantSubscription,
        TenantUsageRecord,
    )

    # The invite route is tier-gated (check_tier_limit('members')). Without a
    # BillingService the gate fails closed (billing.service_missing), so attach
    # one with no payment provider and DECLARE the passthrough (the gate demands
    # BILLING_PASSTHROUGH is True rather than inferring it).
    # Only when billing is OFF: with ENABLE_BILLING=true the app must bring its own BillingService (a
    # provider-less passthrough would make billing look enabled while charging nothing).
    if getattr(app, 'billing_service', None) is None and not _billing_enabled:
        app.billing_service = BillingService(TenantSubscription)
        app.config['BILLING_PASSTHROUGH'] = True

    team_blp = create_team_blueprint(
        TeamInviteService(TenantInvite, TenantMembership), TenantMembership
    )
    api.register_blueprint(team_blp, url_prefix='/api/team')
    # Turn any gate/wiring mistake into a boot error, not a 500 on a customer.
    _validate_billing_wiring(app)
    logger.info('Tenancy/teams domain enabled')

# ENABLE_BILLING registers routes that read app.billing_service on every request. Without one they all
# answer 500, so refuse the boot and say what to add (the starter cannot pick a payment provider or a
# subscription model for you).
if _billing_enabled and getattr(app, 'billing_service', None) is None:
    raise RuntimeError(
        'ENABLE_BILLING=true but app.billing_service is not set: add '
        'app.billing_service = BillingService(<subscription model>, owner_fk=..., billing_config=BillingConfig('
        'provider=...)) in app.py section 15 (see foundation/billing/DOMAIN.md), or set ENABLE_BILLING=false.'
    )

# ============================================================================
# 15a. Rate Limiting (AFTER every blueprint is registered)
# ============================================================================
# The SDK's auth defaults (login 10/min, register 5/min, password reset 3/min,
# ...) only exist once these two calls run; without them every auth endpoint is
# unthrottled. Limits on already-registered views go through limit_view, never a
# bare limiter.limit(...)(view): that form discards the wrapper and is a silent
# no-op (FSDK a771752).
# Storage: outside development the SDK refuses in-memory counters. Set
# RATELIMIT_STORAGE_URI=redis://... (shared), or declare per-worker in-memory
# limits on purpose with RATELIMIT_ALLOW_IN_MEMORY=true.

from foundation.core.config import env_flag
from foundation.core.rate_limiting import (
    apply_auth_rate_limits,
    configure_rate_limiting,
    limit_view,
)

if os.getenv('RATELIMIT_STORAGE_URI'):
    app.config['RATELIMIT_STORAGE_URI'] = os.environ['RATELIMIT_STORAGE_URI']
app.config['RATELIMIT_ALLOW_IN_MEMORY'] = env_flag('RATELIMIT_ALLOW_IN_MEMORY')
limiter = configure_rate_limiting(app)
apply_auth_rate_limits(app)
limit_view(app, 'media.MediaUpload', '10/minute')

# ============================================================================
# 16. Serve Uploads (development convenience)
# ============================================================================

from flask import send_from_directory as _send_from_directory
from werkzeug.utils import safe_join as _safe_join


def _upload_not_found():
    # One uniform 404 for every refusal, so the response is no oracle for
    # what exists outside uploads/.
    return jsonify({'error': 'File not found'}), 404


@app.route('/uploads/<path:filename>', methods=['GET'])
def serve_upload(filename):
    """Serve uploaded files (development convenience).

    Never reads outside ``_upload_base``: refuses NUL/backslash, resolves with
    werkzeug ``safe_join`` (no ``..``/absolute escape), then checks the realpath
    (symlinks) stays inside the uploads dir before probing the filesystem.
    """
    if '\x00' in filename or '\\' in filename:
        return _upload_not_found()
    file_path = _safe_join(_upload_base, filename)
    if file_path is None:
        return _upload_not_found()
    try:
        real_base = os.path.realpath(_upload_base)
        real_path = os.path.realpath(file_path)
        if os.path.commonpath([real_base, real_path]) != real_base:
            return _upload_not_found()
        if not os.path.isfile(real_path):
            return _upload_not_found()
    except (ValueError, OSError):
        return _upload_not_found()
    return _send_from_directory(real_base, os.path.relpath(real_path, real_base))

# ============================================================================
# 17. Root Endpoint
# ============================================================================

@app.route('/')
def index():
    return jsonify({
        'app': app.config['APP_NAME'],
        'version': '0.1.0',
        'docs': '/api-docs/openapi.json',
    })

# ============================================================================
# 18. Seed Admin (CLI)
# ============================================================================

def seed_admin():
    """Create a super_admin user if none exists."""
    with app.app_context():
        db.create_all()
        from foundation.users.models import User
        admin = User.query.filter_by(platform_role='super_admin').first()
        if admin:
            print(f'Admin already exists: {admin.email}')
            return
        try:
            new_user = user_service.create_user(
                email='admin@admin.com',
                password='admin',
                first_name='Admin',
                last_name='User',
            )
            new_user.platform_role = 'super_admin'
            db.session.commit()
            print(f'Admin created: admin@admin.com / admin')
        except Exception as e:
            print(f'Failed to create admin: {e}')

# ============================================================================
# 19. Run
# ============================================================================

if __name__ == '__main__':
    with app.app_context():
        patch_sdk_columns()

    if '--seed-admin' in sys.argv:
        seed_admin()
        sys.exit(0)

    port = int(os.getenv('PORT', 5001))

    with app.app_context():
        db.create_all()

    logger.info('=' * 50)
    logger.info(f'  {app.config["APP_NAME"]}')
    logger.info(f'  Port: {port}')
    logger.info(f'  DB:   {config.SQLALCHEMY_DATABASE_URI}')
    logger.info(f'  CORS: {_cors_origins}')
    logger.info('=' * 50)

    app.run(host='0.0.0.0', port=port, debug=app.config['DEBUG'])
