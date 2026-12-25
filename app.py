import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

st.set_page_config(
    page_title="Babel Audio Task & Earnings Tracker",
    page_icon="🎧",
    layout="wide",
)

PROJECTS = ["TE2", "TE3", "TE4", "TE5", "TE6"]
DEFAULT_TASKS = 60
MIN_TASKS = 5
MAX_TASKS = 70
DEFAULT_RATE_USD = 0.0


def get_database_url():
    try:
        configured = st.secrets.get("DATABASE_URL", "")
    except Exception:
        configured = ""
    return configured or os.getenv("DATABASE_URL") or "sqlite:///babel_audio_tracker.db"


@st.cache_resource
def get_engine():
    url = get_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, future=True, pool_pre_ping=True, connect_args=connect_args)


def init_db():
    with get_engine().begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS task_entries (
                work_date DATE NOT NULL,
                project TEXT NOT NULL,
                task_number INTEGER NOT NULL,
                completed BOOLEAN NOT NULL DEFAULT FALSE,
                earned_usd NUMERIC(10, 2) NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (work_date, project, task_number)
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
        """))

        # Add the rate column when upgrading an existing database created by
        # an earlier version of this app. Earnings already saved are retained.
        columns = conn.execute(text("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'task_entries'
        """)).scalars().all() if get_database_url().startswith("postgres") else [
            row[1] for row in conn.execute(text("PRAGMA table_info(task_entries)")).all()
        ]
        if "rate_usd" not in columns:
            conn.execute(text(
                "ALTER TABLE task_entries ADD COLUMN rate_usd NUMERIC(10, 2) NOT NULL DEFAULT 0"
            ))

        for project in PROJECTS:
            for key, value in (
                (f"task_count::{project}", str(DEFAULT_TASKS)),
                (f"rate_usd::{project}", str(DEFAULT_RATE_USD)),
            ):
                conn.execute(
                    text("""
                        INSERT INTO app_settings (setting_key, setting_value)
                        VALUES (:key, :value)
                        ON CONFLICT (setting_key) DO NOTHING
                    """),
                    {"key": key, "value": value},
                )


def get_setting(key, default):
    with get_engine().begin() as conn:
        value = conn.execute(
            text("SELECT setting_value FROM app_settings WHERE setting_key = :key"),
            {"key": key},
        ).scalar()
    return default if value is None else value


def set_setting(key, value):
    with get_engine().begin() as conn:
        conn.execute(
            text("""
                INSERT INTO app_settings (setting_key, setting_value)
                VALUES (:key, :value)
                ON CONFLICT (setting_key)
                DO UPDATE SET setting_value = EXCLUDED.setting_value
            """),
            {"key": key, "value": str(value)},
        )


def get_task_count(project):
    try:
        return max(MIN_TASKS, min(MAX_TASKS, int(get_setting(f"task_count::{project}", DEFAULT_TASKS))))
    except (TypeError, ValueError):
        return DEFAULT_TASKS


def get_rate(project):
    try:
        return max(0.0, float(get_setting(f"rate_usd::{project}", DEFAULT_RATE_USD)))
    except (TypeError, ValueError):
        return DEFAULT_RATE_USD


def load_tasks(work_date, project, count):
    with get_engine().begin() as conn:
        rows = conn.execute(
            text("""
                SELECT task_number, completed
                FROM task_entries
                WHERE work_date = :work_date AND project = :project
                  AND task_number BETWEEN 1 AND :count
                ORDER BY task_number
            """),
            {"work_date": work_date, "project": project, "count": count},
        ).mappings().all()

    saved = {int(row["task_number"]): row for row in rows}
    return pd.DataFrame([
        {
            "Task #": number,
            "Completed": bool(saved[number]["completed"]) if number in saved else False,
        }
        for number in range(1, count + 1)
    ])


def save_tasks(work_date, project, edited_df, rate_usd):
    rate_usd = round(max(0.0, float(rate_usd)), 2)
    with get_engine().begin() as conn:
        for row in edited_df.to_dict("records"):
            completed = bool(row["Completed"])
            earned = rate_usd if completed else 0.0
            conn.execute(
                text("""
                    INSERT INTO task_entries
                        (work_date, project, task_number, completed, earned_usd, rate_usd, updated_at)
                    VALUES
                        (:work_date, :project, :task_number, :completed, :earned_usd, :rate_usd, CURRENT_TIMESTAMP)
                    ON CONFLICT (work_date, project, task_number)
                    DO UPDATE SET
                        completed = EXCLUDED.completed,
                        earned_usd = EXCLUDED.earned_usd,
                        rate_usd = EXCLUDED.rate_usd,
                        updated_at = CURRENT_TIMESTAMP
                """),
                {
                    "work_date": work_date,
                    "project": project,
                    "task_number": int(row["Task #"]),
                    "completed": completed,
                    "earned_usd": earned,
                    "rate_usd": rate_usd,
                },
            )


