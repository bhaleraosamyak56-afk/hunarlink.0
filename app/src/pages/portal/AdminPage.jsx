import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import '../../styles/portal.css';
import PortalScope from '../../components/PortalScope.jsx';
import { useStore } from '../../state/StoreContext.jsx';
import {
  canAttemptBackend,
  decideAdminArtisanApplication,
  decideAdminGuardrailCase,
  deleteAdminListing,
  deleteAdminUser,
  disableAdminMfa,
  fetchAdminGuardrailCases,
  fetchAdminGuardrailRules,
  fetchAdminMfaStatus,
  fetchAdminOverview,
  fetchAdminPayments,
  fetchAdminPaymentWebhooks,
  fetchAdminRefunds,
  fetchGuardrailDocumentBlobUrl,
  fetchMyAuthProfile,
  initiateAdminRefund,
  logoutAdminSession,
  logoutAllAdminSessions,
  moderateAdminListing,
  setupAdminMfa,
  verifyAdminMfa,
  verifyAdminSeller,
  broadcastSessionRevocation
} from '../../services/apiClient.js';
import { generateIdempotencyKey } from '../../services/razorpayCheckout.js';
import AdminLoginPage from './AdminLoginPage.jsx';
import AdminCraftProofTab from '../../components/craftproof/AdminCraftProofTab.jsx';
import AdminTrustOpsTab from '../../components/craftproof/AdminTrustOpsTab.jsx';
import {
  IconGrid,
  IconUsers,
  IconPalette,
  IconPackage,
  IconReceipt,
  IconShield,
  IconLogout,
  IconSearchScan,
  IconX
} from '../../components/LineIcons.jsx';
import './AdminPage.inline.css';

/* ==========================================================================
   AdminPage — Dedicated DB-Verified Email + Password Administrator Console
   --------------------------------------------------------------------------
   Uses an isolated signed HS256 Admin Session JWT issued ONLY by
   `POST /api/v1/auth/admin-login` for accounts explicitly provisioned in the
   database `admin_credentials` table. Re-validated live on every request.
   ========================================================================== */

const ADMIN_TOKEN_KEY = 'hunarlink_admin_session_jwt';

const TABS = [
  { id: 'overview', label: 'Overview & Users', icon: <IconGrid size={15} /> },
  { id: 'applications', label: 'Pending Artisan Verifications', icon: <IconShield size={15} /> },
  { id: 'sellers', label: 'Artisans & Listings', icon: <IconPalette size={15} /> },
  { id: 'admins', label: 'Admin DB Accounts', icon: <IconShield size={15} /> },
  { id: 'orders', label: 'Retail Orders', icon: <IconPackage size={15} /> },
  { id: 'payments', label: 'Payments & Refunds', icon: <IconReceipt size={15} /> },
  { id: 'guardrails', label: 'ASIGS Guardrails', icon: <IconShield size={15} /> },
  { id: 'craftproof', label: 'CraftProof Claims', icon: <IconShield size={15} /> },
  { id: 'trust', label: 'Escrow, Returns & BI', icon: <IconShield size={15} /> },
  { id: 'security', label: 'Security & 2FA', icon: <IconShield size={15} /> }
];

const inr = (n) =>
  '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 });

