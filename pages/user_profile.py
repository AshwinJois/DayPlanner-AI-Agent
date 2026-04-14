# user_profile.py
"""
Page 1 — User Profiles
─────────────────────
Two tabs:
  • Select  — pick an existing user → loads into session → go to planner
  • Create  — fill in a form → saved to Postgres → auto-selected
"""

import streamlit as st
from db.postgres import init_db, get_all_users, create_user, update_user, delete_user

# ── Init ──────────────────────────────────────────────────────────────────────
init_db()

st.set_page_config(page_title="User Profiles", page_icon="👤", layout="centered")

st.title("👤 User Profiles")
st.caption("Select an existing user or create a new one. The active user's preferences will guide the AI planner.")

# ── Shared constants ──────────────────────────────────────────────────────────
TIMEZONES = [
    "UTC", "Europe/Berlin", "Europe/London", "Europe/Paris",
    "America/New_York", "America/Chicago", "America/Los_Angeles",
    "Asia/Tokyo", "Asia/Shanghai", "Asia/Kolkata", "Australia/Sydney",
]
ACTIVITY_OPTIONS = [
    "outdoor", "fitness", "creative", "reading",
    "social", "learning", "relaxation", "travel", "food & dining",
]

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab_select, tab_create = st.tabs(["🔍 Select User", "➕ Create User"])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — SELECT
# ══════════════════════════════════════════════════════════════════════════════
with tab_select:
    users = get_all_users()

    if not users:
        st.info("No users yet. Create one in the **Create User** tab.")
    else:
        # Build display list  "Alice — Berlin"
        labels = {u["id"]: f"{u['name']} — {u.get('city') or 'no city'}" for u in users}
        user_map = {u["id"]: u for u in users}

        selected_id = st.selectbox(
            "Choose a user",
            options=list(labels.keys()),
            format_func=lambda uid: labels[uid],
        )
        selected_user = user_map[selected_id]

        # ── Profile card ──────────────────────────────────────────────────
        with st.container(border=True):
            col1, col2 = st.columns([2, 1])
            with col1:
                st.markdown(f"### {selected_user['name']}")
                st.markdown(f"🏙️ **City:** {selected_user.get('city') or '—'}")
                st.markdown(f"🕐 **Timezone:** {selected_user.get('timezone') or '—'}")
                work_start = str(selected_user.get("work_start", "09:00"))[:5]
                work_end   = str(selected_user.get("work_end",   "18:00"))[:5]
                st.markdown(f"💼 **Working hours:** {work_start} – {work_end}")
                prefs = selected_user.get("activity_prefs") or []
                if prefs:
                    st.markdown("🎯 **Preferences:** " + " · ".join(f"`{p}`" for p in prefs))
                if selected_user.get("notes"):
                    st.markdown(f"📝 **Notes:** {selected_user['notes']}")
            with col2:
                created = str(selected_user.get("created_at", ""))[:10]
                st.caption(f"Created {created}")

        # ── Actions ───────────────────────────────────────────────────────
        col_load, col_edit, col_del = st.columns(3)

        with col_load:
            if st.button("✅ Use this user", type="primary", use_container_width=True):
                st.session_state.active_user = selected_user
                st.session_state.chat_history = []          # fresh chat
                st.session_state.waiting_for_interrupt = False
                st.session_state.thread_id = str(selected_user["id"])  # stable thread per user
                st.success(f"Loaded **{selected_user['name']}**. Go to the planner!")

        with col_edit:
            if st.button("✏️ Edit", use_container_width=True):
                st.session_state.editing_user_id = str(selected_id)

        with col_del:
            if st.button("🗑️ Delete", use_container_width=True):
                st.session_state.confirm_delete_id = str(selected_id)

        # ── Delete confirmation ────────────────────────────────────────────
        if st.session_state.get("confirm_delete_id") == str(selected_id):
            st.warning(f"Delete **{selected_user['name']}**? This cannot be undone.")
            yes, no = st.columns(2)
            with yes:
                if st.button("Yes, delete", type="primary"):
                    delete_user(str(selected_id))
                    # Clear active user if it was the deleted one
                    if st.session_state.get("active_user", {}).get("id") == str(selected_id):
                        del st.session_state["active_user"]
                    del st.session_state["confirm_delete_id"]
                    st.rerun()
            with no:
                if st.button("Cancel"):
                    del st.session_state["confirm_delete_id"]
                    st.rerun()

        # ── Inline edit form ───────────────────────────────────────────────
        if st.session_state.get("editing_user_id") == str(selected_id):
            st.divider()
            st.markdown("#### Edit profile")
            with st.form("edit_form"):
                e_name  = st.text_input("Name",     value=selected_user["name"])
                e_city  = st.text_input("City",     value=selected_user.get("city") or "")
                e_tz    = st.selectbox("Timezone",  TIMEZONES,
                                       index=TIMEZONES.index(selected_user.get("timezone", "UTC"))
                                             if selected_user.get("timezone") in TIMEZONES else 0)
                e_prefs = st.multiselect("Activity preferences", ACTIVITY_OPTIONS,
                                         default=selected_user.get("activity_prefs") or [])
                e_ws = st.text_input("Work start (HH:MM)", value=str(selected_user.get("work_start", "09:00"))[:5])
                e_we = st.text_input("Work end   (HH:MM)", value=str(selected_user.get("work_end",   "18:00"))[:5])
                e_notes = st.text_area("Notes", value=selected_user.get("notes") or "")

                save, cancel = st.columns(2)
                with save:
                    submitted = st.form_submit_button("💾 Save changes", type="primary")
                with cancel:
                    cancelled = st.form_submit_button("Cancel")

            if submitted:
                updated = update_user(
                    str(selected_id),
                    name=e_name, city=e_city, timezone=e_tz,
                    activity_prefs=e_prefs, work_start=e_ws,
                    work_end=e_we, notes=e_notes,
                )
                # If this was the active user, refresh it in session
                if st.session_state.get("active_user", {}).get("id") == str(selected_id):
                    st.session_state.active_user = updated
                del st.session_state["editing_user_id"]
                st.success("Profile updated!")
                st.rerun()

            if cancelled:
                del st.session_state["editing_user_id"]
                st.rerun()

    # ── Active user banner ─────────────────────────────────────────────────
    st.divider()
    active = st.session_state.get("active_user")
    if active:
        st.success(f"✅ Active user in planner: **{active['name']}** ({active.get('city') or 'no city'})")
    else:
        st.info("No user loaded yet. Select one above and click **Use this user**.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — CREATE
# ══════════════════════════════════════════════════════════════════════════════
with tab_create:
    st.markdown("#### New user profile")

    with st.form("create_form", clear_on_submit=True):
        c_name  = st.text_input("Full name *", placeholder="e.g. Alex Müller")
        c_city  = st.text_input("City",        placeholder="e.g. Berlin")
        c_tz    = st.selectbox("Timezone", TIMEZONES)
        c_prefs = st.multiselect(
            "Activity preferences",
            ACTIVITY_OPTIONS,
            help="What kinds of activities does this user enjoy?",
        )

        col_ws, col_we = st.columns(2)
        with col_ws:
            c_ws = st.text_input("Work start (HH:MM)", value="09:00")
        with col_we:
            c_we = st.text_input("Work end   (HH:MM)", value="18:00")

        c_notes = st.text_area(
            "Additional notes",
            placeholder="e.g. Prefers morning workouts, vegetarian, learning Spanish…",
            help="Free-text notes the AI will use when planning.",
        )

        submitted = st.form_submit_button("➕ Create user", type="primary")

    if submitted:
        if not c_name.strip():
            st.error("Name is required.")
        else:
            new_user = create_user(
                name=c_name.strip(),
                city=c_city.strip(),
                timezone=c_tz,
                activity_prefs=c_prefs,
                work_start=c_ws,
                work_end=c_we,
                notes=c_notes.strip(),
            )
            # Auto-select the new user
            st.session_state.active_user = new_user
            st.session_state.chat_history = []
            st.session_state.waiting_for_interrupt = False
            st.session_state.thread_id = str(new_user["id"])
            st.success(f"✅ Created and loaded **{new_user['name']}**! Head to the planner.")