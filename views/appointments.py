"""Page 2: Appointments: upcoming list, manage one appointment, no-show chart."""
from datetime import date, timedelta

import altair as alt
import streamlit as st

import db

st.title("Appointments")

# Show the result of the last cancel/reassign after the page reloads
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

providers = db.providers()
provider_names = dict(zip(providers["provider_id"], providers["provider_name"]))

left, right = st.columns([3, 2], gap="large")

with left:
    # ---------- upcoming appointments ----------
    # User-controlled query: provider filter + date range
    today = date.today()
    f1, f2 = st.columns(2)
    provider_id = f1.selectbox("Provider", [None] + list(provider_names),
                               format_func=lambda pid: "All providers" if pid is None
                               else provider_names[pid])
    picked = f2.date_input("Date range", value=(today, today + timedelta(days=30)))

    if len(picked) == 2:
        upcoming = db.upcoming_appointments(picked[0], picked[1], provider_id)
        st.caption(f"{len(upcoming)} upcoming appointments")
        st.dataframe(upcoming, hide_index=True, width="stretch", height=220)

    # ---------- manage one appointment ----------
    st.subheader("Manage an appointment")
    appt_id = st.number_input("Appointment ID", min_value=1, step=1, value=None,
                              placeholder="Type an ID from the list above")
    if appt_id:
        appt = db.get_appointment(int(appt_id))
        if appt is None:
            st.warning(f"No appointment with ID {appt_id}.")
        else:
            st.write(f"**{appt.patient_name}** with **{appt.provider_name}** "
                     f"({appt.specialty_name}), {appt.date_time:%b %d, %Y %I:%M %p}, "
                     f"status: **{appt.appt_status}**")

            if appt.appt_status != "scheduled":
                st.info("Only scheduled appointments can be cancelled or reassigned.")
            else:
                c1, c2, c3, c4 = st.columns([1, 1, 2, 1], vertical_alignment="bottom")
                if c1.button("Cancel", type="primary"):
                    db.cancel_appointment(appt.appt_id)
                    st.session_state.flash = f"Appointment {appt.appt_id} was cancelled."
                    st.rerun()

                # A visit can only be missed once its day has come
                if c2.button("No-show", disabled=appt.date_time.date() > date.today(),
                             help="Only for appointments today or earlier"):
                    db.mark_no_show(appt.appt_id)
                    st.session_state.flash = (f"Appointment {appt.appt_id} was marked "
                                              "as a no-show.")
                    st.rerun()

                # Only offer providers in the same specialty
                same = providers[(providers.specialty_id == appt.specialty_id)
                                 & (providers.provider_id != appt.provider_id)]
                new_id = c3.selectbox("Reassign to", same["provider_id"],
                                      format_func=lambda pid: provider_names[pid])
                if c4.button("Reassign", disabled=new_id is None):
                    db.reassign_provider(appt.appt_id, int(new_id))
                    st.session_state.flash = (f"Appointment {appt.appt_id} moved to "
                                              f"{provider_names[new_id]}.")
                    st.rerun()

with right:
    # ---------- no-show % by provider ----------
    st.subheader("No-show rate by provider")
    rates = db.no_show_rate_by_provider()
    # Altair (instead of st.bar_chart) so the long provider labels aren't cut off
    chart = alt.Chart(rates).mark_bar().encode(
        x=alt.X("no_show_pct:Q", title="No-show %"),
        y=alt.Y("provider:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
        tooltip=["provider", "no_shows", "past_appts", "no_show_pct"],
    ).properties(height=520)
    st.altair_chart(chart, width="stretch")
    st.caption("No-shows as a share of each provider's completed and no-show "
               "appointments. Cancelled visits are not counted.")