def load_all_entries():
    with get_engine().begin() as conn:
        rows = conn.execute(text("""
            SELECT work_date, project, task_number, completed, earned_usd, rate_usd
            FROM task_entries
            ORDER BY work_date DESC, project, task_number
        """)).mappings().all()
    df = pd.DataFrame(rows)
    if not df.empty:
        df["work_date"] = pd.to_datetime(df["work_date"]).dt.date
        for column in ["earned_usd", "rate_usd"]:
            df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0)
        df["completed"] = df["completed"].astype(bool)
    return df


def money(value):
    return f"${float(value or 0):,.2f}"


def total_earned(frame):
    return float(frame["earned_usd"].sum()) if not frame.empty else 0.0


def completed_count(frame):
    return int(frame["completed"].sum()) if not frame.empty else 0


try:
    init_db()
except SQLAlchemyError as exc:
    st.error("Could not connect to the database. Check DATABASE_URL and database permissions.")
    st.exception(exc)
    st.stop()

st.title("🎧 Babel Audio Task & Earnings Tracker")
st.caption("Five-project task tracking with automatic USD earnings.")

with st.sidebar:
    st.header("⚙️ Daily settings")
    selected_date = st.date_input("Work date", value=date.today(), max_value=date.today())
    st.caption("Select a date to review or update its task checklist.")
    st.divider()
    st.subheader("Daily task targets")
    task_counts = {}
    for project in PROJECTS:
        count = st.number_input(
            f"{project} task target",
            min_value=MIN_TASKS,
            max_value=MAX_TASKS,
            value=get_task_count(project),
            step=1,
            key=f"task_count_{project}",
        )
        task_counts[project] = int(count)
        if int(count) != get_task_count(project):
            set_setting(f"task_count::{project}", int(count))
    st.caption(
        f"Each project's task target can be set independently from {MIN_TASKS} to {MAX_TASKS}."
    )

entries = load_all_entries()
today = date.today()
week_start = today - timedelta(days=today.weekday())
month_start = today.replace(day=1)

today_rows = entries[entries["work_date"] == today] if not entries.empty else entries
week_rows = entries[entries["work_date"].between(week_start, today)] if not entries.empty else entries
month_rows = entries[entries["work_date"].between(month_start, today)] if not entries.empty else entries

st.header("📊 Earnings overview")
st.caption("Summary cards show today's date. Historical tables show all saved dates.")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Earned today", money(total_earned(today_rows)))
m2.metric("Earned this week", money(total_earned(week_rows)))
m3.metric("Earned this month", money(total_earned(month_rows)))
m4.metric("Tasks completed today", f"{completed_count(today_rows)}")

st.subheader("Today's project summary")
project_summary = []
for project in PROJECTS:
    project_rows = today_rows[today_rows["project"] == project] if not today_rows.empty else today_rows
    project_summary.append({
        "Project": project,
        "Tasks completed": completed_count(project_rows),
        "Daily target": get_task_count(project),
        "Rate per task (USD)": get_rate(project),
        "Earnings (USD)": total_earned(project_rows),
    })
summary = pd.DataFrame(project_summary)
st.dataframe(
    summary,
    alt="Today's completion and earnings summary by project",
    hide_index=True,
    column_config={
        "Rate per task (USD)": st.column_config.NumberColumn(format="$%.2f"),
        "Earnings (USD)": st.column_config.NumberColumn(format="$%.2f"),
    },
)

