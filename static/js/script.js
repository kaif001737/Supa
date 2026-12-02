/* ==========================================================================
   VELORA Official Store — Interactive Storefront & Admin Scripts
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
    const cartDrawer = document.getElementById("cartDrawer");
    const cartBackdrop = document.getElementById("cartBackdrop");
    const openCartBtn = document.getElementById("openCartDrawer");
    const closeCartBtn = document.getElementById("closeCartDrawer");
    const headerCartBadge = document.getElementById("headerCartBadge");
    const drawerItemCountText = document.getElementById("drawerItemCountText");
    const drawerItemsEl = document.getElementById("drawerItems");
    const drawerSubtotalEl = document.getElementById("drawerSubtotal");
    const drawerShippingMsg = document.getElementById("drawerShippingMsg");
    const drawerShippingProgress = document.getElementById("drawerShippingProgress");
    const drawerCheckoutBtn = document.getElementById("drawerCheckoutBtn");
    const toastContainer = document.getElementById("toastContainer");

    // ----------------------------------------------------------------------
    // Toast Helper
    // ----------------------------------------------------------------------
    function showToast(message) {
        if (!toastContainer || !message) return;
        const toast = document.createElement("div");
        toast.className = "toast";
        toast.textContent = message;
        toastContainer.appendChild(toast);
        setTimeout(() => {
            toast.remove();
        }, 3000);
    }

    // ----------------------------------------------------------------------
    // Cart Drawer & AJAX Cart API
    // ----------------------------------------------------------------------
    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text || "";
        return div.innerHTML;
    }

    function renderCartSummary(data) {
        if (!data || !data.ok) return;

        if (headerCartBadge) {
            headerCartBadge.textContent = data.item_count ?? 0;
        }
        if (drawerItemCountText) {
            const count = data.item_count ?? 0;
            drawerItemCountText.textContent = `${count} item${count === 1 ? "" : "s"} in your bag`;
        }
        if (drawerSubtotalEl) {
            drawerSubtotalEl.textContent = data.subtotal_formatted || "₹0";
        }
        if (drawerShippingProgress) {
            drawerShippingProgress.style.width = `${data.shipping_progress || 0}%`;
        }
        if (drawerShippingMsg) {
            if (data.item_count === 0) {
                drawerShippingMsg.textContent = "Free express shipping on orders over ₹2,999";
            } else if (data.free_shipping_remaining > 0) {
                drawerShippingMsg.innerHTML = `Add <strong>${escapeHtml(data.free_shipping_remaining_formatted)}</strong> more for Free Express Shipping`;
            } else {
                drawerShippingMsg.innerHTML = "<strong>Unlocked:</strong> Free Express Shipping!";
            }
        }
        if (drawerCheckoutBtn) {
            drawerCheckoutBtn.style.pointerEvents = data.item_count > 0 ? "auto" : "none";
            drawerCheckoutBtn.style.opacity = data.item_count > 0 ? "1" : "0.55";
        }

        if (!drawerItemsEl) return;
        const items = data.items || [];
        if (items.length === 0) {
            drawerItemsEl.innerHTML = `<div class="drawer-empty"><p>Your bag is currently empty.</p></div>`;
            return;
        }

        drawerItemsEl.innerHTML = items
            .map(
                (item) => `
                <div class="drawer-item" data-product-id="${item.product_id}">
                    <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.product_name)}">
                    <div class="drawer-item-info">
                        <h4>${escapeHtml(item.product_name)}</h4>
                        <div class="drawer-item-price">${escapeHtml(item.unit_price_formatted)} &middot; Line: <strong>${escapeHtml(item.line_total_formatted)}</strong></div>
                        <div class="drawer-item-controls">
                            <div class="inline-qty-form">
                                <button type="button" class="qty-btn js-drawer-qty" data-product-id="${item.product_id}" data-qty="${item.quantity - 1}" aria-label="Decrease quantity">&minus;</button>
                                <span class="qty-display">${item.quantity}</span>
                                <button type="button" class="qty-btn js-drawer-qty" data-product-id="${item.product_id}" data-qty="${item.quantity + 1}" aria-label="Increase quantity">+</button>
                            </div>
                            <button type="button" class="text-danger-btn js-drawer-remove" data-product-id="${item.product_id}">Remove</button>
                        </div>
                    </div>
                </div>
            `
            )
            .join("");
    }

    async function fetchCart() {
        try {
            const res = await fetch("/api/cart", { headers: { Accept: "application/json" } });
            if (!res.ok) return;
            const data = await res.json();
            renderCartSummary(data);
        } catch (err) {
            console.error("Cart fetch failed:", err);
        }
    }

    function openCartDrawer() {
        if (!cartDrawer || !cartBackdrop) return;
        cartBackdrop.hidden = false;
        cartDrawer.classList.add("is-open");
        cartDrawer.setAttribute("aria-hidden", "false");
        fetchCart();
    }

    function closeCartDrawer() {
        if (!cartDrawer || !cartBackdrop) return;
        cartDrawer.classList.remove("is-open");
        cartDrawer.setAttribute("aria-hidden", "true");
        cartBackdrop.hidden = true;
    }

    openCartBtn?.addEventListener("click", openCartDrawer);
    closeCartBtn?.addEventListener("click", closeCartDrawer);
    cartBackdrop?.addEventListener("click", closeCartDrawer);

    async function postCartJson(url, payload) {
        const res = await fetch(url, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Accept: "application/json",
            },
            body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (res.ok && data.ok) {
            renderCartSummary(data);
        }
        return data;
    }

    // Add to Cart buttons
    document.addEventListener("click", async (event) => {
        const addBtn = event.target.closest(".js-add-to-cart");
        if (addBtn) {
            const productId = Number(addBtn.dataset.productId);
            if (!productId) return;
            const qtySourceId = addBtn.dataset.qtySource;
            const qtyInput = qtySourceId ? document.getElementById(qtySourceId) : null;
            const quantity = qtyInput ? Math.max(1, Number(qtyInput.value) || 1) : 1;

            const originalText = addBtn.textContent;
            addBtn.disabled = true;
            addBtn.textContent = "Adding...";
            try {
                const data = await postCartJson("/api/cart/add", {
                    product_id: productId,
                    quantity,
                });
                if (data.ok) {
                    showToast(data.message || "Added to your bag.");
                    openCartDrawer();
                } else {
                    showToast(data.error || "Unable to add item.");
                }
            } catch (err) {
                showToast("Network error while adding to bag.");
            } finally {
                addBtn.disabled = false;
                addBtn.textContent = originalText;
            }
            return;
        }

        const buyNowBtn = event.target.closest(".js-buy-now");
        if (buyNowBtn) {
            const productId = Number(buyNowBtn.dataset.productId);
            if (!productId) return;
            const qtySourceId = buyNowBtn.dataset.qtySource;
            const qtyInput = qtySourceId ? document.getElementById(qtySourceId) : null;
            const quantity = qtyInput ? Math.max(1, Number(qtyInput.value) || 1) : 1;

            buyNowBtn.disabled = true;
            try {
                const data = await postCartJson("/api/cart/add", {
                    product_id: productId,
                    quantity,
                });
                if (data.ok) {
                    window.location.href = "/checkout";
                }
            } finally {
                buyNowBtn.disabled = false;
            }
            return;
        }

        const drawerQtyBtn = event.target.closest(".js-drawer-qty");
        if (drawerQtyBtn) {
            const productId = Number(drawerQtyBtn.dataset.productId);
            const quantity = Number(drawerQtyBtn.dataset.qty);
            await postCartJson("/api/cart/update", { product_id: productId, quantity });
            return;
        }

        const drawerRemoveBtn = event.target.closest(".js-drawer-remove");
        if (drawerRemoveBtn) {
            const productId = Number(drawerRemoveBtn.dataset.productId);
            const data = await postCartJson("/api/cart/remove", { product_id: productId });
            if (data.ok) showToast("Item removed from bag.");
        }
    });

    // ----------------------------------------------------------------------
    // Mobile Menu Toggle
    // ----------------------------------------------------------------------
    const mobileMenuBtn = document.getElementById("mobileMenuBtn");
    const mobileNav = document.getElementById("mobileNav");
    mobileMenuBtn?.addEventListener("click", () => {
        if (!mobileNav) return;
        const isHidden = mobileNav.hidden;
        mobileNav.hidden = !isHidden;
        mobileMenuBtn.setAttribute("aria-expanded", String(isHidden));
    });

    // ----------------------------------------------------------------------
    // Product Detail Page Quantity Stepper
    // ----------------------------------------------------------------------
    const pdpQty = document.getElementById("pdpQty");
    document.getElementById("pdpQtyDec")?.addEventListener("click", () => {
        if (!pdpQty) return;
        pdpQty.value = String(Math.max(1, (Number(pdpQty.value) || 1) - 1));
    });
    document.getElementById("pdpQtyInc")?.addEventListener("click", () => {
        if (!pdpQty) return;
        pdpQty.value = String(Math.min(99, (Number(pdpQty.value) || 1) + 1));
    });

    // ----------------------------------------------------------------------
    // Storefront Filter, Sort, Quick View & Wishlist
    // ----------------------------------------------------------------------
    const productGrid = document.getElementById("productGrid");
    const catalogSearchInput = document.getElementById("catalogSearchInput");
    const catalogSortSelect = document.getElementById("catalogSortSelect");
    const visibleProductCount = document.getElementById("visibleProductCount");
    const clientEmptyFilter = document.getElementById("clientEmptyFilter");
    const resetClientFilterBtn = document.getElementById("resetClientFilterBtn");

    function filterAndSortCatalog() {
        if (!productGrid) return;
        const cards = Array.from(productGrid.querySelectorAll(".product-card"));
        const query = (catalogSearchInput?.value || "").trim().toLowerCase();
        const sortMode = catalogSortSelect?.value || "newest";

        cards.sort((a, b) => {
            if (sortMode === "price_asc") {
                return Number(a.dataset.price || 0) - Number(b.dataset.price || 0);
            }
            if (sortMode === "price_desc") {
                return Number(b.dataset.price || 0) - Number(a.dataset.price || 0);
            }
            if (sortMode === "name_asc") {
                return (a.dataset.name || "").localeCompare(b.dataset.name || "");
            }
            return (b.dataset.created || "").localeCompare(a.dataset.created || "");
        });

        let visibleCount = 0;
        cards.forEach((card) => {
            productGrid.appendChild(card);
            const hay = `${card.dataset.name || ""} ${card.dataset.desc || ""}`;
            const matches = !query || hay.includes(query);
            card.style.display = matches ? "" : "none";
            if (matches) visibleCount += 1;
        });

        if (visibleProductCount) {
            visibleProductCount.textContent = String(visibleCount);
        }
        if (clientEmptyFilter) {
            clientEmptyFilter.hidden = visibleCount > 0;
        }
    }

    catalogSearchInput?.addEventListener("input", filterAndSortCatalog);
    catalogSortSelect?.addEventListener("change", filterAndSortCatalog);
    resetClientFilterBtn?.addEventListener("click", () => {
        if (catalogSearchInput) catalogSearchInput.value = "";
        filterAndSortCatalog();
    });

    // Wishlist persistence
    const WISHLIST_KEY = "velora_wishlist";
    function getWishlist() {
        try {
            return new Set(JSON.parse(localStorage.getItem(WISHLIST_KEY) || "[]"));
        } catch {
            return new Set();
        }
    }
    function saveWishlist(set) {
        localStorage.setItem(WISHLIST_KEY, JSON.stringify(Array.from(set)));
    }
    const wishlist = getWishlist();
    document.querySelectorAll(".js-wishlist-btn").forEach((btn) => {
        const pid = btn.dataset.productId;
        if (wishlist.has(pid)) btn.classList.add("is-liked");
        btn.addEventListener("click", () => {
            if (wishlist.has(pid)) {
                wishlist.delete(pid);
                btn.classList.remove("is-liked");
                showToast("Removed from wishlist.");
            } else {
                wishlist.add(pid);
                btn.classList.add("is-liked");
                showToast("Saved to wishlist.");
            }
            saveWishlist(wishlist);
        });
    });

    // Quick View Modal
    const qvModal = document.getElementById("quickViewModal");
    const closeQuickView = document.getElementById("closeQuickView");
    document.querySelectorAll(".js-quick-view").forEach((btn) => {
        btn.addEventListener("click", () => {
            if (!qvModal) return;
            document.getElementById("qvImage").src = btn.dataset.productImage || "";
            document.getElementById("qvTitle").textContent = btn.dataset.productName || "";
            document.getElementById("qvPrice").textContent = btn.dataset.productPrice || "";
            document.getElementById("qvDesc").textContent = btn.dataset.productDesc || "";
            document.getElementById("qvDetailsLink").href = btn.dataset.productUrl || "#";
            document.getElementById("qvAddBtn").dataset.productId = btn.dataset.productId || "";
            qvModal.hidden = false;
            qvModal.setAttribute("aria-hidden", "false");
        });
    });
    function hideQuickView() {
        if (!qvModal) return;
        qvModal.hidden = true;
        qvModal.setAttribute("aria-hidden", "true");
    }
    closeQuickView?.addEventListener("click", hideQuickView);
    qvModal?.addEventListener("click", (e) => {
        if (e.target === qvModal) hideQuickView();
    });

    // ----------------------------------------------------------------------
    // Admin Upload Preview & Edit Modal
    // ----------------------------------------------------------------------
    const uploadDropzone = document.getElementById("uploadDropzone");
    const uploadImageInput = document.getElementById("uploadImageInput");
    const uploadPreviewImg = document.getElementById("uploadPreviewImg");
    const dropzonePlaceholder = document.getElementById("dropzonePlaceholder");

    function showPreviewFile(file) {
        if (!file || !uploadPreviewImg || !dropzonePlaceholder) return;
        const reader = new FileReader();
        reader.onload = (e) => {
            uploadPreviewImg.src = e.target.result;
            uploadPreviewImg.hidden = false;
            dropzonePlaceholder.hidden = true;
        };
        reader.readAsDataURL(file);
    }

    uploadImageInput?.addEventListener("change", () => {
        if (uploadImageInput.files && uploadImageInput.files[0]) {
            showPreviewFile(uploadImageInput.files[0]);
        }
    });

    if (uploadDropzone) {
        ["dragenter", "dragover"].forEach((evt) => {
            uploadDropzone.addEventListener(evt, (e) => {
                e.preventDefault();
                uploadDropzone.classList.add("is-dragover");
            });
        });
        ["dragleave", "drop"].forEach((evt) => {
            uploadDropzone.addEventListener(evt, (e) => {
                e.preventDefault();
                uploadDropzone.classList.remove("is-dragover");
            });
        });
    }

    // Admin Inventory Filter
    const adminInventoryFilter = document.getElementById("adminInventoryFilter");
    const adminInventoryList = document.getElementById("adminInventoryList");
    adminInventoryFilter?.addEventListener("input", () => {
        if (!adminInventoryList) return;
        const q = adminInventoryFilter.value.trim().toLowerCase();
        adminInventoryList.querySelectorAll(".inventory-row").forEach((row) => {
            const hay = row.dataset.search || "";
            row.style.display = !q || hay.includes(q) ? "" : "none";
        });
    });

    // Admin Edit Modal
    const editModal = document.getElementById("editProductModal");
    const editForm = document.getElementById("editProductForm");
    const closeEditModal = document.getElementById("closeEditModal");
    const cancelEditModal = document.getElementById("cancelEditModal");

    document.querySelectorAll(".js-edit-product").forEach((btn) => {
        btn.addEventListener("click", () => {
            if (!editModal || !editForm) return;
            editForm.action = btn.dataset.editUrl || "";
            document.getElementById("editProductName").value = btn.dataset.productName || "";
            document.getElementById("editProductDesc").value = btn.dataset.productDesc || "";
            document.getElementById("editProductPrice").value = btn.dataset.productPrice || "";
            document.getElementById("editProductImage").value = "";
            editModal.hidden = false;
            editModal.setAttribute("aria-hidden", "false");
        });
    });

    function hideEditModal() {
        if (!editModal) return;
        editModal.hidden = true;
        editModal.setAttribute("aria-hidden", "true");
    }
    closeEditModal?.addEventListener("click", hideEditModal);
    cancelEditModal?.addEventListener("click", hideEditModal);
    editModal?.addEventListener("click", (e) => {
        if (e.target === editModal) hideEditModal();
    });

    // Newsletter Demo Form
    document.getElementById("newsletterForm")?.addEventListener("submit", (e) => {
        e.preventDefault();
        showToast("Subscribed! Use code WELCOME10 for 10% off.");
        e.target.reset();
    });

    // Escape key closes open overlays
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            closeCartDrawer();
            hideQuickView();
            hideEditModal();
        }
    });
});
