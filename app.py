import streamlit as st
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Optional
import csv
import io

# ------------------ DATA CLASSES ------------------
@dataclass
class Issue:
    id: int
    description: str
    status: str = "Pending"  # Pending, Approved, Rejected


@dataclass
class QAReport:
    issues: List[Issue] = field(default_factory=list)
    next_id: int = 1  # Auto-incrementing issue ID

    def add_issue(self, description: str) -> Issue:
        issue = Issue(id=self.next_id, description=description)
        self.issues.append(issue)
        self.next_id += 1
        return issue

    def approve_issue(self, issue_id: int):
        issue = self._find_issue(issue_id)
        if issue:
            issue.status = "Approved"

    def reject_issue(self, issue_id: int):
        issue = self._find_issue(issue_id)
        if issue:
            issue.status = "Rejected"

    def _find_issue(self, issue_id: int) -> Optional[Issue]:
        for issue in self.issues:
            if issue.id == issue_id:
                return issue
        return None

    def export_to_csv(self) -> str:
        rows = [["Issue ID", "Description", "Status"]]
        for issue in self.issues:
            rows.append([issue.id, issue.description, issue.status])

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerows(rows)
        return output.getvalue()


# ------------------ STREAMLIT UI ------------------
st.title("QA Report Approval System")
def main():
   
    # Initialize session state
    if "report" not in st.session_state:
        st.session_state.report = QAReport()

    if "file_loaded" not in st.session_state:
        st.session_state.file_loaded = False

    # ------------------ FILE UPLOAD ------------------
uploaded_file = st.file_uploader("Upload QA Report Input (CSV)", type="csv")

if uploaded_file:
    if st.button("Load File"):
        df = pd.read_csv(uploaded_file)

        if "Description" not in df.columns:
            st.error("CSV must contain a 'Description' column.")
            st.stop()

        st.session_state.report = QAReport()

        for description in df["Description"]:
            st.session_state.report.add_issue(description)

        st.success(f"Loaded {len(df)} test cases.")

    # ------------------ FILTER ------------------
    if st.session_state.report.issues:
        st.subheader("Filter Issues")

        filter_option = st.selectbox(
            "Select Status",
            ["All", "Pending", "Approved", "Rejected"]
        )

        issues_to_display = st.session_state.report.issues

        if filter_option != "All":
            issues_to_display = [
                i for i in issues_to_display if i.status == filter_option
            ]

        # ------------------ BULK ACTIONS ------------------
        col_bulk1, col_bulk2 = st.columns(2)

        with col_bulk1:
            if st.button("Approve All Pending"):
                for issue in st.session_state.report.issues:
                    if issue.status == "Pending":
                        issue.status = "Approved"
                st.rerun()

        with col_bulk2:
            if st.button("Reject All Pending"):
                for issue in st.session_state.report.issues:
                    if issue.status == "Pending":
                        issue.status = "Rejected"
                st.rerun()

        # ------------------ ISSUE REVIEW ------------------
        st.subheader("Review Issues")

        # Handle button clicks FIRST
        for issue in st.session_state.report.issues:
            if st.session_state.get(f"approve_{issue.id}"):
                issue.status = "Approved"
            if st.session_state.get(f"reject_{issue.id}"):
                issue.status = "Rejected"


        for issue in st.session_state.report.issues:
            col1, col2, col3 = st.columns([4, 1, 1])

            with col1:
                st.write(f"Issue {issue.id}: {issue.description}")

            if issue.status == "Pending":

                if col2.button("Approve", key=f"approve_{issue.id}"):
                    st.session_state[f"action_{issue.id}"] = "Approved"

                if col3.button("Reject", key=f"reject_{issue.id}"):
                    st.session_state[f"action_{issue.id}"] = "Rejected"

            # Apply action BEFORE rendering status
            if f"action_{issue.id}" in st.session_state:
                issue.status = st.session_state[f"action_{issue.id}"]
                del st.session_state[f"action_{issue.id}"]

            if issue.status == "Approved":
                col2.success("Approved")
            elif issue.status == "Rejected":
                col2.error("Rejected")

        # ------------------ DASHBOARD METRICS ------------------
        st.subheader("Dashboard")

        total = len(st.session_state.report.issues)
        approved = len([i for i in st.session_state.report.issues if i.status == "Approved"])
        rejected = len([i for i in st.session_state.report.issues if i.status == "Rejected"])
        pending = len([i for i in st.session_state.report.issues if i.status == "Pending"])

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total", total)
        col2.metric("Approved", approved)
        col3.metric("Rejected", rejected)
        col4.metric("Pending", pending)

        # ------------------ DOWNLOAD ------------------
        st.subheader("Download Report")
        csv_output = st.session_state.report.export_to_csv()

        st.download_button(
            label="Download QA Report Output (CSV)",
            data=csv_output,
            file_name="qa_report_output.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()