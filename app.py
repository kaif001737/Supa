import os
import uuid
from datetime import datetime, timezone

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from supabase import create_client

# Integrated application configuration (previously in .env)
SUPABASE_URL = os.environ.get(
    "SUPABASE_URL", "https://skkwxpprnvdwbgsoqbgu.supabase.co"
)
SUPABASE_KEY = os.environ.get(
    "SUPABASE_KEY", "sb_publishable_-sNqGSbAkhx_dDCd9CeXmw_iz6ea1be"
)
BUCKET = os.environ.get("SUPABASE_BUCKET", "product-images")
FLASK_SECRET_KEY = os.environ.get(
    "FLASK_SECRET_KEY",
    "9f4c2e8a7b1d6f0e3a5c8b2d4e7f1a9c6b3d8e0f2a4c7b5d9e1f3a6c8b0d2e4f",
)

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
FREE_SHIPPING_THRESHOLD = 2999.0
STANDARD_SHIPPING_FEE = 199.0
PROMO_CODES = {
    "WELCOME10": {"rate": 0.10, "label": "10% off welcome discount"},
}

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload limit

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


# ---------------------------------------------------------------------------
# Template Filters & Context Processors
# ---------------------------------------------------------------------------


@app.template_filter("inr")
def format_inr(value):
    """Format a numeric price cleanly in Indian Rupees."""
    if value is None or value == "":
        return "N/A"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if num.is_integer():
        return f"₹{num:,.0f}"
    return f"₹{num:,.2f}"


@app.context_processor
def inject_globals():
    """Inject shared storefront variables into every template."""
    cart = get_cart_dict()
    cart_count = sum(cart.values())
    return {
        "cart_count": cart_count,
        "store_name": "VELORA",
        "current_year": datetime.now(timezone.utc).year,
        "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
    }


# ---------------------------------------------------------------------------
# Data & Cart Helpers
# ---------------------------------------------------------------------------


def _allowed_image(filename: str) -> str | None:
    """Return normalized extension if filename is an allowed image, else None."""
    if not filename or "." not in filename:
        return None
    ext = filename.rsplit(".", 1)[-1].lower()
    return ext if ext in ALLOWED_IMAGE_EXTENSIONS else None


def _parse_price(raw_price: str | None) -> tuple[float | None, str | None]:
    """Parse optional non-negative price string. Returns (price, error_message)."""
    if raw_price is None or str(raw_price).strip() == "":
        return None, None
    try:
        value = float(raw_price)
    except (TypeError, ValueError):
        return None, "Please enter a valid numeric price."
    if value < 0:
        return None, "Price cannot be negative."
    return round(value, 2), None


def fetch_products(search_query: str | None = None, sort_by: str = "newest") -> list[dict]:
    """Fetch products from Supabase with optional search filtering and sorting."""
    try:
        response = (
            supabase.table("products")
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )
        products = response.data or []
    except Exception as exc:
        print("FETCH PRODUCTS ERROR:", exc)
        flash("Unable to load catalog from database right now.", "danger")
        return []

    if search_query:
        q = search_query.strip().lower()
        if q:
            products = [
                item
                for item in products
                if q in (item.get("product_name") or "").lower()
                or q in (item.get("description") or "").lower()
            ]

    if sort_by == "price_asc":
        products.sort(
            key=lambda p: (p.get("price") is None, float(p.get("price") or 0))
        )
    elif sort_by == "price_desc":
        products.sort(
            key=lambda p: (p.get("price") is None, -float(p.get("price") or 0))
        )
    elif sort_by == "name_asc":
        products.sort(key=lambda p: (p.get("product_name") or "").lower())

    return products


