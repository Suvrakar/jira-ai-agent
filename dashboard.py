"""Browser dashboard:  .venv/bin/streamlit run dashboard.py"""
import asyncio

import streamlit as st

import main
import runner
import sprint

st.set_page_config(page_title="Jira Dev Agent", page_icon="🤖", layout="wide")


@st.cache_resource
def holder() -> dict:
    return {"run": None, "kind": ""}  # kept by the server: one run, survives a page refresh


def start(kind: str, **options) -> None:
    current = holder()["run"]
    if not (current and current.running):
        holder().update(run=runner.Run(runner.command(**options)), kind=kind)


def is_running() -> bool:
    run = holder()["run"]
    return bool(run and run.running)


def load_sprint(mine: bool) -> None:
    try:
        rows, more = asyncio.run(sprint.fetch(config, mine))
        st.session_state.sprint = {"rows": rows, "more": more, "mine": mine,
                                   "load": st.session_state.get("sprint", {}).get("load", 0) + 1}
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):  # the MCP session wraps errors
            error = error.exceptions[0]
        st.session_state.pop("sprint", None)
        st.error(f"Could not load the sprint: {error}")


def pick(table: str) -> None:
    """Clicking a row fills the ticket box."""
    if selected := st.session_state[table]["selection"]["rows"]:
        st.session_state.ticket = st.session_state.sprint["rows"][selected[0]]["Ticket"]


def sprint_panel() -> None:
    with st.expander("Sprint tickets: To Do and In Progress", expanded=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            scope = st.segmented_control("Whose tickets", ["Mine", "Team"], default="Mine")
            clicked = st.button("Load tickets")
        if clicked:
            with st.spinner("Asking Jira…"):
                load_sprint(scope != "Team")
        loaded = st.session_state.get("sprint")
        if not loaded:
            return
        who = "your" if loaded["mine"] else "the team's"
        if not loaded["rows"]:
            st.info(f"No To Do or In Progress tickets in {who} open sprint.")
            return
        st.caption(f"Showing {who} tickets. Click the box at the left of a row to use that ticket."
                   + (" Only the first 50 are shown." if loaded["more"] else ""))
        table = f"sprint-table-{loaded['load']}"
        st.dataframe(loaded["rows"], key=table, hide_index=True, selection_mode="single-row",
                     on_select=lambda: pick(table))


config = main.load_config()
st.title("🤖 Jira Dev Agent")

demo = st.toggle("Demo mode (practice project: no real Jira, GitHub or Teams)")
real = demo and st.checkbox("Use a real model (MODEL_PRACTICE in .env). Unticked: scripted replies, offline.")
if not demo:
    sprint_panel()
left, middle, right = st.columns([2, 2, 1])
ticket = left.text_input("Ticket", placeholder="ABC-123", disabled=demo, key="ticket").strip().upper()
repo = middle.selectbox("Repository", runner.repo_names(config) or [None], disabled=demo,
                        format_func=lambda name: name or "default")
dry_run = right.checkbox("Dry run", value=True, disabled=demo,
                         help="Shows everything, commits and sends nothing. Still calls the model.")

busy = is_running()
check_column, run_column, _ = st.columns([1, 1, 4])
if check_column.button("Check Jira", disabled=busy or demo or not ticket, width="stretch"):
    start("Jira check", ticket=ticket, repo=repo, check=True)
    st.rerun()
if run_column.button("Run agent", type="primary", disabled=busy or not (demo or ticket), width="stretch"):
    name = ("PRACTICE" if real else "SIMULATION") if demo else f"{ticket} · {repo or 'default'}{' · dry run' if dry_run else ''}"
    start(name, ticket=ticket, repo=repo, dry_run=dry_run, demo=demo, real=real)
    st.rerun()

watching = is_running()


def panel() -> None:
    run, kind = holder()["run"], holder()["kind"]
    if not run:
        st.info("Enter a ticket and press Run agent, or switch on demo mode.")
        return
    if watching and not run.running:
        st.rerun()  # redraw the whole page: buttons and history
    waiting = run.waiting()
    if waiting == "approve":
        st.subheader(f"{kind}: waiting for your approval")
    elif run.running:
        st.subheader(f"{kind}: {'publishing' if run.approved else 'working'}…")
    elif run.code == 0:
        st.success(f"{kind}: finished")
    else:
        st.error(f"{kind}: ended without success. See Progress.")

    parts = runner.sections(run.output)
    if waiting == "approve":
        st.warning(run.output.rsplit("\n", 1)[-1].removesuffix(runner.APPROVE))
        if "--- TESTS: FAILED" in run.output:
            st.error("Tests FAILED. Read the Tests tab before approving.")
        minutes_column, yes, no = st.columns([2, 1, 1], vertical_alignment="bottom")
        minutes = minutes_column.number_input("Your review time in minutes", 0, 1000, 10)
        # keys carry the run, so a click meant for an older run can never approve this one
        if yes.button("Approve", type="primary", key=f"yes-{id(run)}", width="stretch"):
            run.approve(minutes)
            st.rerun(scope="fragment")
        if no.button("Reject", key=f"no-{id(run)}", width="stretch"):
            run.reject()
            st.rerun(scope="fragment")
    if run.running and not run.approved and st.button("Stop", key=f"stop-{id(run)}"):
        run.stop()

    tabs = st.tabs(["Progress", "Changes", "Tests", "Message"])
    for tab, name, language in zip(tabs, parts, (None, "diff", None, None)):
        with tab:
            st.code(parts[name] or "Nothing yet.", language=language, wrap_lines=True, height=420)


st.fragment(panel, run_every=1 if watching else None)()

st.divider()
st.subheader("History")
rows = runner.history(config.get("TIMESHEET") or main.HERE / "timesheet.xlsx")
if rows:
    st.caption("Hours per ticket: man-day estimate (8-hour days) against logged time.")
    st.bar_chart(runner.hours_by_ticket(rows), x="Ticket", y=["Estimate", "Logged"], stack=False)
    st.dataframe(rows[::-1], hide_index=True)
else:
    st.caption("No approved runs yet. Demo runs are not kept.")
