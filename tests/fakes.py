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
