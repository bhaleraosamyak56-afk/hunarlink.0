/* ==========================================================================
   Contact addresses
   --------------------------------------------------------------------------
   The policy pages promise that a collector can reach a human, and the
   addresses they print have to be addresses that actually receive mail.
   They were previously hardcoded in six places across three files, all
   pointing at `@hunarlink.in` — a domain that does not resolve, so every one
   of those promises was unkeepable.

   They are collected here so there is one place to correct them. Set the
   environment variables below in `app/.env.local` once the real mailboxes
   exist; until then the defaults are clearly marked as unverified in the UI
   rather than silently printed as if they worked.
   ========================================================================== */

function env(name, fallback) {
  const raw = String(import.meta.env[name] ?? '').trim();
  return raw || fallback;
}

/** General buyer support and order enquiries. */
export const SUPPORT_EMAIL = env('VITE_SUPPORT_EMAIL', 'support@hunarlink.in');

/** DPDP Data Principal requests and the grievance officer. */
export const PRIVACY_EMAIL = env('VITE_PRIVACY_EMAIL', 'privacy@hunarlink.in');

/**
 * Whether the addresses above have been confirmed to receive mail. Defaults to
 * false so a deploy cannot accidentally advertise a dead mailbox: the UI shows
 * the address for reference but tells the reader it is pending instead of
 * offering a mailto: link that bounces.
 */
export const CONTACT_EMAILS_VERIFIED =
  env('VITE_CONTACT_EMAILS_VERIFIED', '') === 'true';

export const supportMailto = CONTACT_EMAILS_VERIFIED
  ? `mailto:${SUPPORT_EMAIL}`
  : null;

export const privacyMailto = CONTACT_EMAILS_VERIFIED
  ? `mailto:${PRIVACY_EMAIL}`
  : null;