def fetch_product_by_id(product_id: int) -> dict | None:
    """Fetch a single product by ID from Supabase, returning None if missing."""
    try:
        response = (
            supabase.table("products")
            .select("*")
            .eq("id", product_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None
    except Exception as exc:
        print("FETCH PRODUCT ERROR:", exc)
        return None


def get_cart_dict() -> dict[str, int]:
    """Return normalized {product_id_str: qty} mapping from Flask session."""
    raw = session.get("cart", {})
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, int] = {}
    for k, v in raw.items():
        try:
            pid = str(int(k))
            qty = int(v)
            if qty > 0:
                cleaned[pid] = min(qty, 99)
        except (TypeError, ValueError):
            continue
    return cleaned


def save_cart_dict(cart: dict[str, int]) -> None:
    """Persist cart dictionary into Flask session."""
    session["cart"] = {str(k): int(v) for k, v in cart.items() if int(v) > 0}
    session.modified = True


def build_cart_summary(promo_code: str | None = None) -> dict:
    """Resolve session cart IDs against Supabase and calculate order totals."""
    cart = get_cart_dict()
    normalized_code = (promo_code or "").strip().upper()
    active_promo = normalized_code if normalized_code in PROMO_CODES else ""

    if not cart:
        return {
            "items": [],
            "item_count": 0,
            "subtotal": 0.0,
            "subtotal_formatted": format_inr(0),
            "discount": 0.0,
            "discount_formatted": format_inr(0),
            "shipping": 0.0,
            "shipping_formatted": "Free",
            "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
            "free_shipping_remaining": FREE_SHIPPING_THRESHOLD,
            "free_shipping_remaining_formatted": format_inr(FREE_SHIPPING_THRESHOLD),
            "shipping_progress": 0,
            "total": 0.0,
            "total_formatted": format_inr(0),
            "promo_code": active_promo,
        }

    product_ids = [int(pid) for pid in cart.keys()]
    products_by_id: dict[int, dict] = {}
    try:
        response = (
            supabase.table("products")
            .select("*")
            .in_("id", product_ids)
            .execute()
        )
        for row in response.data or []:
            products_by_id[int(row["id"])] = row
    except Exception as exc:
        print("CART FETCH ERROR:", exc)

    items = []
    pruned_cart: dict[str, int] = {}
    subtotal = 0.0
    item_count = 0

    for pid_str, qty in cart.items():
        pid = int(pid_str)
        product = products_by_id.get(pid)
        if not product:
            continue
        pruned_cart[pid_str] = qty
        unit_price = float(product.get("price") or 0.0)
        line_total = round(unit_price * qty, 2)
        subtotal += line_total
        item_count += qty
        items.append(
            {
                "product": product,
                "product_id": pid,
                "product_name": product.get("product_name") or "Product",
                "image_url": product.get("image_url") or "",
                "unit_price": unit_price,
                "unit_price_formatted": format_inr(unit_price),
                "quantity": qty,
                "line_total": line_total,
                "line_total_formatted": format_inr(line_total),
            }
        )

    if pruned_cart != cart:
        save_cart_dict(pruned_cart)

    subtotal = round(subtotal, 2)
    discount = 0.0
    if active_promo and subtotal > 0:
        discount = round(subtotal * PROMO_CODES[active_promo]["rate"], 2)

    discounted_subtotal = max(0.0, round(subtotal - discount, 2))
    if item_count == 0 or discounted_subtotal >= FREE_SHIPPING_THRESHOLD:
        shipping = 0.0
    else:
        shipping = STANDARD_SHIPPING_FEE

    free_shipping_remaining = max(
        0.0, round(FREE_SHIPPING_THRESHOLD - discounted_subtotal, 2)
    )
    shipping_progress = (
        100
        if discounted_subtotal >= FREE_SHIPPING_THRESHOLD
        else int(min(100, round((discounted_subtotal / FREE_SHIPPING_THRESHOLD) * 100)))
    )
    total = round(discounted_subtotal + shipping, 2)

    return {
        "items": items,
        "item_count": item_count,
        "subtotal": subtotal,
        "subtotal_formatted": format_inr(subtotal),
        "discount": discount,
        "discount_formatted": format_inr(discount),
        "shipping": shipping,
        "shipping_formatted": "Free" if shipping == 0 else format_inr(shipping),
        "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
        "free_shipping_remaining": free_shipping_remaining,
        "free_shipping_remaining_formatted": format_inr(free_shipping_remaining),
        "shipping_progress": shipping_progress,
        "total": total,
        "total_formatted": format_inr(total),
        "promo_code": active_promo,
    }


def _cart_api_payload(summary: dict, message: str | None = None) -> dict:
    """Create a clean JSON-serializable cart summary response."""
    payload = {
        "ok": True,
        "item_count": summary["item_count"],
        "subtotal": summary["subtotal"],
        "subtotal_formatted": summary["subtotal_formatted"],
        "discount": summary["discount"],
        "discount_formatted": summary["discount_formatted"],
        "shipping": summary["shipping"],
        "shipping_formatted": summary["shipping_formatted"],
        "free_shipping_remaining": summary["free_shipping_remaining"],
        "free_shipping_remaining_formatted": summary[
            "free_shipping_remaining_formatted"
        ],
        "shipping_progress": summary["shipping_progress"],
        "total": summary["total"],
        "total_formatted": summary["total_formatted"],
        "promo_code": summary["promo_code"],
        "items": [
            {
                "product_id": item["product_id"],
                "product_name": item["product_name"],
                "image_url": item["image_url"],
                "unit_price": item["unit_price"],
                "unit_price_formatted": item["unit_price_formatted"],
                "quantity": item["quantity"],
                "line_total": item["line_total"],
                "line_total_formatted": item["line_total_formatted"],
            }
            for item in summary["items"]
        ],
    }
    if message:
        payload["message"] = message
    return payload


# ---------------------------------------------------------------------------
# Storefront Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    search_query = request.args.get("q", "").strip()
    sort_by = request.args.get("sort", "newest").strip() or "newest"
    if sort_by not in {"newest", "price_asc", "price_desc", "name_asc"}:
        sort_by = "newest"

    products = fetch_products(search_query=search_query, sort_by=sort_by)
    all_products = products if not search_query else fetch_products()
    featured_product = all_products[0] if all_products else None

    return render_template(
        "index.html",
        products=products,
        featured_product=featured_product,
        search_query=search_query,
        sort_by=sort_by,
        total_products=len(all_products),
    )


@app.route("/user")
def user():
    """Redirect legacy /user storefront route to official homepage."""
    return redirect(url_for("index"))


@app.route("/product/<int:product_id>")
def product_detail(product_id: int):
    product = fetch_product_by_id(product_id)
    if not product:
        flash("That product could not be found or has been removed.", "warning")
        return redirect(url_for("index"))

    all_products = fetch_products()
    related_products = [p for p in all_products if p.get("id") != product_id][:4]
    return render_template(
        "product.html",
        product=product,
        related_products=related_products,
    )


# ---------------------------------------------------------------------------
# Cart & Checkout Routes
# ---------------------------------------------------------------------------


@app.route("/cart")
def cart_page():
    cart_summary = build_cart_summary(session.get("promo_code"))
    return render_template("cart.html", cart=cart_summary)


@app.route("/cart/promo", methods=["POST"])
def apply_promo():
    action = request.form.get("action", "apply")
    if action == "clear":
        session.pop("promo_code", None)
        flash("Promo code removed.", "info")
        return redirect(url_for("cart_page"))

    code = request.form.get("promo_code", "").strip().upper()
    if code in PROMO_CODES:
        session["promo_code"] = code
        flash(f"Promo code {code} applied ({PROMO_CODES[code]['label']}).", "success")
    else:
        flash("Invalid promo code. Try WELCOME10 for 10% off.", "warning")
    return redirect(url_for("cart_page"))


@app.route("/api/cart", methods=["GET"])
def api_get_cart():
    summary = build_cart_summary(session.get("promo_code"))
    return jsonify(_cart_api_payload(summary))


@app.route("/api/cart/add", methods=["POST"])
def api_add_to_cart():
    is_json = request.is_json
    data = request.get_json(silent=True) if is_json else request.form

    try:
        product_id = int(data.get("product_id"))
    except (TypeError, ValueError):
        if is_json:
            return jsonify({"ok": False, "error": "Invalid product ID."}), 400
        flash("Invalid product selected.", "danger")
        return redirect(url_for("index"))

    try:
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1
    quantity = max(1, min(quantity, 99))

    product = fetch_product_by_id(product_id)
    if not product:
        if is_json:
            return jsonify({"ok": False, "error": "Product not found."}), 404
        flash("Product could not be found.", "warning")
        return redirect(url_for("index"))

    cart = get_cart_dict()
    pid_key = str(product_id)
    cart[pid_key] = min(99, cart.get(pid_key, 0) + quantity)
    save_cart_dict(cart)

    summary = build_cart_summary(session.get("promo_code"))
    message = f"Added {product.get('product_name', 'item')} to your bag."
    if is_json:
        return jsonify(_cart_api_payload(summary, message=message))

    flash(message, "success")
    return redirect(request.referrer or url_for("cart_page"))


@app.route("/api/cart/update", methods=["POST"])
def api_update_cart():
    is_json = request.is_json
    data = request.get_json(silent=True) if is_json else request.form

    try:
        product_id = int(data.get("product_id"))
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        if is_json:
            return jsonify({"ok": False, "error": "Invalid cart parameters."}), 400
        flash("Invalid cart update request.", "danger")
        return redirect(url_for("cart_page"))

    cart = get_cart_dict()
    pid_key = str(product_id)
    if quantity <= 0:
        cart.pop(pid_key, None)
    else:
        cart[pid_key] = min(99, quantity)
    save_cart_dict(cart)

    summary = build_cart_summary(session.get("promo_code"))
    if is_json:
        return jsonify(_cart_api_payload(summary, message="Cart updated."))
    return redirect(url_for("cart_page"))


@app.route("/api/cart/remove", methods=["POST"])
def api_remove_from_cart():
    is_json = request.is_json
    data = request.get_json(silent=True) if is_json else request.form

    try:
        product_id = int(data.get("product_id"))
    except (TypeError, ValueError):
        if is_json:
            return jsonify({"ok": False, "error": "Invalid product ID."}), 400
        return redirect(url_for("cart_page"))

    cart = get_cart_dict()
    cart.pop(str(product_id), None)
    save_cart_dict(cart)

    summary = build_cart_summary(session.get("promo_code"))
    if is_json:
        return jsonify(_cart_api_payload(summary, message="Item removed from bag."))
    flash("Item removed from your bag.", "info")
    return redirect(url_for("cart_page"))


@app.route("/api/cart/clear", methods=["POST"])
def api_clear_cart():
    session.pop("cart", None)
    session.pop("promo_code", None)
    session.modified = True
    summary = build_cart_summary(None)
    if request.is_json:
        return jsonify(_cart_api_payload(summary, message="Bag cleared."))
    flash("Your shopping bag has been cleared.", "info")
    return redirect(url_for("cart_page"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart_summary = build_cart_summary(session.get("promo_code"))
    if cart_summary["item_count"] == 0:
        flash("Your shopping bag is empty. Add items before checking out.", "warning")
        return redirect(url_for("cart_page"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "").strip()
        pincode = request.form.get("pincode", "").strip()
        payment_method = request.form.get("payment_method", "UPI").strip()

        required_fields = {
            "Full Name": full_name,
            "Email Address": email,
            "Phone Number": phone,
            "Street Address": address,
            "City": city,
            "State": state,
            "PIN Code": pincode,
        }
        missing = [label for label, val in required_fields.items() if not val]
        if missing:
            flash(f"Please complete: {', '.join(missing)}.", "danger")
            return render_template(
                "checkout.html", cart=cart_summary, form_data=request.form
            )

        order_ref = f"VLR-{uuid.uuid4().hex[:6].upper()}"
        session["last_order"] = {
            "order_ref": order_ref,
            "placed_at": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
            "customer": {
                "full_name": full_name,
                "email": email,
                "phone": phone,
                "address": address,
                "city": city,
                "state": state,
                "pincode": pincode,
            },
            "payment_method": payment_method,
            "items": [
                {
                    "product_id": item["product_id"],
                    "product_name": item["product_name"],
                    "image_url": item["image_url"],
                    "quantity": item["quantity"],
                    "unit_price": item["unit_price"],
                    "line_total": item["line_total"],
                }
                for item in cart_summary["items"]
            ],
            "subtotal": cart_summary["subtotal"],
            "discount": cart_summary["discount"],
            "shipping": cart_summary["shipping"],
            "total": cart_summary["total"],
            "promo_code": cart_summary["promo_code"],
        }
        session.pop("cart", None)
        session.pop("promo_code", None)
        session.modified = True
        return redirect(url_for("order_confirmation"))

    return render_template("checkout.html", cart=cart_summary, form_data={})


@app.route("/order-confirmation")
def order_confirmation():
    order = session.get("last_order")
    if not order:
        flash("No recent order found.", "info")
        return redirect(url_for("index"))
    return render_template("order_confirmation.html", order=order)


# ---------------------------------------------------------------------------
# Admin Merchant Console Routes
# ---------------------------------------------------------------------------


@app.route("/admin")
def admin():
    products = fetch_products()
    priced = [float(p["price"]) for p in products if p.get("price") is not None]
    stats = {
        "total_products": len(products),
        "total_value": round(sum(priced), 2) if priced else 0.0,
        "avg_price": round(sum(priced) / len(priced), 2) if priced else 0.0,
        "highest_price": round(max(priced), 2) if priced else 0.0,
    }
    return render_template("admin.html", products=products, stats=stats)


@app.route("/upload", methods=["POST"])
def upload():
    try:
        product_name = request.form.get("product_name", "").strip()
        description = request.form.get("description", "").strip()
        price_raw = request.form.get("price")
        image = request.files.get("image")

        if not product_name or not image or not image.filename:
            flash("Product name and product image are required.", "danger")
            return redirect(url_for("admin"))

        extension = _allowed_image(image.filename)
        if not extension:
            flash("Invalid image format. Allowed: PNG, JPG, JPEG, WEBP.", "danger")
            return redirect(url_for("admin"))

        price_val, price_err = _parse_price(price_raw)
        if price_err:
            flash(price_err, "danger")
            return redirect(url_for("admin"))

        filename = f"{uuid.uuid4().hex}.{extension}"
        image_bytes = image.read()
        if not image_bytes:
            flash("Uploaded image file is empty.", "danger")
            return redirect(url_for("admin"))

        supabase.storage.from_(BUCKET).upload(
            path=filename,
            file=image_bytes,
            file_options={"content-type": image.mimetype or f"image/{extension}"},
        )
        image_url = supabase.storage.from_(BUCKET).get_public_url(filename)

        # Keep strictly within existing Supabase `products` schema columns
        supabase.table("products").insert(
            {
                "product_name": product_name,
                "description": description or None,
                "price": price_val,
                "image_url": image_url,
                "image_path": filename,
            }
        ).execute()

        flash("Product published to storefront!", "success")
    except Exception as exc:
        print("UPLOAD ERROR:", exc)
        flash("Something went wrong while publishing the product.", "danger")

    return redirect(url_for("admin"))


@app.route("/admin/edit/<int:product_id>", methods=["POST"])
def edit_product(product_id: int):
    try:
        existing = fetch_product_by_id(product_id)
        if not existing:
            flash("Product not found.", "warning")
            return redirect(url_for("admin"))

        product_name = request.form.get("product_name", "").strip()
        description = request.form.get("description", "").strip()
        price_raw = request.form.get("price")
        new_image = request.files.get("image")

        if not product_name:
            flash("Product name cannot be empty.", "danger")
            return redirect(url_for("admin"))

        price_val, price_err = _parse_price(price_raw)
        if price_err:
            flash(price_err, "danger")
            return redirect(url_for("admin"))

        update_payload: dict = {
            "product_name": product_name,
            "description": description or None,
            "price": price_val,
        }

        old_image_path = existing.get("image_path")
        if new_image and new_image.filename:
            extension = _allowed_image(new_image.filename)
            if not extension:
                flash(
                    "Invalid image format. Allowed: PNG, JPG, JPEG, WEBP.",
                    "danger",
                )
                return redirect(url_for("admin"))

            image_bytes = new_image.read()
            if image_bytes:
                new_filename = f"{uuid.uuid4().hex}.{extension}"
                supabase.storage.from_(BUCKET).upload(
                    path=new_filename,
                    file=image_bytes,
                    file_options={
                        "content-type": new_image.mimetype or f"image/{extension}"
                    },
                )
                new_url = supabase.storage.from_(BUCKET).get_public_url(new_filename)
                update_payload["image_url"] = new_url
                update_payload["image_path"] = new_filename

                if old_image_path and old_image_path != new_filename:
                    try:
                        supabase.storage.from_(BUCKET).remove([old_image_path])
                    except Exception as storage_exc:
                        print("OLD IMAGE CLEANUP WARNING:", storage_exc)

        supabase.table("products").update(update_payload).eq("id", product_id).execute()
        flash("Product details updated successfully.", "success")
    except Exception as exc:
        print("EDIT ERROR:", exc)
        flash("Unable to update product details.", "danger")

    return redirect(url_for("admin"))


@app.route("/delete/<int:product_id>", methods=["POST"])
def delete_product(product_id: int):
    try:
        product = fetch_product_by_id(product_id)
        if not product:
            flash("Product was already removed.", "warning")
            return redirect(url_for("admin"))

        image_path = product.get("image_path")
        if image_path:
            try:
                supabase.storage.from_(BUCKET).remove([image_path])
            except Exception as storage_exc:
                print("STORAGE REMOVE WARNING:", storage_exc)

        supabase.table("products").delete().eq("id", product_id).execute()
        flash("Product deleted from catalog and storage.", "success")
    except Exception as exc:
        print("DELETE ERROR:", exc)
        flash("Unable to delete product.", "danger")

    return redirect(url_for("admin"))


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.errorhandler(404)
def page_not_found(_err):
    flash("The requested page does not exist.", "warning")
    return redirect(url_for("index"))


@app.errorhandler(413)
def payload_too_large(_err):
    flash("Uploaded file is too large. Maximum size is 10 MB.", "danger")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(debug=True)
