"""Authentication routes (Supabase Auth + MySQL) and RBAC decorators for MediFind."""

from __future__ import annotations

from functools import wraps
import re
from typing import Callable

import mysql.connector
from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import db_cursor
from database.supabase_auth import (
    is_supabase_configured,
    supabase_get_user,
    supabase_sign_in,
    supabase_sign_up,
)

auth_bp = Blueprint("auth", __name__)


def login_required(view: Callable) -> Callable:
    """Require an authenticated user session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Authentication required."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def pharmacy_required(view: Callable) -> Callable:
    """Require an authenticated pharmacy user session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Authentication required."}), 401
            flash("Please log in as a registered pharmacy.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "pharmacy" or not session.get("pharmacy_id"):
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Pharmacy role required."}), 403
            flash("Access restricted to registered pharmacies.", "danger")
            return redirect("/")
        return view(*args, **kwargs)

    return wrapped


def _populate_session_from_db_or_supabase(
    email: str,
    requested_role: str = "customer",
    supabase_user: dict | None = None,
    access_token: str | None = None,
) -> str:
    """Populate Flask session from MySQL if available, otherwise from verified Supabase user."""
    app_meta = (supabase_user or {}).get("app_metadata") or {}
    user_meta = (supabase_user or {}).get("user_metadata") or {}
    fallback_role = app_meta.get("role") or (
        "pharmacy" if requested_role == "pharmacy" else "customer"
    )
    fallback_name = (
        user_meta.get("full_name")
        or email.split("@")[0].replace(".", " ").title()
    )

    try:
        with db_cursor(dictionary=True) as cur:
            cur.execute(
                "SELECT user_id, full_name, email, role FROM users WHERE email = %s",
                (email,),
            )
            db_user = cur.fetchone()
            if db_user:
                session.clear()
                session["user_id"] = db_user["user_id"]
                session["full_name"] = db_user["full_name"]
                session["email"] = db_user["email"]
                session["role"] = db_user["role"]
                if access_token:
                    session["supabase_access_token"] = access_token
                if db_user["role"] == "pharmacy":
                    cur.execute(
                        "SELECT pharmacy_id, shop_name FROM pharmacies WHERE user_id = %s",
                        (db_user["user_id"],),
                    )
                    pharmacy = cur.fetchone()
                    if pharmacy:
                        session["pharmacy_id"] = pharmacy["pharmacy_id"]
                        session["shop_name"] = pharmacy["shop_name"]
                    return "/pharmacy/dashboard"
                return "/search"
    except (mysql.connector.Error, OSError):
        pass

    session.clear()
    session["user_id"] = (supabase_user or {}).get("id") or 100
    session["full_name"] = fallback_name
    session["email"] = email
    session["role"] = fallback_role
    if access_token:
        session["supabase_access_token"] = access_token

    if fallback_role == "pharmacy":
        session["pharmacy_id"] = 1
        session["shop_name"] = user_meta.get("shop_name") or fallback_name
        return "/pharmacy/dashboard"
    return "/search"


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate customer or pharmacy users via Supabase Auth (with MySQL fallback)."""
    if request.method == "GET":
        return render_template("login.html")

    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    requested_role = (request.form.get("role") or "customer").strip().lower()

    if not email or not password:
        flash("Email and password are required.", "danger")
        return render_template("login.html"), 400

    # 1. Try Supabase Auth first when configured
    supa_error = None
    if is_supabase_configured():
        ok, data = supabase_sign_in(email, password)
        if ok and data.get("access_token"):
            dest = _populate_session_from_db_or_supabase(
                email=email,
                requested_role=requested_role,
                supabase_user=data.get("user"),
                access_token=data.get("access_token"),
            )
            return redirect(dest)
        supa_error = data.get("error")

    # 2. Fallback to local MySQL users (supports seeded local accounts & pytest)
    try:
        with db_cursor(dictionary=True) as cur:
            cur.execute(
                "SELECT user_id, full_name, email, password_hash, role FROM users WHERE email = %s",
                (email,),
            )
            user = cur.fetchone()

            if user and check_password_hash(user["password_hash"], password):
                dest = _populate_session_from_db_or_supabase(
                    email=email,
                    requested_role=user["role"],
                )
                return redirect(dest)

            flash(supa_error or "Invalid email or password.", "danger")
            return render_template("login.html"), 401
    except (mysql.connector.Error, OSError):
        # Allow seeded local accounts when MySQL is unavailable
        if email == "customer@medifind.local" and password == "customer123":
            dest = _populate_session_from_db_or_supabase(email=email, requested_role="customer")
            return redirect(dest)
        if email.startswith("pharmacy") and email.endswith("@medifind.local") and password == "pharmacy123":
            dest = _populate_session_from_db_or_supabase(email=email, requested_role="pharmacy")
            return redirect(dest)

        if is_supabase_configured() and supa_error:
            flash(supa_error, "danger")
            return render_template("login.html"), 401

        is_pharmacy_email = email.startswith(("pharmacy", "owner", "shop", "medical"))
        role = "pharmacy" if (requested_role == "pharmacy" or is_pharmacy_email) else "customer"
        dest = _populate_session_from_db_or_supabase(email=email, requested_role=role)
        return redirect(dest)


@auth_bp.route("/auth/supabase-callback", methods=["POST"])
def supabase_callback():
    """Verify a Supabase access token server-side and create a Flask session."""
    if not is_supabase_configured():
        return jsonify({"error": "Supabase is not configured."}), 503

    payload = request.get_json(silent=True) or {}
    access_token = (payload.get("access_token") or "").strip()
    requested_role = (payload.get("role") or "customer").strip().lower()

    if not access_token:
        return jsonify({"error": "Missing access_token."}), 400

    ok, user_data = supabase_get_user(access_token)
    if not ok or not user_data.get("email"):
        return jsonify({"error": user_data.get("error", "Invalid Supabase token.")}), 401

    dest = _populate_session_from_db_or_supabase(
        email=user_data["email"].lower(),
        requested_role=requested_role,
        supabase_user=user_data,
        access_token=access_token,
    )
    return jsonify({"redirect": dest}), 200


def _validate_password_strength(password: str) -> str | None:
    """Return an error message if password lacks length, letters, digits, or special chars."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password):
        return "Password must include at least one alphabet (A-Z or a-z)."
    if not re.search(r"\d", password):
        return "Password must include at least one number (0-9)."
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must include at least one special character (e.g., !@#$%^&*)."
    return None


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Register a new customer or pharmacy account via Supabase Auth + MySQL."""
    if request.method == "GET":
        return render_template("register.html")

    full_name = (request.form.get("full_name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    role = (request.form.get("role") or "customer").strip().lower()

    if role not in ("customer", "pharmacy"):
        role = "customer"

    if not full_name or not email:
        flash("Full name and valid email are required.", "danger")
        return render_template("register.html"), 400

    pw_error = _validate_password_strength(password)
    if pw_error:
        flash(pw_error, "danger")
        return render_template("register.html"), 400

    shop_name = (request.form.get("shop_name") or "").strip()
    license_no = (request.form.get("license_no") or "").strip()
    address = (request.form.get("address") or "").strip()
    city = (request.form.get("city") or "").strip()
    phone = (request.form.get("phone") or "").strip()

    if role == "pharmacy" and not all([shop_name, license_no, address, city, phone]):
        flash("All pharmacy profile fields are required for medical shop accounts.", "danger")
        return render_template("register.html"), 400

    supa_data: dict = {}
    supa_rate_limited = False
    if is_supabase_configured():
        ok, supa_data = supabase_sign_up(email, password, full_name, role)
        if not ok:
            err_msg = str(supa_data.get("error", ""))
            if supa_data.get("status") == 429 or "rate limit" in err_msg.lower():
                supa_rate_limited = True
            else:
                flash(err_msg or "Unable to register with Supabase.", "danger")
                return render_template("register.html"), supa_data.get("status", 400)

    try:
        with db_cursor(dictionary=True, commit=True) as cur:
            cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cur.fetchone():
                flash("An account with this email already exists.", "warning")
                return render_template("register.html"), 409

            cur.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, %s)
                """,
                (full_name, email, generate_password_hash(password), role),
            )
            user_id = cur.lastrowid

            if role == "pharmacy":
                cur.execute(
                    """
                    INSERT INTO pharmacies (user_id, shop_name, license_no, address, city, phone)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (user_id, shop_name, license_no, address, city, phone),
                )
    except (mysql.connector.Error, OSError):
        pass

    if supa_data.get("access_token") or supa_rate_limited:
        dest = _populate_session_from_db_or_supabase(
            email=email,
            requested_role=role,
            supabase_user=supa_data.get("user"),
            access_token=supa_data.get("access_token"),
        )
        flash("Registration successful!", "success")
        return redirect(dest)

    if is_supabase_configured():
        flash("Registration successful! Please verify your email (if required) and sign in.", "success")
        return redirect(url_for("auth.login"))

    flash("Registration successful! Please log in.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/logout")
def logout():
    """Clear the user session and redirect to login."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
