import csv
import os
from typing import Dict, List, Optional
from dataclasses import dataclass, field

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

    def generate_report(self) -> Dict:
        pending = [i for i in self.issues if i.status == "Pending"]
        approved = [i for i in self.issues if i.status == "Approved"]
        rejected = [i for i in self.issues if i.status == "Rejected"]

        return {
            "summary": {
                "total_issues": len(self.issues),
                "pending": len(pending),
                "approved": len(approved),
                "rejected": len(rejected),
            },
            "details": {
                "pending": [{"id": i.id, "description": i.description, "status": i.status} for i in pending],
                "approved": [{"id": i.id, "description": i.description, "status": i.status} for i in approved],
                "rejected": [{"id": i.id, "description": i.description, "status": i.status} for i in rejected],
            }
        }

    def export_to_csv(self, filename: str = "qa_report_output.csv"):
        report_data = self.generate_report()
        rows = [["Issue ID", "Description", "Status"]]
        
        for status in ["pending", "approved", "rejected"]:
            for issue in report_data["details"][status]:
                rows.append([issue["id"], issue["description"], issue["status"]])

        try:
            with open(filename, mode="w", newline="") as file:
                writer = csv.writer(file)
                writer.writerows(rows)
            print(f"Assistant: QA report exported to {filename}.")
        except Exception as e:
            print(f"Assistant: Error exporting report: {e}")

def load_test_cases(filename: str = "qa_report_input.csv") -> List[str]:
    test_cases = []
    try:
        with open(filename, mode="r") as file:
            reader = csv.DictReader(file)
            for row in reader:
                description = row.get("Description", "").strip()
                if description:
                    test_cases.append(description)
        print(f"Assistant: Loaded {len(test_cases)} test cases from {filename}.")
    except Exception as e:
        print(f"Assistant: Error reading input file - {e}")
    return test_cases

def get_human_decision(issue_id: int, description: str) -> str:
    while True:
        decision = input(f"Issue {issue_id}: '{description}'Approve (a) or Reject (r)? ").strip().lower()
        if decision in ['a', 'r']:
            return 'Approved' if decision == 'a' else 'Rejected'
        print("Invalid input. Please enter 'a' to approve or 'r' to reject.")

def qa_workflow():
    print(f"Current working directory: {os.getcwd()}")
    report = QAReport()

    # Load test cases (descriptions only)
    test_cases = load_test_cases()

    # Process each test case with human input
    for description in test_cases:
        issue = report.add_issue(description)
        decision = get_human_decision(issue.id, issue.description)
        
        if decision == "Approved":
            report.approve_issue(issue.id)
        else:
            report.reject_issue(issue.id)

    # Generate and display report
    report_data = report.generate_report()
    
    print("Assistant: QA Report Summary:")
    print(f"Total Issues: {report_data['summary']['total_issues']}")
    print(f"Pending: {report_data['summary']['pending']}")
    print(f"Approved: {report_data['summary']['approved']}")
    print(f"Rejected: {report_data['summary']['rejected']}")

    print("Details:")
    for status in ["pending", "approved", "rejected"]:
        if report_data["details"][status]:
            print(f"{status.capitalize()} Issues:")
            for issue in report_data["details"][status]:
                print(f"  - ID {issue['id']}: {issue['description']}")

    # Export results
    report.export_to_csv()

if __name__ == "__main__":
    qa_workflow()