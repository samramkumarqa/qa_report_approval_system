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

    def approve_issue(self, issue_id: int) -> Optional[str]:
        issue = self._find_issue(issue_id)
        if issue:
            issue.status = "Approved"
            return f"✅ Approved issue {issue_id}: {issue.description}"
        return None

    def reject_issue(self, issue_id: int) -> Optional[str]:
        issue = self._find_issue(issue_id)
        if issue:
            issue.status = "Rejected"
            return f"❌ Rejected issue {issue_id}: {issue.description}"
        return None

    def _find_issue(self, issue_id: int) -> Optional[Issue]:
        for issue in self.issues:
            if issue.id == issue_id:
                return issue
        return None

    def export_to_csv(self) -> str:
        """Export the QA report to a CSV string."""
        rows = [["Issue ID", "Description", "Status"]]
        for issue in self.issues:
            rows.append([issue.id, issue.description, issue.status])
        # Write to CSV string
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerows(rows)
        return output.getvalue()

# ------------------ STREAMLIT UI ------------------
def main():
    st.title("QA Report Approval System")

    # Initialize session state
    if "report" not in st.session_state:
        st.session_state.report = QAReport()

    # Upload CSV
    uploaded_file = st.file_uploader("Upload QA Report Input (CSV)", type="csv")
    if uploaded_file:
        # Load test cases
        df = pd.read_csv(uploaded_file)
        if "Description" not in df.columns:
            st.error("CSV must contain a 'Description' column.")
            return

        # Reset report if a new file is uploaded
        st.session_state.report = QAReport()
        for description in df["Description"]:
            st.session_state.report.add_issue(description)

        st.success(f"Loaded {len(df)} test cases.")

    # Display issues for approval/rejection
    if st.session_state.report.issues:
        st.subheader("Review Issues")
        for issue in st.session_state.report.issues:
            col1, col2 = st.columns([4, 1])
            with col1:
                st.write(f"Issue {issue.id}: {issue.description}")
            with col2:
                if issue.status == "Pending":
                    if st.button(f"Approve {issue.id}", key=f"approve_{issue.id}"):
                        st.write(f"DEBUG: Approving issue {issue.id}")  # Debug message
                        st.session_state.report.approve_issue(issue.id)
                        st.rerun()  # Force UI refresh
                    if st.button(f"Reject {issue.id}", key=f"reject_{issue.id}"):
                        st.write(f"DEBUG: Rejecting issue {issue.id}")  # Debug message
                        st.session_state.report.reject_issue(issue.id)
                        st.rerun()  # Force UI refresh
                else:
                    st.write(f"Status: {issue.status}")

    # Generate and download report
    if st.session_state.report.issues:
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