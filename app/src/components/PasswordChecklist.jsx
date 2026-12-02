import React from 'react';
import { evaluatePassword } from '../utils/passwordPolicy.js';
import './PasswordChecklist.inline.css';

export default function PasswordChecklist({ password = '', confirmPassword = null }) {
  const pwd = String(password || '');
  const evalRes = evaluatePassword(pwd);
  const progressPct = pwd.length === 0 ? 0 : Math.round((evalRes.passedCount / evalRes.totalRules) * 100);
  const hasConfirm = confirmPassword !== null;
  const confirmMatches = hasConfirm && pwd.length > 0 && pwd === String(confirmPassword || '');

  return (
    <div
      className="hl-pw-checklist components-passwordchecklist-static-001"
      aria-live="polite">
      <div className="components-passwordchecklist-static-002">
        <span>Password Requirements</span>
        {pwd.length > 0 && (
          <span className="components-passwordchecklist-static-003" style={{ color: evalRes.strengthColor }}>
            {evalRes.strengthLabel}
          </span>
        )}
      </div>

      <div className="components-passwordchecklist-static-004">
        <div
          className="components-passwordchecklist-static-005" style={{ width: `${progressPct}%`, background: evalRes.strengthColor }}
        />
      </div>

      <ul className="components-passwordchecklist-static-006">
        {evalRes.results.map((rule) => {
          const activeColor = rule.passed
            ? '#15803d'
            : pwd.length > 0
              ? '#64748b'
              : '#4b5b53';
          return (
            <li
              key={rule.id}
              className="components-passwordchecklist-static-007" style={{ color: activeColor, fontWeight: rule.passed ? 600 : 400 }}>
              <span
                aria-hidden="true"
                className="components-passwordchecklist-static-008" style={{ background: rule.passed ? 'var(--color-legacy-dcfce7)' : 'var(--color-legacy-rgb-6288b8e04c)', color: rule.passed ? 'var(--color-passport-success)' : 'var(--color-legacy-64748b)' }}>
                {rule.passed ? '✓' : '•'}
              </span>
              <span>{rule.label}</span>
            </li>
          );
        })}

        {hasConfirm && String(confirmPassword || '').length > 0 && (
          <li
            className="components-passwordchecklist-static-009" style={{ color: confirmMatches ? 'var(--color-passport-success)' : 'var(--color-passport-danger-strong)' }}>
            <span
              aria-hidden="true"
              className="components-passwordchecklist-static-008" style={{ background: confirmMatches ? 'var(--color-legacy-dcfce7)' : 'var(--color-legacy-fee2e2)', color: confirmMatches ? 'var(--color-passport-success)' : 'var(--color-passport-danger-strong)' }}>
              {confirmMatches ? '✓' : '✕'}
            </span>
            <span>{confirmMatches ? 'Passwords match' : 'Passwords do not match'}</span>
          </li>
        )}
      </ul>
    </div>
  );
}
