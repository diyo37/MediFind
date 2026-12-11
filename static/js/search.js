// Customer search, confirmation flow & availability rendering (Phase 9)

const searchForm = document.getElementById('searchForm');
const queryInput = document.getElementById('queryInput');
const nlpSummary = document.getElementById('nlpSummary');
const candidatesSection = document.getElementById('candidatesSection');
const candidatesList = document.getElementById('candidatesList');
const availabilitySection = document.getElementById('availabilitySection');
const selectedMedicineHeader = document.getElementById('selectedMedicineHeader');
const exactStockBody = document.getElementById('exactStockBody');
const potentialMatchesWrapper = document.getElementById('potentialMatchesWrapper');
const potentialStockBody = document.getElementById('potentialStockBody');
const verificationBanner = document.getElementById('verificationBanner');
const togglePotentialBtn = document.getElementById('togglePotentialBtn');

let currentMedicineId = null;

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str ?? '';
  return div.innerHTML;
}

async function runSearch(queryText) {
  queryInput.value = queryText;
  availabilitySection.classList.add('d-none');

  const res = await fetch('/api/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query: queryText }),
  });
  const data = await res.json();

  if (!res.ok) {
    nlpSummary.className = 'alert alert-danger mb-4';
    nlpSummary.textContent = data.error || 'Search failed.';
    candidatesSection.classList.add('d-none');
    return;
  }

  const ext = data.extracted || {};
  nlpSummary.className = 'alert alert-light border mb-4';
  nlpSummary.innerHTML = `
    <strong>Normalized Query:</strong> <code>${escapeHtml(data.normalized_query)}</code>
    ${ext.strength ? `<span class="badge bg-secondary ms-2">Strength: ${escapeHtml(ext.strength)}</span>` : ''}
    ${ext.dosage_form ? `<span class="badge bg-secondary ms-1">Form: ${escapeHtml(ext.dosage_form)}</span>` : ''}
    ${ext.release_type ? `<span class="badge bg-secondary ms-1">Release: ${escapeHtml(ext.release_type)}</span>` : ''}
  `;

  candidatesList.innerHTML = '';
  candidatesSection.classList.remove('d-none');

  if (!data.candidates || data.candidates.length === 0) {
    candidatesList.innerHTML = '<div class="col-12"><div class="alert alert-warning">No matching medicines found in the curated catalogue.</div></div>';
    return;
  }

  data.candidates.forEach((cand) => {
    const col = document.createElement('div');
    col.className = 'col-md-6';
    col.innerHTML = `
      <div class="card candidate-card h-100 shadow-sm">
        <div class="card-body d-flex flex-column justify-content-between">
          <div>
            <div class="d-flex justify-content-between align-items-start">
              <h3 class="h6 fw-bold mb-1">${escapeHtml(cand.brand_name)}</h3>
              <span class="badge bg-primary">${cand.match_score}% match</span>
            </div>
            <div class="small text-muted mb-2">${escapeHtml(cand.generic_name)}</div>
            <div class="small">
              <span class="badge bg-light text-dark border">${escapeHtml(cand.active_ingredient)}</span>
              <span class="badge bg-light text-dark border">${escapeHtml(cand.strength)}</span>
              <span class="badge bg-light text-dark border">${escapeHtml(cand.dosage_form)}</span>
              <span class="badge bg-light text-dark border">${escapeHtml(cand.route)}</span>
              <span class="badge bg-light text-dark border">${escapeHtml(cand.release_type)}</span>
            </div>
          </div>
          <div class="mt-3 d-grid">
            <button type="button" class="btn btn-outline-primary btn-sm confirm-btn">
              Confirm &amp; Check Pharmacy Stock
            </button>
          </div>
        </div>
      </div>
    `;
    col.querySelector('.confirm-btn').addEventListener('click', () => {
      loadAvailability(cand.medicine_id, false);
    });
    candidatesList.appendChild(col);
  });
}

