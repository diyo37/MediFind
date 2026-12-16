// Reusable live password strength indicator & suggestion helper

function evaluatePassword(pw) {
  const hasMinLen = pw.length >= 8;
  const hasLetter = /[A-Za-z]/.test(pw);
  const hasNumber = /\d/.test(pw);
  const hasSpecial = /[^A-Za-z0-9]/.test(pw);
  const hasUpperAndLower = /[a-z]/.test(pw) && /[A-Z]/.test(pw);

  const checks = [hasMinLen, hasLetter, hasNumber, hasSpecial];
  const passed = checks.filter(Boolean).length;

  let label = 'Weak';
  let colorClass = 'bg-danger';
  let textClass = 'text-danger';
  let widthPct = 25;

  if (passed === 4 && hasUpperAndLower && pw.length >= 10) {
    label = 'Strong';
    colorClass = 'bg-success';
    textClass = 'text-success';
    widthPct = 100;
  } else if (passed === 4) {
    label = 'Strong';
    colorClass = 'bg-success';
    textClass = 'text-success';
    widthPct = 85;
  } else if (passed === 3) {
    label = 'Fair';
    colorClass = 'bg-warning';
    textClass = 'text-warning-emphasis';
    widthPct = 60;
  } else if (passed === 2) {
    label = 'Weak';
    colorClass = 'bg-danger';
    textClass = 'text-danger';
    widthPct = 35;
  }

  const missing = [];
  if (!hasMinLen) missing.push('at least 8 characters');
  if (!hasLetter) missing.push('letters (A-Z)');
  if (!hasNumber) missing.push('numbers (0-9)');
  if (!hasSpecial) missing.push('a special character (!@#$%^&*)');

  const suggestion =
    missing.length === 0
      ? 'Strong password! Meets all requirements.'
      : `Suggestion: Add ${missing.join(', ')}.`;

  return {
    passed,
    label,
    colorClass,
    textClass,
    widthPct,
    hasMinLen,
    hasLetter,
    hasNumber,
    hasSpecial,
    suggestion,
  };
}

function initPasswordStrength(inputId, containerId) {
  const input = document.getElementById(inputId);
  const container = document.getElementById(containerId);
  if (!input || !container) return;

  const badge = (ok, text) =>
    `<span class="badge ${ok ? 'bg-success-subtle text-success border border-success-subtle' : 'bg-light text-muted border'} me-1 mb-1">${ok ? '&#10003;' : '&bull;'} ${text}</span>`;

  input.addEventListener('input', () => {
    const val = input.value;
    if (!val) {
      container.innerHTML = '';
      return;
    }

    const res = evaluatePassword(val);
    container.innerHTML = `
      <div class="mt-2">
        <div class="d-flex justify-content-between align-items-center small mb-1">
          <span class="fw-semibold ${res.textClass}">Strength: ${res.label}</span>
          <span class="text-muted">${val.length} chars</span>
        </div>
        <div class="progress mb-2" style="height: 6px;">
          <div class="progress-bar ${res.colorClass}" role="progressbar" style="width: ${res.widthPct}%;"></div>
        </div>
        <div class="mb-1">
          ${badge(res.hasMinLen, '8+ chars')}
          ${badge(res.hasLetter, 'Alphabets')}
          ${badge(res.hasNumber, 'Numbers')}
          ${badge(res.hasSpecial, 'Special char')}
        </div>
        <div class="small ${res.passed === 4 ? 'text-success' : 'text-muted'}">${res.suggestion}</div>
      </div>
    `;
  });
}
