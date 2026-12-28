from stalesteps.models import Report


class ScriptedModel:
    """Returns prepared answers in order, so tests need no model and no key."""

    def __init__(self, *answers):
        self._answers = list(answers)
        self.contents = []

    def ask(self, instructions, content, answer):
        self.contents.append(content)
        reply = self._answers.pop(0)
        if isinstance(reply, Exception):
            raise reply
        assert isinstance(reply, answer)
        return reply


def review(agent, tutorial, on_step=lambda step: None):
    """What Omega does with the tools of the agent, without Omega: one step after the other."""
    steps = []

    def record(step):
        steps.append(step)
        on_step(step)

    plan = agent.plan(tutorial, record)
    findings = [agent.check(instruction, record) for instruction in plan.checks]
    return Report(tutorial=tutorial, findings=findings, invented=plan.invented, steps=steps)