async function loadAvailability(medicineId, includePotential = false) {
  currentMedicineId = medicineId;
  const url = `/api/medicine/${medicineId}/availability${includePotential ? '?include_potential=1' : ''}`;
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) return;

  const med = data.medicine;
  selectedMedicineHeader.innerHTML = `
    <div class="card border-primary shadow-sm">
      <div class="card-body">
        <h2 class="h5 fw-bold mb-1">${escapeHtml(med.brand_name)}</h2>
        <div class="text-muted small mb-2">
          Generic: ${escapeHtml(med.generic_name)} | Manufacturer: ${escapeHtml(med.manufacturer)}
        </div>
        <div class="small">
          <strong>5-Attribute Spec:</strong>
          ${escapeHtml(med.active_ingredient)} &bull;
          ${escapeHtml(med.strength)} &bull;
          ${escapeHtml(med.dosage_form)} &bull;
          ${escapeHtml(med.route)} &bull;
          ${escapeHtml(med.release_type)}
        </div>
      </div>
    </div>
  `;

  exactStockBody.innerHTML = '';
  data.exact_matches.forEach((row) => {
    const tr = document.createElement('tr');
    const badge = row.is_available
      ? '<span class="badge bg-success">In Stock</span>'
      : '<span class="badge bg-danger">Out of Stock</span>';
    tr.innerHTML = `
      <td class="fw-semibold">${escapeHtml(row.shop_name)}</td>
      <td class="small text-muted">${escapeHtml(row.address)}, ${escapeHtml(row.city)}<br>${escapeHtml(row.phone)}</td>
      <td>${badge}</td>
      <td>${row.stock_qty}</td>
      <td>${row.price.toFixed(2)}</td>
      <td class="small text-muted">${escapeHtml(row.last_updated)}</td>
    `;
    exactStockBody.appendChild(tr);
  });

  if (data.has_exact_stock && !includePotential) {
    togglePotentialBtn.classList.remove('d-none');
    potentialMatchesWrapper.classList.add('d-none');
  } else {
    togglePotentialBtn.classList.add('d-none');
    potentialMatchesWrapper.classList.remove('d-none');
  }

  verificationBanner.textContent = data.verification_notice;
  potentialStockBody.innerHTML = '';

  if (data.potential_matches.length === 0) {
    potentialStockBody.innerHTML = '<tr><td colspan="6" class="text-muted text-center py-3">No in-stock 5-attribute potential matches found.</td></tr>';
  } else {
    data.potential_matches.forEach((pm) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td class="fw-semibold">${escapeHtml(pm.brand_name)}</td>
        <td class="small text-muted">${escapeHtml(pm.active_ingredient)} | ${escapeHtml(pm.strength)} | ${escapeHtml(pm.dosage_form)} | ${escapeHtml(pm.route)} | ${escapeHtml(pm.release_type)}</td>
        <td><div class="fw-semibold">${escapeHtml(pm.shop_name)}</div><div class="small text-muted">${escapeHtml(pm.phone)}</div></td>
        <td><span class="badge bg-success">${pm.stock_qty}</span></td>
        <td>${pm.price.toFixed(2)}</td>
        <td class="small text-muted">${escapeHtml(pm.last_updated)}</td>
      `;
      potentialStockBody.appendChild(tr);
    });
  }

  availabilitySection.classList.remove('d-none');
  availabilitySection.scrollIntoView({ behavior: 'smooth' });
}

searchForm.addEventListener('submit', (e) => {
  e.preventDefault();
  runSearch(queryInput.value.trim());
});

document.querySelectorAll('.sample-chip').forEach((btn) => {
  btn.addEventListener('click', () => runSearch(btn.dataset.query));
});

togglePotentialBtn.addEventListener('click', () => {
  if (currentMedicineId) {
    loadAvailability(currentMedicineId, true);
  }
});

// Auto-run search if ?q=... was passed from the landing page
const initialQuery = new URLSearchParams(window.location.search).get('q');
if (initialQuery && initialQuery.trim()) {
  runSearch(initialQuery.trim());
}
