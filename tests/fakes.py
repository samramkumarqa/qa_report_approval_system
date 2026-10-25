"""A scripted writer for offline tests."""


class FakeWriter:
    def __init__(self, decision="Go with conditions"):
        self.decision, self.drafts, self.revisions = decision, 0, []

    def draft(self, facts, context):
        self.drafts += 1
        return {
            "summary": "Release 2.5 is not ready: the checkout total is missing the 8% tax and one test is flaky.",
            "issues": "- G2: checkout total shows $29.99 instead of $32.39 (product bug, still failing)\n"
                      "- G5: test data for TC-011 is missing",
            "risks": "- Customers would be undercharged on every order\n- 1 flaky test hides cart problems",
            "recommendation": f"{self.decision}: fix the tax calculation and re-run checkout before release. "
                              "Reported 97 percent stability.",
            "decision": self.decision,
        }

    def revise(self, key, text, comment, facts, context):
        self.revisions.append((key, comment))
        if key == "recommendation":
            return "No-go: the tax bug affects every order; re-test after the fix."
        return text + "\n- (revised) " + comment