function readStoredAdminToken() {
  try {
    return window.sessionStorage.getItem(ADMIN_TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

function writeStoredAdminToken(token) {
  try {
    if (token) window.sessionStorage.setItem(ADMIN_TOKEN_KEY, token);
    else window.sessionStorage.removeItem(ADMIN_TOKEN_KEY);
  } catch {
    // ignore storage restriction
  }
}

export default function AdminPage() {
  const navigate = useNavigate();
  const { toast } = useStore();

  const [adminToken, setAdminToken] = useState(() => readStoredAdminToken());
  const [authState, setAuthState] = useState(() => ({
    status: readStoredAdminToken() ? 'checking' : 'unauthenticated',
    email: null,
    notice: null,
    profile: null
  }));
  const [tab, setTab] = useState('overview');
  const [roleFilter, setRoleFilter] = useState('buyers');
  const [activityFilter, setActivityFilter] = useState('registered');
  const [userSearch, setUserSearch] = useState('');
  const [sellerSearch, setSellerSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [cardPreviewModal, setCardPreviewModal] = useState(null);
  const [busyAppId, setBusyAppId] = useState(null);
  const [deleteConfirmUser, setDeleteConfirmUser] = useState(null);
  const [deleteConfirmReason, setDeleteConfirmReason] = useState('');
  const [deleteConfirmError, setDeleteConfirmError] = useState('');
  const [busyDeleteUserId, setBusyDeleteUserId] = useState(null);
  const [data, setData] = useState({
    overview: null,
    payments: [],
    refunds: [],
    webhooks: [],
    cases: [],
    rules: []
  });

  const clearAdminSession = useCallback((notice = null) => {
    writeStoredAdminToken('');
    setAdminToken('');
    setData({
      overview: null,
      payments: [],
      refunds: [],
      webhooks: [],
      cases: [],
      rules: []
    });
    setAuthState({
      status: 'unauthenticated',
      email: null,
      notice,
      profile: null
    });
  }, []);

  const loadLiveAdminData = useCallback(
    async (explicitToken = null) => {
      const token = explicitToken ?? adminToken;
      if (!token) {
        setAuthState({ status: 'unauthenticated', email: null, notice: null, profile: null });
        return;
      }

      if (!canAttemptBackend()) {
        clearAdminSession('Live FastAPI backend is required to access the Admin Console.');
        return;
      }

      setAuthState((prev) => ({
        ...prev,
        status: prev.status === 'authorized' ? 'authorized' : 'checking',
        notice: null
      }));

      try {
        const me = await fetchMyAuthProfile(token);
        if (!me?.is_admin) {
          clearAdminSession(
            'This administrator session is no longer active or authorized in the database.'
          );
          return;
        }

        setAuthState({
          status: 'authorized',
          email: me.email,
          notice: null,
          profile: me
        });
        setLoading(true);

        const [overview, payments, refunds, webhooks, cases, rules] = await Promise.all([
          fetchAdminOverview(token),
          fetchAdminPayments(token).catch(() => []),
          fetchAdminRefunds(token).catch(() => []),
          fetchAdminPaymentWebhooks(token).catch(() => []),
          fetchAdminGuardrailCases(token).catch(() => []),
          fetchAdminGuardrailRules(token).catch(() => [])
        ]);

        setData({
          overview,
          payments: Array.isArray(payments) ? payments : [],
          refunds: Array.isArray(refunds) ? refunds : [],
          webhooks: Array.isArray(webhooks) ? webhooks : [],
          cases: Array.isArray(cases) ? cases : [],
          rules: Array.isArray(rules) ? rules : []
        });
      } catch (err) {
        clearAdminSession(
          err?.message || 'Administrator session expired or revoked. Please sign in again.'
        );
      } finally {
        setLoading(false);
      }
    },
    [adminToken, clearAdminSession]
  );

  useEffect(() => {
    if (adminToken) {
      loadLiveAdminData(adminToken);
    }
  }, [adminToken, loadLiveAdminData]);

  async function handleAdminAuthenticated(loginResponse) {
    const token = loginResponse?.access_token;
    if (!token) return;
    writeStoredAdminToken(token);
    setAdminToken(token);
    await loadLiveAdminData(token);
  }

  async function handleRefund(payment) {
    const reason = window.prompt(
      `Refund reason for ${payment.payment_reference || payment.id} (min 5 chars):`
    );
    if (!reason || reason.trim().length < 5) {
      if (reason !== null) toast('Refund reason must be at least 5 characters.', 'error');
      return;
    }
    try {
      await initiateAdminRefund(
        payment.id,
        {
          refund_type: 'FULL',
          reason: reason.trim(),
          idempotency_key: generateIdempotencyKey('refund')
        },
        adminToken
      );
      toast('Full refund submitted to Razorpay & recorded in database.', 'success');
      loadLiveAdminData(adminToken);
    } catch (err) {
      toast(err?.message || 'Refund failed.', 'error');
    }
  }

  async function handleCaseDecision(caseId, decision) {
    const reason = window.prompt(`Audit reason for ${decision} (min 5 chars):`);
    if (!reason || reason.trim().length < 5) {
      if (reason !== null) toast('Decision reason must be at least 5 characters.', 'error');
      return;
    }
    try {
      await decideAdminGuardrailCase(
        caseId,
        { decision, reason: reason.trim() },
        adminToken
      );
      toast(`Guardrail case marked ${decision}.`, 'success');
      loadLiveAdminData(adminToken);
    } catch (err) {
      toast(err?.message || 'Could not record decision.', 'error');
    }
  }

  async function handleModerateListing(listingId, nextStatus) {
    try {
      await moderateAdminListing(listingId, nextStatus, adminToken);
      toast(`Craft listing status updated to ${nextStatus}.`, 'success');
      loadLiveAdminData(adminToken);
    } catch (err) {
      toast(err?.message || 'Could not update listing status.', 'error');
    }
  }

  async function handleDeleteListing(listing) {
    if (!listing) return;
    const confirmed = window.confirm(
      `Delete "${listing.title}" (${listing.sku}) from the database?\n\n` +
        'Unpurchased listings are permanently removed from the database. Listings linked to existing customer orders are archived to preserve order receipts.'
    );
    if (!confirmed) return;
    try {
      const res = await deleteAdminListing(listing.id, adminToken);
      if (res?.deleted_from_db) {
        toast(`Deleted "${listing.title}" from the database.`, 'success');
      } else {
        toast(`Archived "${listing.title}" (linked to historical orders).`, 'success');
      }
      loadLiveAdminData(adminToken);
    } catch (err) {
      toast(err?.message || 'Could not delete craft listing.', 'error');
    }
  }

  async function handleConfirmDeleteUser() {
    if (!deleteConfirmUser) return;
    setDeleteConfirmError('');
    setBusyDeleteUserId(deleteConfirmUser.user_id);
    try {
      const res = await deleteAdminUser(
        deleteConfirmUser.user_id,
        {
          reason:
            deleteConfirmReason.trim() ||
            `Removed from Admin Console by ${authState.email || 'admin'}`
        },
        adminToken
      );
      broadcastSessionRevocation({
        userId: deleteConfirmUser.user_id,
        clerkUserId: deleteConfirmUser.clerk_user_id,
        email: deleteConfirmUser.email
      });
      toast(
        res?.message ||
          `Deleted ${deleteConfirmUser.email} from HunarLink DB${res?.clerk_deleted ? ' & Clerk' : ''}.`,
        'success'
      );
      setDeleteConfirmUser(null);
      setDeleteConfirmReason('');
      setDeleteConfirmError('');
      await loadLiveAdminData(adminToken);
    } catch (err) {
      const msg = err?.message || 'Could not delete user.';
      setDeleteConfirmError(msg);
      toast(msg, 'error');
    } finally {
      setBusyDeleteUserId(null);
    }
  }

  async function handleViewArtisanCard(appItem) {
    if (!appItem?.artisan_card_scan_id) {
      toast('No Artisan Card file is attached to this application.', 'error');
      return;
    }
    try {
      const { blobUrl, mimeType } = await fetchGuardrailDocumentBlobUrl(
        appItem.artisan_card_scan_id,
        adminToken
      );
      if (cardPreviewModal?.blobUrl) {
        URL.revokeObjectURL(cardPreviewModal.blobUrl);
      }
      setCardPreviewModal({
        blobUrl,
        mimeType,
        appNumber: appItem.application_number,
        storeName: appItem.store_name,
        artisanName: appItem.artisan_name,
        filename: appItem.artisan_card_filename || 'artisan-card',
        applicationId: appItem.id,
        status: appItem.application_status
      });
    } catch (err) {
      toast(err?.message || 'Could not retrieve Artisan Card from private DB storage.', 'error');
    }
  }

  function closeCardPreviewModal() {
    if (cardPreviewModal?.blobUrl) {
      URL.revokeObjectURL(cardPreviewModal.blobUrl);
    }
    setCardPreviewModal(null);
  }

  async function handleDecideArtisanApplication(appItem, decision) {
    let notes = '';
    if (decision === 'REJECT') {
      const entered = window.prompt(
        `Reason for rejecting ${appItem.store_name} (${appItem.application_number}):`,
        'Artisan card image was unclear — please re-upload a clear photo.'
      );
      if (entered === null) return;
      notes = entered.trim();
    } else {
      notes = 'Artisan Card / GI details verified by Admin and promoted to live directory.';
    }

    setBusyAppId(appItem.id);
    try {
      const res = await decideAdminArtisanApplication(
        appItem.id,
        { decision, notes },
        adminToken
      );
      if (cardPreviewModal?.applicationId === appItem.id) {
        closeCardPreviewModal();
      }
      toast(
        decision === 'APPROVE'
          ? `Approved ${res.store_name}! Promoted live to /artisan?id=${res.seller_profile_id}`
          : `Application ${res.application_number} marked REJECTED.`,
        'success'
      );
      await loadLiveAdminData(adminToken);
    } catch (err) {
      toast(err?.message || 'Could not update artisan application.', 'error');
    } finally {
      setBusyAppId(null);
    }
  }

  async function handleVerifySeller(sellerId, decision) {
    try {
      await verifyAdminSeller(sellerId, decision, adminToken);
      toast(`Artisan verification marked ${decision}.`, 'success');
      loadLiveAdminData(adminToken);
    } catch (err) {
      toast(err?.message || 'Could not update artisan verification.', 'error');
    }
  }

  if (authState.status === 'checking') {
    return <AdminLoginPage checking />;
  }
  if (authState.status !== 'authorized') {
    return (
      <AdminLoginPage
        onAuthenticated={handleAdminAuthenticated}
        sessionNotice={authState.notice}
      />
    );
  }

  const ov = data.overview || {
    counts: {},
    artisan_applications: [],
    admin_credentials: [],
    users: [],
    sellers: [],
    listings: [],
    orders: []
  };

  return (
    <>
      <PortalScope family="admin" />
      <header className="up-header">
        <div className="up-header-inner">
          <Link to="/" className="up-brand">
            <img
              src={`${import.meta.env.BASE_URL}img/brand/logo.svg`}
              alt=""
              className="up-emblem-mark"
              width="33"
              height="38"
            loading="eager" decoding="async" />
            <div>
              <div className="up-brand-title">HunarLink Admin</div>
              <div className="up-brand-sub">Live Database &amp; RBAC Console</div>
            </div>
          </Link>
          <nav className="up-nav-links">
            <span className="pages-portal-adminpage-static-001" >{authState.email}</span>
            <Link to="/" className="up-nav-pill">Storefront</Link>
            <button
              type="button"
              className="up-nav-pill up-nav-signout"
              onClick={async () => {
                if (adminToken) {
                  await logoutAdminSession(adminToken).catch(() => {});
                }
                clearAdminSession(null);
                navigate('/', { replace: true });
              }}
            >
              <IconLogout size={14} /> Sign out
            </button>
          </nav>
        </div>
      </header>

      <main className="up-container pages-portal-adminpage-static-002" id="main-content" >
        {/* The console had no h1 at all, so screen-reader users got no page
            name and the heading outline started at h2. Visually hidden: the
            header already names the console. */}
        <h1 className="sr-only">HunarLink Admin Console</h1>
        <div className="pages-portal-adminpage-static-003" >
          {TABS.map((t) => {
            const pendingCount =
              t.id === 'applications' ? Number(ov.counts?.pending_applications || 0) : 0;
            return (
              <button
                key={t.id}
                type="button"
                className={tab === t.id ? 'btn-orange' : 'btn-orange-outline'}
                onClick={() => setTab(t.id)}
              >
                {t.icon} {t.label}
                {pendingCount > 0 ? ` (${pendingCount})` : ''}
              </button>
            );
          })}
          <button
            type="button"
            className="btn-orange-outline pages-portal-adminpage-static-004"
            onClick={() => loadLiveAdminData(adminToken)}
            disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh Live DB'}
          </button>
        </div>

        <div className="pages-portal-adminpage-static-005">
          <div className="fk-panel-card pages-portal-adminpage-static-006" >
            <div className="pages-portal-adminpage-static-007" >AUTHORIZED ADMINS</div>
            <div className="pages-portal-adminpage-static-008" >{ov.counts?.admins ?? 0}</div>
          </div>
          <div className="fk-panel-card pages-portal-adminpage-static-006" >
            <div className="pages-portal-adminpage-static-007" >USERS IN DB</div>
            <div className="pages-portal-adminpage-static-008" >{ov.counts?.users ?? 0}</div>
          </div>
          <div
            className="fk-panel-card pages-portal-adminpage-static-009"
            style={{ border:
                (ov.counts?.pending_applications ?? 0) > 0
                  ? '1px solid var(--color-legacy-rgb-3c7ca85092)'
                  : undefined }}
            onClick={() => setTab('applications')}>
            <div className="pages-portal-adminpage-static-007" >PENDING ARTISAN CARDS</div>
            <div className="pages-portal-adminpage-static-010" >
              {ov.counts?.pending_applications ?? 0}
            </div>
          </div>
          <div className="fk-panel-card pages-portal-adminpage-static-006" >
            <div className="pages-portal-adminpage-static-007" >ARTISAN PROFILES</div>
            <div className="pages-portal-adminpage-static-008" >{ov.counts?.sellers ?? 0}</div>
          </div>
          <div className="fk-panel-card pages-portal-adminpage-static-006" >
            <div className="pages-portal-adminpage-static-007" >ACTIVE LISTINGS</div>
            <div className="pages-portal-adminpage-static-008" >{ov.counts?.listings ?? 0}</div>
          </div>
          <div className="fk-panel-card pages-portal-adminpage-static-006" >
            <div className="pages-portal-adminpage-static-007" >RETAIL ORDERS</div>
            <div className="pages-portal-adminpage-static-008" >{ov.counts?.orders ?? 0}</div>
          </div>
        </div>

        {tab === 'overview' && (() => {
          const roleDir = ov.role_directory || {};
          const roleTabs = [
            { id: 'buyers', label: 'Buyers (CUSTOMER)', data: roleDir.buyers },
            { id: 'artisans', label: 'Artisans (DIRECT_SELLER)', data: roleDir.artisans },
            { id: 'wholesale', label: 'Wholesale / Dealers', data: roleDir.wholesale },
            { id: 'admins', label: 'Admins (ADMIN)', data: roleDir.admins }
          ];
          const searchQ = userSearch.trim().toLowerCase();
          const matchesUserQuery = (u) => {
            if (!searchQ) return true;
            return [
              u.name,
              u.email,
              u.phone,
              u.store_name,
              u.role_code,
              u.user_id,
              u.clerk_user_id,
              u.verification_status,
              u.account_status
            ]
              .filter(Boolean)
              .join(' ')
              .toLowerCase()
              .includes(searchQ);
          };

          const combinedGroup = {
            label: 'All Roles',
            counts: {
              registered: roleTabs.reduce((acc, rt) => acc + (rt.data?.counts?.registered ?? 0), 0),
              logged_in: roleTabs.reduce((acc, rt) => acc + (rt.data?.counts?.logged_in ?? 0), 0),
              never_logged_in: roleTabs.reduce((acc, rt) => acc + (rt.data?.counts?.never_logged_in ?? 0), 0),
              total_login_events: roleTabs.reduce((acc, rt) => acc + (rt.data?.counts?.total_login_events ?? 0), 0)
            },
            registered: roleTabs.flatMap((rt) => rt.data?.registered || []),
            logged_in: roleTabs.flatMap((rt) => rt.data?.logged_in || []),
            never_logged_in: roleTabs.flatMap((rt) => rt.data?.never_logged_in || [])
          };

          const activeGroup =
            roleFilter === 'all'
              ? combinedGroup
              : roleDir[roleFilter] || {
                  label: 'Users',
                  counts: { registered: 0, logged_in: 0, never_logged_in: 0, total_login_events: 0 },
                  registered: [],
                  logged_in: [],
                  never_logged_in: []
                };

          const getRoleRowsForActivity = (group) =>
            activityFilter === 'logged_in'
              ? group?.logged_in || []
              : activityFilter === 'never_logged_in'
                ? group?.never_logged_in || []
                : group?.registered || [];

          const rawSelectedRows = getRoleRowsForActivity(activeGroup);
          const selectedRows = rawSelectedRows.filter(matchesUserQuery);
          const totalAllRoleMatches = searchQ
            ? getRoleRowsForActivity(combinedGroup).filter(matchesUserQuery).length
            : combinedGroup.counts.registered;

          const roleCodeSetByFilter = {
            buyers: new Set(['CUSTOMER']),
            artisans: new Set(['DIRECT_SELLER']),
            wholesale: new Set(['WHOLESALE_BUYER', 'DEALER', 'SUPPLIER']),
            admins: new Set(['ADMIN'])
          };
          const filteredAuthEvents = (ov.recent_auth_events || []).filter((ev) => {
            const allowed = roleFilter === 'all' ? null : roleCodeSetByFilter[roleFilter];
            if (allowed && !allowed.has(ev.role_code)) return false;
            if (!searchQ) return true;
            return [ev.name, ev.email, ev.role_code, ev.auth_method, ev.ip_address, ev.user_id]
              .filter(Boolean)
              .join(' ')
              .toLowerCase()
              .includes(searchQ);
          });

          return (
            <section className="fk-panel-card pages-portal-adminpage-static-011" >
              <div className="pages-portal-adminpage-static-012" >
                <div>
                  <h2 className="pages-portal-adminpage-static-013" >
                    <IconUsers size={18} /> Registered vs Logged-In Users by Role (Live DB)
                  </h2>
                  <p className="pages-portal-adminpage-static-014" >
                    Separated directly from <code>users</code>, <code>user_role_assignments</code>, and{' '}
                    <code>user_login_logs</code> with strict role isolation.
                  </p>
                </div>
                <div className="pages-portal-adminpage-static-015" >
                  <div>
                    Total Logged-In Accounts: {ov.counts?.logged_in_users ?? 0} / {ov.counts?.users ?? 0}
                  </div>
                  {(ov.counts?.deactivated_users ?? 0) > 0 && (
                    <div className="pages-portal-adminpage-static-016" >
                      Deleted / Anonymized Records Preserved for Orders &amp; Audit: {ov.counts.deactivated_users}
                    </div>
                  )}
                </div>
              </div>

              {/* Search bar across users & roles */}
              <div className="pages-portal-adminpage-static-017">
                <div className="pages-portal-adminpage-static-018">
                  <span className="pages-portal-adminpage-static-019">
                    <IconSearchScan size={16} />
                  </span>
                  <input
                    id="admin-user-search"
                    type="search"
                    className="up-input pages-portal-adminpage-static-020"
                    aria-label="Search users by name, email, store name, phone, or ID"
                    placeholder="Search user by name, email, store name, phone, or ID…"
                    value={userSearch}
                    onChange={(e) => setUserSearch(e.target.value)}
                    style={{ paddingRight: userSearch ? '2.2rem' : '0.85rem' }}
                  />
                  {userSearch && (
                    <button
                      type="button"
                      aria-label="Clear search"
                      onClick={() => setUserSearch('')} className="pages-portal-adminpage-static-021">
                      <IconX size={14} />
                    </button>
                  )}
                </div>
                <button
                  type="button"
                  className={`${roleFilter === 'all' ? 'btn-orange' : 'btn-orange-outline'} pages-portal-adminpage-static-022`}
                  onClick={() => setRoleFilter(roleFilter === 'all' ? 'buyers' : 'all')}>
                  {roleFilter === 'all'
                    ? `All Roles (${combinedGroup.counts.registered})`
                    : `Search All Roles (${combinedGroup.counts.registered})`}
                </button>
              </div>

              {/* Per-role summary cards */}
              <div className="pages-portal-adminpage-static-023">
                {roleTabs.map((rt) => {
                  const counts = rt.data?.counts || { registered: 0, logged_in: 0, never_logged_in: 0 };
                  const isActive = roleFilter === rt.id;
                  const roleMatches = searchQ
                    ? getRoleRowsForActivity(rt.data).filter(matchesUserQuery).length
                    : null;
                  return (
                    <button
                      key={rt.id}
                      type="button"
                      onClick={() => setRoleFilter(rt.id)}
                      className="pages-portal-adminpage-static-024" style={{ background: isActive ? 'var(--color-legacy-rgb-e99af49631)' : 'var(--color-order-return-card)', border: isActive ? '1.5px solid var(--color-legacy-143e30)' : '1px solid var(--color-legacy-rgb-c7238605a6)' }}>
                      <div className="pages-portal-adminpage-static-025" >{rt.label}</div>
                      <div className="pages-portal-adminpage-static-026" >
                        <span><strong>{counts.registered}</strong> Registered</span>
                        <span className="pages-portal-adminpage-static-027" ><strong>{counts.logged_in}</strong> Logged In</span>
                      </div>
                      {roleMatches !== null && (
                        <div
                          className="pages-portal-adminpage-static-028" style={{ color: roleMatches > 0 ? 'var(--color-legacy-a34121)' : 'var(--color-legacy-rgb-17ab3dd1ab)' }}>
                          {roleMatches} {roleMatches === 1 ? 'match' : 'matches'}
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>

              {/* Activity split selector */}
              <div className="pages-portal-adminpage-static-029" >
                <div className="pages-portal-adminpage-static-030" >
                  {[
                    { id: 'registered', label: `All Registered (${activeGroup.counts?.registered ?? 0})` },
                    { id: 'logged_in', label: `Logged-In Users (${activeGroup.counts?.logged_in ?? 0})` },
                    { id: 'never_logged_in', label: `Registered Only / Never Logged In (${activeGroup.counts?.never_logged_in ?? 0})` },
                    { id: 'events', label: `Login & Registration Logs (${filteredAuthEvents.length})` }
                  ].map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      className={`${activityFilter === f.id ? 'btn-orange' : 'btn-orange-outline'} pages-portal-adminpage-static-031`}
                      onClick={() => setActivityFilter(f.id)}>
                      {f.label}
                    </button>
                  ))}
                </div>
                {searchQ && activityFilter !== 'events' && (
                  <div className="pages-portal-adminpage-static-032" >
                    Showing <strong>{selectedRows.length}</strong> of {rawSelectedRows.length} in{' '}
                    <strong>{activeGroup.label}</strong>
                  </div>
                )}
              </div>

              {activityFilter === 'events' ? (
                filteredAuthEvents.length === 0 ? (
                  <p className="pages-portal-adminpage-static-033" >
                    {searchQ
                      ? `No login or registration logs matched "${userSearch.trim()}".`
                      : 'No registration or login events recorded for this role yet.'}
                  </p>
                ) : (
                  <div className="pages-portal-adminpage-static-034" >
                    <table className="pages-portal-adminpage-static-035" >
                      <thead>
                        <tr className="pages-portal-adminpage-static-036" >
                          <th className="pages-portal-adminpage-static-037" >Event</th>
                          <th className="pages-portal-adminpage-static-037" >User</th>
                          <th className="pages-portal-adminpage-static-037" >Role</th>
                          <th className="pages-portal-adminpage-static-037" >Method</th>
                          <th className="pages-portal-adminpage-static-037" >IP</th>
                          <th className="pages-portal-adminpage-static-037" >Timestamp</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredAuthEvents.map((ev) => (
                          <tr key={ev.id} className="pages-portal-adminpage-static-038" >
                            <td className="pages-portal-adminpage-static-039" >
                              <span
                                className="pages-portal-adminpage-static-040" style={{ background: ev.auth_event_type === 'LOGIN' ? 'var(--color-legacy-rgb-b826169a48)' : 'var(--color-legacy-rgb-d955c59842)', color: ev.auth_event_type === 'LOGIN' ? 'var(--color-legacy-1b6d3f)' : 'var(--color-legacy-a34121)' }}>
                                {ev.auth_event_type}
                              </span>
                            </td>
                            <td className="pages-portal-adminpage-static-037" >
                              <div className="pages-portal-adminpage-static-041" >{ev.name}</div>
                              <div className="pages-portal-adminpage-static-042" >{ev.email}</div>
                            </td>
                            <td className="pages-portal-adminpage-static-043" >{ev.role_code}</td>
                            <td className="pages-portal-adminpage-static-044" >{ev.auth_method}</td>
                            <td className="pages-portal-adminpage-static-045" >{ev.ip_address || '—'}</td>
                            <td className="pages-portal-adminpage-static-044" >
                              {ev.created_at ? new Date(ev.created_at).toLocaleString() : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )
              ) : selectedRows.length === 0 ? (
                <div className="pages-portal-adminpage-static-046" >
                  <p className="pages-portal-adminpage-static-047" style={{ marginBottom: searchQ && roleFilter !== 'all' && totalAllRoleMatches > 0 ? '0.6rem' : 0 }}>
                    {searchQ
                      ? `No users matched "${userSearch.trim()}" in ${activeGroup.label}.`
                      : 'No users in this role & login status category yet.'}
                  </p>
                  {searchQ && roleFilter !== 'all' && totalAllRoleMatches > 0 && (
                    <button
                      type="button"
                      className="btn-orange-outline pages-portal-adminpage-static-048"
                      onClick={() => setRoleFilter('all')}>
                      Show {totalAllRoleMatches} matching {totalAllRoleMatches === 1 ? 'user' : 'users'} across All Roles
                    </button>
                  )}
                </div>
              ) : (
                <div className="pages-portal-adminpage-static-034" >
                  <table className="pages-portal-adminpage-static-049" >
                    <thead>
                      <tr className="pages-portal-adminpage-static-036" >
                        <th className="pages-portal-adminpage-static-037" >Name</th>
                        <th className="pages-portal-adminpage-static-037" >Email</th>
                        <th className="pages-portal-adminpage-static-037" >Role</th>
                        <th className="pages-portal-adminpage-static-037" >Login Status</th>
                        <th className="pages-portal-adminpage-static-037" >Last Login</th>
                        <th className="pages-portal-adminpage-static-037" >Registered</th>
                        <th className="pages-portal-adminpage-static-037" >Account</th>
                        <th className="pages-portal-adminpage-static-037" >Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedRows.map((u) => (
                        <tr key={`${u.user_id}-${u.role_code}`} className="pages-portal-adminpage-static-038" >
                          <td className="pages-portal-adminpage-static-050" >
                            <div>{u.name}</div>
                            {u.store_name && (
                              <div className="pages-portal-adminpage-static-051" >
                                {u.store_name} ({u.verification_status})
                              </div>
                            )}
                          </td>
                          <td className="pages-portal-adminpage-static-037" >{u.email}</td>
                          <td className="pages-portal-adminpage-static-045" >
                            <div>{u.account_role || u.role_code}</div>
                            {u.account_role && u.role_code && u.account_role !== u.role_code && (
                              <div className="pages-portal-adminpage-static-052" >{u.role_code}</div>
                            )}
                          </td>
                          <td className="pages-portal-adminpage-static-053" >
                            {u.has_logged_in ? (
                              <span className="pages-portal-adminpage-static-054" >
                                Logged In ({u.login_count}x)
                              </span>
                            ) : (
                              <span className="pages-portal-adminpage-static-055" >
                                Registered Only
                              </span>
                            )}
                          </td>
                          <td className="pages-portal-adminpage-static-044" >
                            {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : 'Never'}
                          </td>
                          <td className="pages-portal-adminpage-static-044" >
                            {u.registered_at ? new Date(u.registered_at).toLocaleDateString() : '—'}
                          </td>
                          <td className="pages-portal-adminpage-static-037" >{u.account_status}</td>
                          <td className="pages-portal-adminpage-static-037" >
                            {u.role_code === 'ADMIN' ? (
                              <span className="pages-portal-adminpage-static-056" >Protected</span>
                            ) : (
                              <button
                                type="button"
                                className="btn-orange-outline pages-portal-adminpage-static-057"
                                disabled={busyDeleteUserId === u.user_id}
                                onClick={() => {
                                  setDeleteConfirmReason('');
                                  setDeleteConfirmError('');
                                  setDeleteConfirmUser(u);
                                }}>
                                Delete (DB + Clerk)
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          );
        })()}

        {tab === 'applications' && (
          <section className="fk-panel-card pages-portal-adminpage-static-011" >
            <h2 className="pages-portal-adminpage-static-058" >
              <IconShield size={18} /> Artisan Verification Queue (<code>seller_verification_applications</code>)
            </h2>
            <p className="pages-portal-adminpage-static-059" >
              Every Standard Artisan (with Artisan Card image) or GI Certified registration stays staged
              in the database as <code>SUBMITTED / DRAFT</code> until verified here. Clicking{' '}
              <strong>Verify &amp; Push Live</strong> promotes their <code>seller_profiles</code> record to{' '}
              <code>APPROVED / ACTIVE</code> and publishes their unique workshop URL (<code>/artisan?id=&lt;uuid&gt;</code>).
            </p>
            {(ov.incomplete_artisan_signups || []).length > 0 && (
              <div className="pages-portal-adminpage-static-060">
                <div className="pages-portal-adminpage-static-061" >
                  Step 1 Signed-In Artisans Awaiting Step 2 Card Submission ({ov.incomplete_artisan_signups.length})
                </div>
                <div className="pages-portal-adminpage-static-062" >
                  These accounts completed Step 1 login on <code>/login</code>, so they appear in{' '}
                  <code>users</code>, and will appear in this verification queue as soon as they submit their
                  Workshop &amp; Artisan Card on <code>/auth?tab=verify</code>:
                </div>
                <ul className="pages-portal-adminpage-static-063" >
                  {ov.incomplete_artisan_signups.map((inc) => (
                    <li key={inc.user_id}>
                      <strong>{inc.name}</strong> ({inc.email})
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {(ov.artisan_applications || []).length === 0 ? (
              <p className="pages-portal-adminpage-static-033" >No artisan verification applications in the database yet.</p>
            ) : (
              <div className="pages-portal-adminpage-static-034" >
                <table className="pages-portal-adminpage-static-035" >
                  <thead>
                    <tr className="pages-portal-adminpage-static-036" >
                      <th className="pages-portal-adminpage-static-037" >App #</th>
                      <th className="pages-portal-adminpage-static-037" >Workshop &amp; Artisan</th>
                      <th className="pages-portal-adminpage-static-037" >Craft &amp; District</th>
                      <th className="pages-portal-adminpage-static-037" >Track / GI</th>
                      <th className="pages-portal-adminpage-static-037" >Artisan Card</th>
                      <th className="pages-portal-adminpage-static-037" >DB Status</th>
                      <th className="pages-portal-adminpage-static-037" >Admin Verification</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(ov.artisan_applications || []).map((appItem) => {
                      const isPending = ['SUBMITTED', 'UNDER_REVIEW', 'NEEDS_MORE_INFO'].includes(
                        appItem.application_status
                      );
                      return (
                        <tr
                          key={appItem.id}
                          className="pages-portal-adminpage-static-038" style={{ background: isPending ? 'var(--color-legacy-rgb-7f33b9ebaa)' : undefined }}>
                          <td className="pages-portal-adminpage-static-043" >
                            <div>{appItem.application_number}</div>
                            <div className="pages-portal-adminpage-static-064" >
                              {appItem.seller_profile_id?.slice(0, 8)}…
                            </div>
                          </td>
                          <td className="pages-portal-adminpage-static-037" >
                            <div className="pages-portal-adminpage-static-041" >{appItem.store_name}</div>
                            <div className="pages-portal-adminpage-static-065" >
                              {appItem.artisan_name}
                              {appItem.artisan_email ? ` • ${appItem.artisan_email}` : ''}
                              {appItem.artisan_phone ? ` • ${appItem.artisan_phone}` : ''}
                            </div>
                          </td>
                          <td className="pages-portal-adminpage-static-037" >
                            <div>{appItem.craft_specialty || '—'}</div>
                            <div className="pages-portal-adminpage-static-066" >
                              {appItem.workshop_district || '—'}
                            </div>
                          </td>
                          <td className="pages-portal-adminpage-static-037" >
                            <span className="pages-portal-adminpage-static-041" >
                              {appItem.verification_path === 'GI' ? 'GI Certified' : 'Standard Artisan'}
                            </span>
                            {appItem.claimed_gi_code && (
                              <div className="pages-portal-adminpage-static-067" >
                                {appItem.claimed_gi_code}
                              </div>
                            )}
                          </td>
                          <td className="pages-portal-adminpage-static-037" >
                            {appItem.artisan_card_scan_id ? (
                              <button
                                type="button"
                                className="btn-orange-outline pages-portal-adminpage-static-068"
                                onClick={() => handleViewArtisanCard(appItem)}>
                                View Artisan Card
                              </button>
                            ) : (
                              <span className="pages-portal-adminpage-static-069" >No card file</span>
                            )}
                          </td>
                          <td className="pages-portal-adminpage-static-050" >
                            <div>{appItem.application_status}</div>
                            {appItem.application_status === 'APPROVED' && (
                              <Link
                                to={`/artisan?id=${encodeURIComponent(appItem.seller_profile_id)}`} className="pages-portal-adminpage-static-070">
                                Open Live Profile →
                              </Link>
                            )}
                          </td>
                          <td className="pages-portal-adminpage-static-037" >
                            <div className="pages-portal-adminpage-static-071" >
                              {appItem.application_status !== 'APPROVED' && (
                                <button
                                  type="button"
                                  className="btn-orange pages-portal-adminpage-static-072"
                                  disabled={busyAppId === appItem.id}
                                  onClick={() => handleDecideArtisanApplication(appItem, 'APPROVE')}>
                                  Verify &amp; Push Live
                                </button>
                              )}
                              {appItem.application_status !== 'REJECTED' && (
                                <button
                                  type="button"
                                  className="btn-orange-outline pages-portal-adminpage-static-072"
                                  disabled={busyAppId === appItem.id}
                                  onClick={() => handleDecideArtisanApplication(appItem, 'REJECT')}>
                                  Reject
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {tab === 'admins' && (
          <section className="fk-panel-card pages-portal-adminpage-static-011" >
            <h2 className="pages-portal-adminpage-static-073" >
              <IconShield size={18} /> Authorized Admin Accounts (<code>admin_credentials</code> Table)
            </h2>
            <p className="pages-portal-adminpage-static-074" >
              Only active accounts listed in the <code>admin_credentials</code> database table can
              sign in at <code>/admin</code>. Passwords are stored securely as salted{' '}
              <code>PBKDF2-HMAC-SHA256</code> hashes (390,000 iterations) &mdash; never plaintext.
            </p>
            <div className="pages-portal-adminpage-static-034" >
              <table className="pages-portal-adminpage-static-035" >
                <thead>
                  <tr className="pages-portal-adminpage-static-036" >
                    <th className="pages-portal-adminpage-static-037" >Admin Name</th>
                    <th className="pages-portal-adminpage-static-037" >Authorized Email</th>
                    <th className="pages-portal-adminpage-static-037" >Credential Protection</th>
                    <th className="pages-portal-adminpage-static-037" >Status</th>
                    <th className="pages-portal-adminpage-static-037" >Last Login</th>
                  </tr>
                </thead>
                <tbody>
                  {(ov.admin_credentials || []).map((a) => (
                    <tr key={a.id} className="pages-portal-adminpage-static-038" >
                      <td className="pages-portal-adminpage-static-050" >{a.name}</td>
                      <td className="pages-portal-adminpage-static-050" >{a.email}</td>
                      <td className="pages-portal-adminpage-static-044" >
                        <span className="pages-portal-adminpage-static-075">
                          {a.password_configured !== false
                            ? `Configured (${a.hash_algorithm || 'PBKDF2-SHA256'})`
                            : 'Not Configured'}
                        </span>
                      </td>
                      <td className="pages-portal-adminpage-static-050" >
                        {a.is_active ? 'ACTIVE' : 'REVOKED'}
                      </td>
                      <td className="pages-portal-adminpage-static-044" >
                        {a.last_login_at ? new Date(a.last_login_at).toLocaleString() : 'Never'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="pages-portal-adminpage-static-076" >
              Provision, rotate passwords, or revoke accounts directly on your database server with:{' '}
              <code>python backend/scripts/create_admin_account.py --email &quot;...&quot; --password &quot;...&quot; --name &quot;...&quot;</code>
            </p>
          </section>
        )}

        {tab === 'sellers' && (() => {
          const sq = sellerSearch.trim().toLowerCase();
          const filteredSellers = (ov.sellers || []).filter((s) => {
            if (!sq) return true;
            return [s.store_name, s.workshop_district, s.craft_specialty, s.claimed_gi_code, s.verification_status, s.profile_status, s.id]
              .filter(Boolean)
              .join(' ')
              .toLowerCase()
              .includes(sq);
          });
          const filteredListings = (ov.listings || []).filter((l) => {
            if (!sq) return true;
            return [l.sku, l.title, l.status, l.id]
              .filter(Boolean)
              .join(' ')
              .toLowerCase()
              .includes(sq);
          });

          return (
          <section className="fk-panel-card pages-portal-adminpage-static-011" >
            <div className="pages-portal-adminpage-static-077" >
              <h2 className="pages-portal-adminpage-static-078" >Artisan Profiles &amp; Listings (Live DB)</h2>
              <div className="pages-portal-adminpage-static-079" >
                <span className="pages-portal-adminpage-static-019" >
                  <IconSearchScan size={16} />
                </span>
                <input
                  id="admin-seller-search"
                  type="search"
                  className="up-input pages-portal-adminpage-static-020"
                  aria-label="Search artisan workshops, districts, GI codes, or listing SKUs"
                  placeholder="Search workshop, district, GI code, or SKU…"
                  value={sellerSearch}
                  onChange={(e) => setSellerSearch(e.target.value)}
                  style={{ paddingRight: sellerSearch ? '2.2rem' : '0.85rem' }}
                />
                {sellerSearch && (
                  <button
                    type="button"
                    aria-label="Clear artisan search"
                    onClick={() => setSellerSearch('')} className="pages-portal-adminpage-static-021">
                    <IconX size={14} />
                  </button>
                )}
              </div>
            </div>
            <div className="pages-portal-adminpage-static-080" >
              <table className="pages-portal-adminpage-static-081" >
                <thead>
                  <tr className="pages-portal-adminpage-static-036" >
                    <th className="pages-portal-adminpage-static-037" >Workshop</th>
                    <th className="pages-portal-adminpage-static-037" >District</th>
                    <th className="pages-portal-adminpage-static-037" >Path / GI</th>
                    <th className="pages-portal-adminpage-static-037" >Status</th>
                    <th className="pages-portal-adminpage-static-037" >Verification</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredSellers.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="pages-portal-adminpage-static-082" >
                        No artisan workshops matched &ldquo;{sellerSearch.trim()}&rdquo;.
                      </td>
                    </tr>
                  ) : filteredSellers.map((s) => (
                    <tr key={s.id} className="pages-portal-adminpage-static-038" >
                      <td className="pages-portal-adminpage-static-050" >{s.store_name}</td>
                      <td className="pages-portal-adminpage-static-037" >{s.workshop_district || '—'}</td>
                      <td className="pages-portal-adminpage-static-037" >{s.verification_path} {s.claimed_gi_code ? `(${s.claimed_gi_code})` : ''}</td>
                      <td className="pages-portal-adminpage-static-037" >{s.verification_status} / {s.profile_status}</td>
                      <td className="pages-portal-adminpage-static-037" >
                        <div className="pages-portal-adminpage-static-071" >
                          {s.verification_status !== 'APPROVED' && (
                            <button
                              type="button"
                              className="btn-orange pages-portal-adminpage-static-068"
                              onClick={() => handleVerifySeller(s.id, 'APPROVED')}>
                              Approve Artisan
                            </button>
                          )}
                          {s.verification_status !== 'REJECTED' && (
                            <button
                              type="button"
                              className="btn-orange-outline pages-portal-adminpage-static-068"
                              onClick={() => handleVerifySeller(s.id, 'REJECTED')}>
                              Reject
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <h3 className="pages-portal-adminpage-static-083" >Craft Listings (Approve / Moderate Live DB)</h3>
            <div className="pages-portal-adminpage-static-034" >
              <table className="pages-portal-adminpage-static-081" >
                <thead>
                  <tr className="pages-portal-adminpage-static-036" >
                    <th className="pages-portal-adminpage-static-037" >SKU</th>
                    <th className="pages-portal-adminpage-static-037" >Title</th>
                    <th className="pages-portal-adminpage-static-037" >Price</th>
                    <th className="pages-portal-adminpage-static-037" >Status</th>
                    <th className="pages-portal-adminpage-static-037" >Moderation</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredListings.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="pages-portal-adminpage-static-082" >
                        No craft listings matched &ldquo;{sellerSearch.trim()}&rdquo;.
                      </td>
                    </tr>
                  ) : filteredListings.map((l) => (
                    <tr key={l.id} className="pages-portal-adminpage-static-038" >
                      <td className="pages-portal-adminpage-static-084" >{l.sku}</td>
                      <td className="pages-portal-adminpage-static-037" >{l.title}</td>
                      <td className="pages-portal-adminpage-static-037" >{inr(l.price)}</td>
                      <td className="pages-portal-adminpage-static-050" >{l.status}</td>
                      <td className="pages-portal-adminpage-static-037" >
                        <div className="pages-portal-adminpage-static-071" >
                          {l.status !== 'ACTIVE' && (
                            <button
                              type="button"
                              className="btn-orange pages-portal-adminpage-static-068"
                              onClick={() => handleModerateListing(l.id, 'ACTIVE')}>
                              Approve Live
                            </button>
                          )}
                          {l.status === 'ACTIVE' && (
                            <button
                              type="button"
                              className="btn-orange-outline pages-portal-adminpage-static-068"
                              onClick={() => handleModerateListing(l.id, 'PAUSED')}>
                              Pause
                            </button>
                          )}
                          {l.status !== 'REJECTED' && (
                            <button
                              type="button"
                              className="btn-orange-outline pages-portal-adminpage-static-068"
                              onClick={() => handleModerateListing(l.id, 'REJECTED')}>
                              Reject
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn-orange-outline pages-portal-adminpage-static-085"
                            onClick={() => handleDeleteListing(l)}>
                            Delete from DB
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          );
        })()}

        {tab === 'orders' && (
          <section className="fk-panel-card pages-portal-adminpage-static-011" >
            <h2 className="pages-portal-adminpage-static-086" >Retail Orders (Live DB)</h2>
            {(ov.orders || []).length === 0 ? (
              <p className="pages-portal-adminpage-static-033" >No retail orders placed in the database yet.</p>
            ) : (
              <div className="pages-portal-adminpage-static-034" >
                <table className="pages-portal-adminpage-static-081" >
                  <thead>
                    <tr className="pages-portal-adminpage-static-036" >
                      <th className="pages-portal-adminpage-static-037" >Order #</th>
                      <th className="pages-portal-adminpage-static-037" >Total</th>
                      <th className="pages-portal-adminpage-static-037" >Method</th>
                      <th className="pages-portal-adminpage-static-037" >Payment</th>
                      <th className="pages-portal-adminpage-static-037" >Fulfilment</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(ov.orders || []).map((o) => (
                      <tr key={o.id} className="pages-portal-adminpage-static-038" >
                        <td className="pages-portal-adminpage-static-084" >{o.order_number}</td>
                        <td className="pages-portal-adminpage-static-037" >{inr(o.total_amount)}</td>
                        <td className="pages-portal-adminpage-static-037" >{o.payment_method}</td>
                        <td className="pages-portal-adminpage-static-037" >{o.payment_status}</td>
                        <td className="pages-portal-adminpage-static-037" >{o.fulfilment_status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {tab === 'payments' && (
          <section className="fk-panel-card pages-portal-adminpage-static-011" >
            <h2 className="pages-portal-adminpage-static-086" >Razorpay Payments &amp; Refunds (Live DB)</h2>
            {data.payments.length === 0 ? (
              <p className="pages-portal-adminpage-static-087" >
                No Razorpay payment records in the database yet.
              </p>
            ) : (
              <div className="pages-portal-adminpage-static-080" >
                <table className="pages-portal-adminpage-static-035" >
                  <thead>
                    <tr className="pages-portal-adminpage-static-036" >
                      <th className="pages-portal-adminpage-static-037" >Reference</th>
                      <th className="pages-portal-adminpage-static-037" >Provider Payment</th>
                      <th className="pages-portal-adminpage-static-037" >Amount / Captured</th>
                      <th className="pages-portal-adminpage-static-037" >Refunded</th>
                      <th className="pages-portal-adminpage-static-037" >Status</th>
                      <th className="pages-portal-adminpage-static-037" >Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.payments.map((p) => {
                      const pStatus = p.payment_status || p.status || '—';
                      return (
                        <tr key={p.id} className="pages-portal-adminpage-static-038" >
                          <td className="pages-portal-adminpage-static-043" >
                            {p.payment_reference || p.id}
                          </td>
                          <td className="pages-portal-adminpage-static-045" >
                            {p.provider_payment_id || p.provider_order_id || '—'}
                          </td>
                          <td className="pages-portal-adminpage-static-037" >
                            {inr(p.amount)} / {inr(p.captured_amount)}
                          </td>
                          <td className="pages-portal-adminpage-static-037" >{inr(p.refunded_amount)}</td>
                          <td className="pages-portal-adminpage-static-050" >{pStatus}</td>
                          <td className="pages-portal-adminpage-static-037" >
                            {pStatus === 'CAPTURED' && (
                              <button
                                type="button"
                                className="btn-orange-outline pages-portal-adminpage-static-088"
                                onClick={() => handleRefund(p)}>
                                Full Refund
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            <h3 className="pages-portal-adminpage-static-083" >Refund Ledger ({data.refunds.length})</h3>
            {data.refunds.length === 0 ? (
              <p className="pages-portal-adminpage-static-089" >
                No refunds initiated yet.
              </p>
            ) : (
              <div className="pages-portal-adminpage-static-080" >
                <table className="pages-portal-adminpage-static-090" >
                  <thead>
                    <tr className="pages-portal-adminpage-static-036" >
                      <th className="pages-portal-adminpage-static-091" >Refund Ref</th>
                      <th className="pages-portal-adminpage-static-091" >Type</th>
                      <th className="pages-portal-adminpage-static-091" >Amount</th>
                      <th className="pages-portal-adminpage-static-091" >Status</th>
                      <th className="pages-portal-adminpage-static-091" >Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.refunds.map((r) => (
                      <tr key={r.id} className="pages-portal-adminpage-static-038" >
                        <td className="pages-portal-adminpage-static-092" >
                          {r.refund_reference}
                        </td>
                        <td className="pages-portal-adminpage-static-091" >{r.refund_type}</td>
                        <td className="pages-portal-adminpage-static-091" >{inr(r.amount)}</td>
                        <td className="pages-portal-adminpage-static-093" >{r.refund_status}</td>
                        <td className="pages-portal-adminpage-static-091" >{r.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <h3 className="pages-portal-adminpage-static-083" >Razorpay Webhook Events ({data.webhooks.length})</h3>
            {data.webhooks.length === 0 ? (
              <p className="pages-portal-adminpage-static-094" >No webhook deliveries recorded yet.</p>
            ) : (
              <div className="pages-portal-adminpage-static-034" >
                <table className="pages-portal-adminpage-static-095" >
                  <thead>
                    <tr className="pages-portal-adminpage-static-036" >
                      <th className="pages-portal-adminpage-static-091" >Event ID</th>
                      <th className="pages-portal-adminpage-static-091" >Type</th>
                      <th className="pages-portal-adminpage-static-091" >HMAC Verified</th>
                      <th className="pages-portal-adminpage-static-091" >Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.webhooks.map((w) => (
                      <tr key={w.id} className="pages-portal-adminpage-static-038" >
                        <td className="pages-portal-adminpage-static-092" >
                          {w.provider_event_id}
                        </td>
                        <td className="pages-portal-adminpage-static-091" >{w.event_type}</td>
                        <td className="pages-portal-adminpage-static-091" >{w.signature_verified ? 'YES' : 'NO'}</td>
                        <td className="pages-portal-adminpage-static-091" >{w.processing_status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {tab === 'guardrails' && (
          <section className="fk-panel-card pages-portal-adminpage-static-011" >
            <h2 className="pages-portal-adminpage-static-086" >ASIGS Guardrail Review Queue (Live DB)</h2>
            {data.cases.length === 0 ? (
              <p className="pages-portal-adminpage-static-096" >
                No guardrail cases pending review.
              </p>
            ) : (
              <div className="pages-portal-adminpage-static-097" >
                {data.cases.map((c) => (
                  <div
                    key={c.id} className="pages-portal-adminpage-static-098">
                    <div>
                      <div>
                        <strong>{c.case_number}</strong> &middot; {c.workflow_name} ({c.target_type})
                      </div>
                      <div className="pages-portal-adminpage-static-099" >
                        Outcome: <strong>{c.guardrail_outcome}</strong> &middot; Case:{' '}
                        <strong>{c.case_status}</strong>
                        {Array.isArray(c.reason_codes) && c.reason_codes.length > 0 && (
                          <> &middot; Rules: <code>{c.reason_codes.join(', ')}</code></>
                        )}
                      </div>
                      {c.decision_reason && (
                        <div className="pages-portal-adminpage-static-100" >
                          Decision note: {c.decision_reason}
                        </div>
                      )}
                    </div>
                    {c.case_status === 'OPEN' && (
                      <div className="pages-portal-adminpage-static-101" >
                        <button
                          type="button"
                          className="btn-orange pages-portal-adminpage-static-102"
                          onClick={() => handleCaseDecision(c.id, 'APPROVE')}>
                          Approve
                        </button>
                        <button
                          type="button"
                          className="btn-orange-outline pages-portal-adminpage-static-102"
                          onClick={() => handleCaseDecision(c.id, 'REJECT')}>
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            <h3 className="pages-portal-adminpage-static-083" >Active ASIGS Guardrail Rules ({data.rules.length})</h3>
            {data.rules.length === 0 ? (
              <p className="pages-portal-adminpage-static-103" >No rules seeded yet.</p>
            ) : (
              <div className="pages-portal-adminpage-static-034" >
                <table className="pages-portal-adminpage-static-095" >
                  <thead>
                    <tr className="pages-portal-adminpage-static-036" >
                      <th className="pages-portal-adminpage-static-091" >Rule Code</th>
                      <th className="pages-portal-adminpage-static-091" >Layer</th>
                      <th className="pages-portal-adminpage-static-091" >Description</th>
                      <th className="pages-portal-adminpage-static-091" >Default Outcome</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rules.map((r) => (
                      <tr key={r.id} className="pages-portal-adminpage-static-038" >
                        <td className="pages-portal-adminpage-static-092" >
                          {r.rule_code}
                        </td>
                        <td className="pages-portal-adminpage-static-091" >{r.layer}</td>
                        <td className="pages-portal-adminpage-static-091" >{r.name}</td>
                        <td className="pages-portal-adminpage-static-093" >{r.default_outcome}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {tab === 'craftproof' && (
          <AdminCraftProofTab adminToken={adminToken} toast={toast} />
        )}

        {tab === 'trust' && (
          <AdminTrustOpsTab adminToken={adminToken} toast={toast} />
        )}

        {tab === 'security' && (
          <AdminSecurityTab
            adminToken={adminToken}
            toast={toast}
            onSignedOutAll={() => {
              clearAdminSession('All administrator sessions were signed out. Please sign in again.');
            }}
          />
        )}
      </main>

      {deleteConfirmUser && (
        <div
          role="dialog"
          aria-modal="true"
          onClick={() => {
            if (!busyDeleteUserId) {
              setDeleteConfirmUser(null);
              setDeleteConfirmError('');
            }
          }} className="pages-portal-adminpage-static-104">
          <div
            className="fk-panel-card pages-portal-adminpage-static-105"
            onClick={(e) => e.stopPropagation()}>
            <h3 className="pages-portal-adminpage-static-106" >
              Delete User from DB &amp; Clerk?
            </h3>
            <p className="pages-portal-adminpage-static-107" >
              You are about to remove <strong>{deleteConfirmUser.name}</strong> (
              <code>{deleteConfirmUser.email}</code>, role <code>{deleteConfirmUser.role_code}</code>).
            </p>
            <p className="pages-portal-adminpage-static-108" >
              Accounts without historical orders or payouts are permanently deleted from the
              database (including unpurchased listings and profile data). Accounts linked to past
              orders are anonymized to preserve receipts, and all accounts are{' '}
              <strong>automatically deleted from Clerk</strong>.
            </p>
            <div className="pages-portal-adminpage-static-109" >
              <label
                htmlFor="admin-delete-reason" className="pages-portal-adminpage-static-110">
                Audit Reason (optional)
              </label>
              <input
                id="admin-delete-reason"
                type="text"
                className="up-input"
                maxLength={300}
                placeholder="e.g. Test account cleanup or user support request"
                value={deleteConfirmReason}
                disabled={Boolean(busyDeleteUserId)}
                onChange={(e) => setDeleteConfirmReason(e.target.value)}
              />
            </div>
            {deleteConfirmError && (
              <div
                role="alert" className="pages-portal-adminpage-static-111">
                {deleteConfirmError}
              </div>
            )}
            <div className="pages-portal-adminpage-static-112" >
              <button
                type="button"
                className="btn-orange-outline"
                disabled={Boolean(busyDeleteUserId)}
                onClick={() => {
                  setDeleteConfirmUser(null);
                  setDeleteConfirmError('');
                }}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn-orange pages-portal-adminpage-static-113"
                disabled={Boolean(busyDeleteUserId)}
                onClick={handleConfirmDeleteUser}>
                {busyDeleteUserId ? 'Deleting…' : 'Confirm Delete (DB + Clerk)'}
              </button>
            </div>
          </div>
        </div>
      )}

      {cardPreviewModal && (
        <div
          role="dialog"
          aria-modal="true"
          onClick={closeCardPreviewModal} className="pages-portal-adminpage-static-104">
          <div
            className="fk-panel-card pages-portal-adminpage-static-114"
            onClick={(e) => e.stopPropagation()}>
            <div className="pages-portal-adminpage-static-115" >
              <div>
                <h3 className="pages-portal-adminpage-static-078" >
                  Artisan Card Inspection — {cardPreviewModal.storeName}
                </h3>
                <div className="pages-portal-adminpage-static-116" >
                  Application <code>{cardPreviewModal.appNumber}</code> • {cardPreviewModal.artisanName} •{' '}
                  <code>{cardPreviewModal.filename}</code>
                </div>
              </div>
              <button type="button" className="btn-orange-outline" onClick={closeCardPreviewModal}>
                Close
              </button>
            </div>

            <div className="pages-portal-adminpage-static-117">
              <div
                aria-hidden="true" className="pages-portal-adminpage-static-118">
                HunarLink Verification Review Only &bull; {authState.email || 'Admin'}
              </div>
              {cardPreviewModal.mimeType === 'application/pdf' ? (
                <iframe
                  title="Artisan Card PDF"
                  src={cardPreviewModal.blobUrl} className="pages-portal-adminpage-static-119"
                />
              ) : (
                <img
                  src={cardPreviewModal.blobUrl}
                  alt={`Artisan Card for ${cardPreviewModal.storeName}`} className="pages-portal-adminpage-static-120"
                loading="lazy" decoding="async" />
              )}
            </div>

            {cardPreviewModal.status !== 'APPROVED' && (
              <div className="pages-portal-adminpage-static-112" >
                <button
                  type="button"
                  className="btn-orange-outline"
                  disabled={busyAppId === cardPreviewModal.applicationId}
                  onClick={() =>
                    handleDecideArtisanApplication(
                      {
                        id: cardPreviewModal.applicationId,
                        store_name: cardPreviewModal.storeName,
                        application_number: cardPreviewModal.appNumber
                      },
                      'REJECT'
                    )
                  }
                >
                  Reject Application
                </button>
                <button
                  type="button"
                  className="btn-orange"
                  disabled={busyAppId === cardPreviewModal.applicationId}
                  onClick={() =>
                    handleDecideArtisanApplication(
                      {
                        id: cardPreviewModal.applicationId,
                        store_name: cardPreviewModal.storeName,
                        application_number: cardPreviewModal.appNumber
                      },
                      'APPROVE'
                    )
                  }
                >
                  Verify Card &amp; Push Artisan Live
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}

function AdminSecurityTab({ adminToken, toast, onSignedOutAll }) {
  const [mfaStatus, setMfaStatus] = useState({ mfa_enabled: false, token_version: 1, mfa_enabled_at: null });
  const [setupData, setSetupData] = useState(null);
  const [verifyCode, setVerifyCode] = useState('');
  const [disableForm, setDisableForm] = useState({ password: '', totpCode: '' });
  const [busy, setBusy] = useState(false);

  const loadStatus = useCallback(async () => {
    if (!adminToken) return;
    try {
      const res = await fetchAdminMfaStatus(adminToken);
      setMfaStatus(res);
    } catch {
      /* ignore */
    }
  }, [adminToken]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  async function handleStartSetup() {
    setBusy(true);
    try {
      const res = await setupAdminMfa(adminToken);
      setSetupData(res);
      setVerifyCode('');
    } catch (err) {
      toast(err?.message || 'Could not start MFA setup.', 'error');
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifySetup(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await verifyAdminMfa(verifyCode.trim(), adminToken);
      setMfaStatus(res);
      setSetupData(null);
      setVerifyCode('');
      toast('Two-factor authentication (TOTP) enabled for Admin login.', 'success');
    } catch (err) {
      toast(err?.message || 'Invalid 6-digit MFA code.', 'error');
    } finally {
      setBusy(false);
    }
  }

  async function handleDisableMfa(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await disableAdminMfa(
        { password: disableForm.password, totpCode: disableForm.totpCode.trim() },
        adminToken
      );
      setMfaStatus(res);
      setDisableForm({ password: '', totpCode: '' });
      toast('Two-factor authentication disabled.');
    } catch (err) {
      toast(err?.message || 'Could not disable MFA.', 'error');
    } finally {
      setBusy(false);
    }
  }

  async function handleLogoutAll() {
    setBusy(true);
    try {
      await logoutAllAdminSessions(adminToken);
      toast('All active administrator sessions invalidated.', 'success');
      if (onSignedOutAll) onSignedOutAll();
    } catch (err) {
      toast(err?.message || 'Could not invalidate all sessions.', 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="fk-panel-card pages-portal-adminpage-static-121" >
      <div>
        <h2 className="pages-portal-adminpage-static-122" >Administrator MFA &amp; Sessions</h2>
        <p className="pages-portal-adminpage-static-123" >
          Protect privileged admin actions with an RFC 6238 authenticator app (Google Authenticator,
          1Password, Authy) and invalidate all active JWT sessions globally.
        </p>
      </div>

      <div className="pages-portal-adminpage-static-124">
        <div className="pages-portal-adminpage-static-125" >
          <div className="pages-portal-adminpage-static-126" >2FA / TOTP STATUS</div>
          <div className="pages-portal-adminpage-static-127" >
            {mfaStatus.mfa_enabled ? 'Enabled & Enforced at Sign-In' : 'Not Enabled Yet'}
          </div>

          {!mfaStatus.mfa_enabled && !setupData && (
            <button type="button" className="btn-orange" onClick={handleStartSetup} disabled={busy}>
              Enable TOTP 2FA
            </button>
          )}

          {!mfaStatus.mfa_enabled && setupData && (
            <form onSubmit={handleVerifySetup} className="pages-portal-adminpage-static-128" >
              <div className="pages-portal-adminpage-static-129" >
                <img
                  src={`data:image/svg+xml;utf8,${encodeURIComponent(setupData.qr_svg)}`}
                  alt="Scan TOTP QR code with authenticator app"
                  width={132}
                  height={132} className="pages-portal-adminpage-static-130"
                loading="eager" decoding="async" />
                <div className="pages-portal-adminpage-static-131" >
                  <div className="pages-portal-adminpage-static-132" >MANUAL SETUP KEY</div>
                  <code className="pages-portal-adminpage-static-133" >{setupData.secret}</code>
                </div>
              </div>
              <label className="pages-portal-adminpage-static-134" >
                Confirm 6-digit code
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={8}
                  value={verifyCode}
                  onChange={(e) => setVerifyCode(e.target.value)}
                  placeholder="123456"
                  required className="pages-portal-adminpage-static-135"
                />
              </label>
              <div className="pages-portal-adminpage-static-101" >
                <button type="submit" className="btn-orange" disabled={busy}>
                  Verify &amp; Activate 2FA
                </button>
                <button
                  type="button"
                  className="btn-orange-outline"
                  onClick={() => setSetupData(null)}
                  disabled={busy}
                >
                  Cancel
                </button>
              </div>
            </form>
          )}

          {mfaStatus.mfa_enabled && (
            <form onSubmit={handleDisableMfa} className="pages-portal-adminpage-static-136" >
              <div className="pages-portal-adminpage-static-116" >
                To disable 2FA, confirm your admin password and a current 6-digit code:
              </div>
              <input
                type="password"
                aria-label="Admin password to disable 2FA"
                placeholder="Admin password"
                value={disableForm.password}
                onChange={(e) => setDisableForm((p) => ({ ...p, password: e.target.value }))}
                required className="pages-portal-adminpage-static-137"
              />
              <input
                type="text"
                aria-label="6-digit authenticator code to disable 2FA"
                inputMode="numeric"
                maxLength={8}
                placeholder="6-digit authenticator code"
                value={disableForm.totpCode}
                onChange={(e) => setDisableForm((p) => ({ ...p, totpCode: e.target.value }))}
                required className="pages-portal-adminpage-static-137"
              />
              <button type="submit" className="btn-orange-outline" disabled={busy}>
                Disable TOTP 2FA
              </button>
            </form>
          )}
        </div>

        <div className="pages-portal-adminpage-static-125" >
          <div className="pages-portal-adminpage-static-126" >SESSION CONTROL</div>
          <div className="pages-portal-adminpage-static-138" >
            Session Version #{mfaStatus.token_version || 1}
          </div>
          <p className="pages-portal-adminpage-static-139" >
            Immediately revokes every active Administrator JWT token across all browsers and devices.
          </p>
          <button
            type="button"
            className="btn-orange-outline pages-portal-adminpage-static-140"
            onClick={handleLogoutAll}
            disabled={busy}>
            Log Out All Admin Sessions Everywhere
          </button>
        </div>
      </div>
    </section>
  );
}

