// Pharmacy dashboard stock & price update handlers (Phase 9)

const toastEl = document.getElementById('dashboardToast');
const addForm = document.getElementById('addInventoryForm');
const filterInput = document.getElementById('inventoryFilter');

function showToast(message, type = 'success') {
  toastEl.className = `alert alert-${type}`;
  toastEl.textContent = message;
  setTimeout(() => {
    toastEl.classList.add('d-none');
  }, 3500);
}

async function saveInventoryRow(medicineId, stockQty, price, rowEl = null) {
  const res = await fetch('/api/inventory/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      medicine_id: Number(medicineId),
      stock_qty: Number(stockQty),
      price: Number(price),
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.error || 'Failed to update inventory.', 'danger');
    return;
  }

  const item = data.item;
  showToast(`Updated ${item.brand_name}: ${item.stock_qty} units @ ${item.price.toFixed(2)}`);

  if (rowEl) {
    const statusCell = rowEl.querySelector('.status-cell');
    const updatedCell = rowEl.querySelector('.updated-cell');
    statusCell.innerHTML = item.is_available
      ? '<span class="badge bg-success">In Stock</span>'
      : '<span class="badge bg-danger">Out of Stock</span>';
    updatedCell.textContent = item.last_updated;
  } else {
    window.location.reload();
  }
}

document.querySelectorAll('.save-row-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const row = btn.closest('tr');
    const medId = row.dataset.medicineId;
    const qty = row.querySelector('.qty-input').value;
    const price = row.querySelector('.price-input').value;
    saveInventoryRow(medId, qty, price, row);
  });
});

if (addForm) {
  addForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const medId = document.getElementById('addMedicineId').value;
    const qty = document.getElementById('addStockQty').value;
    const price = document.getElementById('addPrice').value;
    if (!medId) return;
    const existingRow = document.querySelector(`tr[data-medicine-id="${medId}"]`);
    if (existingRow) {
      existingRow.querySelector('.qty-input').value = qty;
      existingRow.querySelector('.price-input').value = price;
    }
    saveInventoryRow(medId, qty, price, existingRow);
  });
}

if (filterInput) {
  filterInput.addEventListener('input', () => {
    const term = filterInput.value.trim().toLowerCase();
    document.querySelectorAll('#inventoryTable tbody tr').forEach((row) => {
      const hay = row.dataset.search || '';
      row.classList.toggle('d-none', term !== '' && !hay.includes(term));
    });
  });
}
