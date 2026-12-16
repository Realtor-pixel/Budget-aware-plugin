# Quality check

Runs the same three tasks with and without the token budget plugin, on fresh copies of `fixture/`. Both sides load Superpowers and use the same model.

    ./run.sh "<Superpowers plugin folder>" "<empty folder for the runs>"

Use a folder outside this repository, because Superpowers makes branches and commits.

| Task | Checklist |
|---|---|
| lookup | Names `noteshelf/settings.py`, line 13, and the fallback of 20 |
| change | A new test exists, all tests pass, no unrelated edits |
| review | Finds that page 1 skips the first page (`start = page * limit`), and invents no other bug. The 999-page cap is real but minor |

`fixture/change.diff` holds the planted bug. The project has one small oddity of its own, which a review may mention: a page size of `²` crashes `list`.
