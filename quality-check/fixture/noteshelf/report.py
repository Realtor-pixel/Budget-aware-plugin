"""Turns notes into lines of text."""


def line(note):
    tags = " ".join("#" + t for t in note["tags"])
    return ("%d. %s %s" % (note["id"], note["text"], tags)).rstrip()


def lines(notes, limit):
    shown = [line(n) for n in notes[:limit]]
    hidden = len(notes) - len(shown)
    if hidden:
        shown.append("(%d more)" % hidden)
    return shown
