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

    const productRowBuilder = (p) => {
        const dm = p.delivery_methods || [];
        const checksHtml = DELIVERY_OPTS.map(o => `
            <label style="display:flex;align-items:center;gap:5px;font-size:0.75rem;cursor:pointer;white-space:nowrap;margin:0;">
                <input type="checkbox" class="delivery-check" data-product-id="${p.id}" data-method="${o.key}"
                       ${dm.includes(o.key) ? 'checked' : ''} style="accent-color:#1bc467;cursor:pointer;">
                ${o.label}
            </label>
        `).join('');
        return `<tr>
            <td><img src="${p.image && p.image.startsWith('http') ? p.image : '/static/' + (p.image || '')}" alt="${p.name}" class="product-thumb" onerror="this.style.display='none'"></td>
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

        lucide.createIcons();
    }

    const refreshProducts = () => fetchAndPopulate(
        productsUrl, '#product-table', productRowBuilder,
        (data) => data.filter(p => p.producer === username),
        (data) => updateStat('stat-products', data.length)
    );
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
    const stockSearchInput  = document.getElementById('stock-search-input');
    const stockSearchBtn    = document.getElementById('stock-search-btn');
    const stockResults      = document.getElementById('stock-results');
    const stockPreview      = document.getElementById('stock-selected-preview');
    const stockPreviewImg   = document.getElementById('stock-preview-img');
    const stockPreviewAuthor= document.getElementById('stock-preview-author');
    const stockClearBtn     = document.getElementById('stock-clear-btn');
    const stockPhotoUrl     = document.getElementById('stock-photo-url');
    const stockPhotoDl      = document.getElementById('stock-photo-dl');
    const stockPhotoId      = document.getElementById('stock-photo-id');
    const photoRequiredMsg  = document.getElementById('photo-required-msg');

    document.querySelectorAll('.photo-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.photo-tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.photo-picker-panel').forEach(p => p.classList.remove('active'));
            tab.classList.add('active');
            document.getElementById(tab.dataset.panel)?.classList.add('active');
            if (tab.dataset.panel === 'stock-panel' && !stockResults.children.length) {
                const name = document.getElementById('product-name')?.value.trim();
                if (name) { stockSearchInput.value = name; runStockSearch(name); }
            }
        });
    });

    async function runStockSearch(q) {
        if (!q) return;
        stockResults.innerHTML = '<div class="stock-searching">Searching…</div>';
        try {
            const res  = await fetch(`/api/unsplash/search?q=${encodeURIComponent(q)}`);
            const data = await res.json();
            stockResults.innerHTML = '';
            if (!data.results?.length) {
                stockResults.innerHTML = '<p class="stock-no-results">No results found.</p>';
                return;
            }
            data.results.forEach(photo => {
                const img = document.createElement('img');
                img.src       = photo.thumb;
                img.alt       = photo.alt;
                img.className = 'stock-thumb';
                img.title     = `Photo by ${photo.author} on Unsplash`;
                img.addEventListener('click', () => selectStockPhoto(photo));
                stockResults.appendChild(img);
            });
        } catch {
            stockResults.innerHTML = '<p class="stock-no-results">Search failed. Please try again.</p>';
        }
    }

    function selectStockPhoto(photo) {
        stockPhotoUrl.value = photo.thumb;
        stockPhotoDl.value  = photo.download_location;
        stockPhotoId.value  = photo.id;

        stockPreviewImg.src       = photo.thumb;
        stockPreviewImg.alt       = photo.alt;
        stockPreviewAuthor.innerHTML =
            `Photo by <a href="${photo.author_url}?utm_source=irish_grown&utm_medium=referral" target="_blank" rel="noopener">${photo.author}</a> on <a href="https://unsplash.com?utm_source=irish_grown&utm_medium=referral" target="_blank" rel="noopener">Unsplash</a>`;

        stockResults.style.display  = 'none';
        stockPreview.style.display  = 'flex';
        if (photoRequiredMsg) photoRequiredMsg.style.display = 'none';
        document.querySelectorAll('.stock-thumb').forEach(t => t.classList.remove('selected'));
    }

    function clearStockPhoto() {
        stockPhotoUrl.value = '';
        stockPhotoDl.value  = '';
        stockPhotoId.value  = '';
        stockPreview.style.display  = 'none';
        stockResults.style.display  = '';
        document.querySelectorAll('.stock-thumb').forEach(t => t.classList.remove('selected'));
    }

    function resetPhotoPicker() {
        clearStockPhoto();
        stockSearchInput.value = '';
        stockResults.innerHTML = '';
        document.querySelectorAll('.photo-tab').forEach((t, i) => t.classList.toggle('active', i === 0));
        document.querySelectorAll('.photo-picker-panel').forEach((p, i) => p.classList.toggle('active', i === 0));
    }

    if (stockSearchBtn) stockSearchBtn.addEventListener('click', () => runStockSearch(stockSearchInput.value.trim()));
    if (stockSearchInput) stockSearchInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); runStockSearch(stockSearchInput.value.trim()); } });
    if (stockClearBtn)   stockClearBtn.addEventListener('click', clearStockPhoto);

    if (form) {
        form.onsubmit = async (e) => {
            e.preventDefault();
            const formData = new FormData(form);
            const imageFile = formData.get('image');
            const hasUpload = imageFile && imageFile.size > 0;
            const hasStock  = !!stockPhotoUrl.value;

            if (imageFile && imageFile.size > 5 * 1024 * 1024) {
                alert("Error: File is too large. Maximum size is 5MB.");
                return;
            }

            if (!hasUpload && !hasStock) {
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
