import {init as initFormatting} from "./formatting.js";

export function initProducerDashboard(productsUrl, ordersUrl, transactionsUrl, username) {
    initFormatting();

    // ── Tab switching ─────────────────────────────────────────────
    const tabButtons = document.querySelectorAll('.tab-button');
    const tabContents = document.querySelectorAll('.tab-content');

    if (tabButtons.length > 0) {
        tabButtons[0].classList.add('active');
        const firstTab = document.querySelector(tabButtons[0].dataset.tab);
        if (firstTab) firstTab.classList.add('active');
    }

    tabButtons.forEach(button => {
        button.addEventListener('click', () => {
            const target = document.querySelector(button.dataset.tab);
            tabButtons.forEach(btn => btn.classList.remove('active'));
            tabContents.forEach(content => content.classList.remove('active'));
            button.classList.add('active');
            if (target) target.classList.add('active');
        });
    });

    // ── Stat counter helper ───────────────────────────────────────
    function updateStat(id, value) {
        const el = document.getElementById(id);
        if (el) el.textContent = value;
    }

    // ── Status badge helper ───────────────────────────────────────
    function statusBadge(status) {
        const s = (status || '').toLowerCase();
        const cls = s.includes('complet') ? 'status-completed'
                  : s.includes('cancel')  ? 'status-cancelled'
                  : 'status-pending';
        return `<span class="status-badge ${cls}">${status || '—'}</span>`;
    }

    // ── Generic fetch + populate ──────────────────────────────────
    async function fetchAndPopulate(url, tableBodyId, rowBuilder, filterFn = null, postFn = null) {
        const tableBody = document.querySelector(`${tableBodyId} tbody`);
        if (!tableBody) return;

        tableBody.style.opacity = '0.5';

        try {
            const response = await fetch(url + "?v=" + new Date().getTime());
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);

            let data = await response.json();
            if (filterFn) data = filterFn(data);

            tableBody.innerHTML = '';
            data.forEach(item => {
                tableBody.insertAdjacentHTML('beforeend', rowBuilder(item));
            });

            attachStockUpdateListeners();
            if (postFn) postFn(data);

        } catch (error) {
            console.error(`Error loading data from ${url}:`, error);
            tableBody.innerHTML = '<tr><td colspan="100%" style="text-align:center;opacity:0.6;">Error loading data.</td></tr>';
        } finally {
            tableBody.style.opacity = '1';
        }
    }

    // ── Products ──────────────────────────────────────────────────
    function stockIndicator(stock) {
        if (stock <= 0) return '<span class="stock-indicator stock-empty">● Out of stock</span>';
        if (stock <= 5)  return '<span class="stock-indicator stock-low">● Low stock</span>';
        return '<span class="stock-indicator stock-ok">● In stock</span>';
    }

    const DELIVERY_OPTS = [
        { key: 'collect_in_person', label: 'In-Person' },
        { key: 'market_pickup',     label: 'Market' },
        { key: 'dropoff_box',       label: 'Drop-Off Box' },
        { key: 'producer_delivery', label: 'Delivery' },
    ];

    let _allProducts = [];

    function renderProductRows(products) {
        const tableBody = document.querySelector('#product-table tbody');
        if (!tableBody) return;
        tableBody.innerHTML = '';
        products.forEach(p => tableBody.insertAdjacentHTML('beforeend', productRowBuilder(p)));
        attachStockUpdateListeners();
    }

    function applyProductFilter() {
        const q = (document.getElementById('product-search-filter')?.value || '').toLowerCase().trim();
        const filtered = q ? _allProducts.filter(p => p.name.toLowerCase().includes(q)) : _allProducts;
        renderProductRows(filtered);
    }

    document.getElementById('product-search-filter')?.addEventListener('input', applyProductFilter);

    const productRowBuilder = (p) => {
        const imgSrc = p.image_url || (p.image && p.image.startsWith('http') ? p.image : (p.image ? '/static/' + p.image : ''));
        const dm = p.delivery_methods || [];
        const checksHtml = DELIVERY_OPTS.map(o => `
            <label style="display:flex;align-items:center;gap:5px;font-size:0.75rem;cursor:pointer;white-space:nowrap;margin:0;">
                <input type="checkbox" class="delivery-check" data-product-id="${p.id}" data-method="${o.key}"
                       ${dm.includes(o.key) ? 'checked' : ''} style="accent-color:#1bc467;cursor:pointer;">
                ${o.label}
            </label>
        `).join('');
        return `<tr>
            <td><img src="${imgSrc}" alt="${p.name}" class="product-thumb" onerror="this.style.display='none'"></td>
            <td>${p.name}</td>
            <td>
                <input type="number" class="stock-input" data-id="${p.id}" value="${p.stock}" min="0">
                ${stockIndicator(p.stock)}
            </td>
            <td>
                <div style="display:flex;flex-direction:column;gap:5px;">${checksHtml}</div>
                <div style="display:flex;align-items:center;gap:8px;margin-top:8px;">
                    <button class="save-product-btn refresh-btn" data-product-id="${p.id}"
                            style="margin:0;padding:6px 14px;font-size:0.78rem;border-radius:8px;">
                        <i data-lucide="save"></i> Save
                    </button>
                    <span class="product-save-msg" data-product-id="${p.id}"
                          style="font-size:0.72rem;min-height:14px;"></span>
                </div>
            </td>
            <td>
                <button class="edit-product-btn refresh-btn" data-product-id="${p.id}"
                        style="margin:0;padding:6px 12px;font-size:0.78rem;border-radius:8px;"
                        title="Edit product">
                    <i data-lucide="pencil"></i>
                </button>
            </td>
        </tr>`;
    };

    function attachStockUpdateListeners() {
        document.querySelectorAll('.save-product-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                const pid        = btn.dataset.productId;
                const msgEl      = document.querySelector(`.product-save-msg[data-product-id="${pid}"]`);
                const stockInput = document.querySelector(`.stock-input[data-id="${pid}"]`);
                const methods    = [...document.querySelectorAll(`.delivery-check[data-product-id="${pid}"]:checked`)]
                    .map(c => c.dataset.method);
                const newStock   = stockInput?.value ?? '0';

                btn.disabled = true;
                try {
                    const csrf = document.querySelector('meta[name="csrf-token"]')?.content ?? '';
                    const [stockRes, deliveryRes] = await Promise.all([
                        fetch('/api/products/update-stock', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
                            body: JSON.stringify({ id: pid, stock: newStock }),
                        }),
                        fetch('/api/producer/product-delivery', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
                            body: JSON.stringify({ product_id: pid, delivery_methods: methods }),
                        }),
                    ]);
                    const deliveryData = await deliveryRes.json();
                    const ok = stockRes.ok && deliveryData.status === 'success';
                    if (msgEl) {
                        msgEl.textContent = ok ? '✓ Saved' : '✗ Error';
                        msgEl.style.color  = ok ? '#4cd98a' : '#ff8080';
                        setTimeout(() => { if (msgEl) msgEl.textContent = ''; }, 2500);
                    }
                    if (ok && stockInput) {
                        const indicator = stockInput.nextElementSibling;
                        if (indicator?.classList.contains('stock-indicator')) {
                            indicator.outerHTML = stockIndicator(parseInt(newStock));
                        }
                    }
                } catch {
                    if (msgEl) { msgEl.textContent = '✗ Error'; msgEl.style.color = '#ff8080'; }
                } finally {
                    btn.disabled = false;
                }
            });
        });

        document.querySelectorAll('.edit-product-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const pid = btn.dataset.productId;
                const product = _allProducts.find(p => String(p.id) === String(pid));
                if (product) openEditModal(product);
            });
        });

        lucide.createIcons();
    }

    async function refreshProducts() {
        const tableBody = document.querySelector('#product-table tbody');
        if (tableBody) tableBody.style.opacity = '0.5';
        try {
            const res  = await fetch(productsUrl + "?v=" + new Date().getTime());
            const data = await res.json();
            _allProducts = data.filter(p => p.producer === username);
            updateStat('stat-products', _allProducts.length);
            applyProductFilter();
        } catch {
            if (tableBody) tableBody.innerHTML = '<tr><td colspan="5" style="text-align:center;opacity:0.6;">Error loading products.</td></tr>';
        } finally {
            if (tableBody) tableBody.style.opacity = '1';
        }
    }
    document.getElementById('refresh-products')?.addEventListener('click', refreshProducts);
    refreshProducts();
    setInterval(refreshProducts, 60000);

    // ── Modal ─────────────────────────────────────────────────────
    const modal   = document.getElementById("addProductModal");
    const openBtn = document.getElementById("open-add-product");
    const closeBtn = document.querySelector(".close-modal");
    const form    = document.getElementById("add-product-form");

    function openModal()  { if (modal) { modal.style.display = "flex"; document.body.style.overflow = "hidden"; } }
    function closeModal() {
        if (modal) {
            modal.style.display = "none";
            document.body.style.overflow = "";
            resetPhotoPicker();
        }
    }

    if (openBtn) openBtn.onclick = openModal;
    if (closeBtn) closeBtn.onclick = closeModal;
    window.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });

    // ── Photo picker ──────────────────────────────────────────────
    const libraryResults  = document.getElementById('library-results');
    const libraryPreview  = document.getElementById('library-selected-preview');
    const libraryPreviewImg  = document.getElementById('library-preview-img');
    const libraryPreviewName = document.getElementById('library-preview-name');
    const libraryClearBtn    = document.getElementById('library-clear-btn');
    const libraryImagePath   = document.getElementById('library-image-path');
    const photoRequiredMsg   = document.getElementById('photo-required-msg');

    document.querySelectorAll('.photo-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.photo-tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.photo-picker-panel').forEach(p => p.classList.remove('active'));
            tab.classList.add('active');
            document.getElementById(tab.dataset.panel)?.classList.add('active');
            if (tab.dataset.panel === 'library-panel' && !libraryResults.children.length) {
                loadLibraryImages();
            }
        });
    });

    async function loadLibraryImages() {
        libraryResults.innerHTML = '<div class="stock-searching">Loading…</div>';
        try {
            const res  = await fetch('/api/producer/library-images');
            const data = await res.json();
            libraryResults.innerHTML = '';
            if (!data.images?.length) {
                libraryResults.innerHTML = '<p class="stock-no-results">No library images available.</p>';
                return;
            }
            data.images.forEach(image => {
                const img     = document.createElement('img');
                img.src       = image.url;
                img.alt       = image.name;
                img.className = 'stock-thumb';
                img.title     = image.name;
                img.addEventListener('click', () => selectLibraryImage(image));
                libraryResults.appendChild(img);
            });
        } catch {
            libraryResults.innerHTML = '<p class="stock-no-results">Failed to load images.</p>';
        }
    }

    function selectLibraryImage(image) {
        libraryImagePath.value      = image.path;
        libraryPreviewImg.src       = image.url;
        libraryPreviewImg.alt       = image.name;
        libraryPreviewName.textContent = image.name;
        libraryResults.style.display = 'none';
        libraryPreview.style.display = 'flex';
        if (photoRequiredMsg) photoRequiredMsg.style.display = 'none';
        document.querySelectorAll('.stock-thumb').forEach(t => t.classList.remove('selected'));
    }

    function clearLibraryImage() {
        libraryImagePath.value       = '';
        libraryPreview.style.display = 'none';
        libraryResults.style.display = '';
        document.querySelectorAll('.stock-thumb').forEach(t => t.classList.remove('selected'));
    }

    function resetPhotoPicker() {
        clearLibraryImage();
        libraryResults.innerHTML = '';
        document.querySelectorAll('.photo-tab').forEach((t, i) => t.classList.toggle('active', i === 0));
        document.querySelectorAll('.photo-picker-panel').forEach((p, i) => p.classList.toggle('active', i === 0));
    }

    if (libraryClearBtn) libraryClearBtn.addEventListener('click', clearLibraryImage);

    if (form) {
        form.onsubmit = async (e) => {
            e.preventDefault();
            const formData = new FormData(form);
            const imageFile = formData.get('image');
            const hasUpload  = imageFile && imageFile.size > 0;
            const hasLibrary = !!libraryImagePath.value;

            if (imageFile && imageFile.size > 5 * 1024 * 1024) {
                alert("Error: File is too large. Maximum size is 5MB.");
                return;
            }

            if (!hasUpload && !hasLibrary) {
                if (photoRequiredMsg) photoRequiredMsg.style.display = 'flex';
                return;
            }
            if (photoRequiredMsg) photoRequiredMsg.style.display = 'none';

            const submitBtn = form.querySelector('.submit-btn');
            if (submitBtn) { submitBtn.disabled = true; submitBtn.textContent = 'Creating…'; }

            try {
                const response = await fetch('/api/products/add', { method: 'POST', body: formData });
                const result = await response.json();
                if (response.ok) {
                    closeModal();
                    form.reset();
                    refreshProducts();
                } else {
                    alert("Error: " + result.message);
                }
            } catch (error) {
                console.error("Error creating product:", error);
                alert("An error occurred while creating the product.");
            } finally {
                if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = 'Create Product'; }
            }
        };
    }

    // ── Edit Product Modal ────────────────────────────────────────
    const editModal    = document.getElementById('editProductModal');
    const closeEditBtn = document.querySelector('.close-edit-modal');
    const editForm     = document.getElementById('edit-product-form');

    function openEditModal(p) {
        if (!editModal) return;
        document.getElementById('edit-product-id').value          = p.id;
        document.getElementById('edit-product-name').value        = p.name || '';
        document.getElementById('edit-product-description').value = p.description || '';
        document.getElementById('edit-product-stock').value       = p.stock ?? 0;
        document.getElementById('edit-product-price').value       = p.price != null ? Number(p.price).toFixed(2) : '0.00';

        const catSel = document.getElementById('edit-product-category');
        for (const opt of catSel.options) opt.selected = (opt.value === p.category);

        const imgSrc = p.image_url || (p.image && p.image.startsWith('http') ? p.image : (p.image ? '/static/' + p.image : ''));
        const imgWrap = document.getElementById('edit-current-image-wrap');
        if (imgSrc) {
            document.getElementById('edit-current-image').src = imgSrc;
            imgWrap.style.display = 'block';
        } else {
            imgWrap.style.display = 'none';
        }

        const allergens = p.allergens || [];
        editForm.querySelectorAll('input[name="allergens"]').forEach(cb => {
            cb.checked = allergens.includes(cb.value);
        });

        resetEditPhotoPicker();
        document.getElementById('edit-product-error').textContent = '';

        editModal.style.display = 'flex';
        document.body.style.overflow = 'hidden';
    }

    function closeEditModal() {
        if (!editModal) return;
        editModal.style.display = 'none';
        document.body.style.overflow = '';
        resetEditPhotoPicker();
    }

    if (closeEditBtn) closeEditBtn.onclick = closeEditModal;
    window.addEventListener('click', e => { if (e.target === editModal) closeEditModal(); });

    // Edit photo picker tabs
    document.querySelectorAll('.edit-photo-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.edit-photo-tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('#editProductModal .photo-picker-panel').forEach(p => p.classList.remove('active'));
            tab.classList.add('active');
            document.getElementById(tab.dataset.panel)?.classList.add('active');
            if (tab.dataset.panel === 'edit-library-panel') {
                const res = document.getElementById('edit-library-results');
                if (!res.children.length) loadEditLibraryImages();
            }
        });
    });

    async function loadEditLibraryImages() {
        const res = document.getElementById('edit-library-results');
        res.innerHTML = '<div class="stock-searching">Loading…</div>';
        try {
            const r    = await fetch('/api/producer/library-images');
            const data = await r.json();
            res.innerHTML = '';
            if (!data.images?.length) { res.innerHTML = '<p class="stock-no-results">No library images.</p>'; return; }
            data.images.forEach(image => {
                const img     = document.createElement('img');
                img.src       = image.url;
                img.alt       = image.name;
                img.className = 'stock-thumb';
                img.title     = image.name;
                img.addEventListener('click', () => selectEditLibraryImage(image));
                res.appendChild(img);
            });
        } catch {
            document.getElementById('edit-library-results').innerHTML = '<p class="stock-no-results">Failed to load.</p>';
        }
    }

    function selectEditLibraryImage(image) {
        document.getElementById('edit-library-image-path').value       = image.path;
        document.getElementById('edit-library-preview-img').src        = image.url;
        document.getElementById('edit-library-preview-img').alt        = image.name;
        document.getElementById('edit-library-preview-name').textContent = image.name;
        document.getElementById('edit-library-results').style.display  = 'none';
        document.getElementById('edit-library-selected-preview').style.display = 'flex';
    }

    function clearEditLibraryImage() {
        document.getElementById('edit-library-image-path').value = '';
        document.getElementById('edit-library-selected-preview').style.display = 'none';
        document.getElementById('edit-library-results').style.display = '';
    }

    function resetEditPhotoPicker() {
        clearEditLibraryImage();
        document.getElementById('edit-library-results').innerHTML = '';
        document.querySelectorAll('.edit-photo-tab').forEach((t, i) => t.classList.toggle('active', i === 0));
        document.querySelectorAll('#editProductModal .photo-picker-panel').forEach((p, i) => p.classList.toggle('active', i === 0));
        const fileInput = document.getElementById('edit-product-image');
        if (fileInput) fileInput.value = '';
    }

    document.getElementById('edit-library-clear-btn')?.addEventListener('click', clearEditLibraryImage);

    if (editForm) {
        editForm.onsubmit = async (e) => {
            e.preventDefault();
            const errEl   = document.getElementById('edit-product-error');
            const submitBtn = document.getElementById('edit-submit-btn');
            const formData = new FormData(editForm);
            const imageFile = formData.get('image');
            if (imageFile && imageFile.size > 5 * 1024 * 1024) {
                errEl.textContent = 'File is too large (max 5MB).';
                return;
            }
            submitBtn.disabled = true;
            submitBtn.textContent = 'Saving…';
            errEl.textContent = '';
            try {
                const res  = await fetch('/api/products/edit', { method: 'POST', body: formData });
                if (res.status === 413) {
                    errEl.textContent = 'File is too large — please use an image under 5 MB.';
                    return;
                }
                const data = await res.json();
                if (res.ok) {
                    closeEditModal();
                    refreshProducts();
                } else {
                    errEl.textContent = data.message || 'Something went wrong.';
                }
            } catch {
                errEl.textContent = 'Network error — please try again.';
            } finally {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Save Changes';
            }
        };
    }

    // ── Orders ────────────────────────────────────────────────────
    const orderRowBuilder = (o) => `<tr>
        <td>${o.id}</td>
        <td>${o.customer}</td>
        <td>${o.date}</td>
        <td>${o.total}</td>
        <td>${statusBadge(o.status)}</td>
    </tr>`;

    const refreshOrders = () => fetchAndPopulate(
        ordersUrl, '#order-table', orderRowBuilder,
        null,
        (data) => updateStat('stat-orders', data.length)
    );
    document.getElementById('refresh-orders')?.addEventListener('click', refreshOrders);
    refreshOrders();
    setInterval(refreshOrders, 60000);

    // ── Transactions ──────────────────────────────────────────────
    const transactionRowBuilder = (t) => `<tr>
        <td>${t.id}</td>
        <td>${t.date}</td>
        <td>${t.type}</td>
        <td>${t.amount}</td>
        <td>${statusBadge(t.status)}</td>
    </tr>`;

    const refreshTransactions = () => fetchAndPopulate(
        transactionsUrl, '#transaction-table', transactionRowBuilder,
        null,
        (data) => {
            updateStat('stat-transactions', data.length);
            const revenue = data
                .filter(t => (t.status || '').toLowerCase().includes('complet'))
                .reduce((sum, t) => {
                    const amt = parseFloat(String(t.amount).replace(/[^0-9.]/g, ''));
                    return sum + (isNaN(amt) ? 0 : amt);
                }, 0);
            updateStat('stat-revenue', '€' + revenue.toFixed(2));
        }
    );
    document.getElementById('refresh-transactions')?.addEventListener('click', refreshTransactions);
    refreshTransactions();
    setInterval(refreshTransactions, 60000);
}