if not entries.empty:
    daily = entries.groupby("work_date", as_index=False).agg(
        **{"Tasks completed": ("completed", "sum"), "Earnings (USD)": ("earned_usd", "sum")}
    ).sort_values("work_date", ascending=False)
    daily["Date"] = daily["work_date"].astype(str)
    st.subheader("Daily earnings history")
    st.dataframe(
        daily[["Date", "Tasks completed", "Earnings (USD)"]],
        alt="Daily task completion and earnings history",
        hide_index=True,
        column_config={"Earnings (USD)": st.column_config.NumberColumn(format="$%.2f")},
    )

    history = entries.copy()
    history["week_start"] = pd.to_datetime(history["work_date"]).dt.to_period("W-SUN").dt.start_time.dt.date
    history["month"] = pd.to_datetime(history["work_date"]).dt.strftime("%Y-%m")
    weekly, monthly = st.columns(2)
    with weekly:
        st.subheader("Weekly earnings")
        week_report = history.groupby("week_start", as_index=False).agg(
            **{"Tasks completed": ("completed", "sum"), "Earnings (USD)": ("earned_usd", "sum")}
        ).sort_values("week_start", ascending=False)
        week_report["Week starting"] = week_report["week_start"].astype(str)
        st.dataframe(
            week_report[["Week starting", "Tasks completed", "Earnings (USD)"]],
            alt="Weekly task completion and earnings report",
            hide_index=True,
            column_config={"Earnings (USD)": st.column_config.NumberColumn(format="$%.2f")},
        )
    with monthly:
        st.subheader("Monthly earnings")
        month_report = history.groupby("month", as_index=False).agg(
            **{"Tasks completed": ("completed", "sum"), "Earnings (USD)": ("earned_usd", "sum")}
        ).sort_values("month", ascending=False)
        st.dataframe(
            month_report,
            alt="Monthly task completion and earnings report",
            hide_index=True,
            column_config={"Earnings (USD)": st.column_config.NumberColumn(format="$%.2f")},
        )
else:
    st.info("Your earnings reports will appear here after you save your first day's tasks.")

# Project-by-project earnings history
if not entries.empty:
    with st.expander("View earnings by project"):
        per_project = entries.groupby(["project", "work_date"], as_index=False).agg(
            **{"Tasks completed": ("completed", "sum"), "Earnings (USD)": ("earned_usd", "sum")}
        ).sort_values(["work_date", "project"], ascending=[False, True])
        per_project["Date"] = per_project["work_date"].astype(str)
        st.dataframe(
            per_project[["Date", "project", "Tasks completed", "Earnings (USD)"]],
            alt="Task completion and earnings history for each project",
            hide_index=True,
            column_config={"Earnings (USD)": st.column_config.NumberColumn(format="$%.2f")},
        )

st.divider()
st.header(f"📝 Task checklists — {selected_date.strftime('%d %B %Y')}")
st.caption("Set one rate per task for each project. Tick completed tasks, then save that project.")

for project in PROJECTS:
    with st.container(border=True):
        st.subheader(project)
        rate = st.number_input(
            f"{project} — USD earned per completed task",
            min_value=0.0,
            value=get_rate(project),
            step=0.01,
            format="%.2f",
            key=f"rate_input_{project}",
            help="One rate applies to every completed task in this project. The saved daily earnings are kept in the report history.",
        )
        if round(rate, 2) != round(get_rate(project), 2):
            set_setting(f"rate_usd::{project}", round(rate, 2))

        count = int(task_counts[project])
        task_df = load_tasks(selected_date, project, count)
        editor = st.data_editor(
            task_df,
            key=f"tasks_{project}_{selected_date.isoformat()}_{count}",
            alt=f"{project} task checklist for {selected_date:%d %B %Y}",
            hide_index=True,
            height=min(620, 38 * (count + 1)),
            num_rows="fixed",
            disabled=["Task #"],
            column_config={
                "Task #": st.column_config.NumberColumn("Task #", width="small"),
                "Completed": st.column_config.CheckboxColumn(
                    "Completed",
                    help="Tick this box when the task is finished.",
                    width="small",
                ),
            },
        )
        done = int(editor["Completed"].sum())
        projected = done * float(rate)
        left, right = st.columns(2)
        left.metric("Completed", f"{done} / {count}")
        right.metric("Earnings for this date", money(projected))
        if st.button(f"Save {project} tasks", key=f"save_{project}_{selected_date.isoformat()}"):
            try:
                save_tasks(selected_date, project, editor, rate)
                st.success(f"{project} tasks and earnings saved for {selected_date:%d %b %Y}.")
                st.rerun()
            except SQLAlchemyError as exc:
                st.error("Unable to save. Check your database connection.")
                st.exception(exc)

st.divider()
st.subheader("⬇️ Export task and earnings history")
if not entries.empty:
    export = entries.copy()
    export["work_date"] = export["work_date"].astype(str)
    st.download_button(
        "Download all records as CSV",
        data=export.to_csv(index=False).encode("utf-8"),
        file_name="babel_audio_task_history.csv",
        mime="text/csv",
    )
else:
    st.caption("CSV export will be available after you save task records.")

st.caption("Babel Audio Tracker • Streamlit • Earnings in USD")
