# Notes on `kds/state_machine.py`

This file is study notes, not runnable Python.  
Paste real code inside ` ```python ` blocks. Write explanations outside.

---

## Imports (file header)

These lines are a shopping list for **the whole file**, not for `_serve_to_pass` alone.  
You import a name when a later line uses it. Do not copy this header to start a new file.

```python
from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from kds.models import (
    Binding,
    Channel,
    EventName,
    ItemStatus,
    Occupancy,
    SlotKind,
    SlotStatus,
    World,
)
```

| Import | Why this file has it |
|--------|----------------------|
| `from __future__ import annotations` | Makes type hints like `World` easier to write. Not the serve-to-pass rule. |
| `import copy` | Used later as `copy.deepcopy(world)`: photocopy the kitchen before a tap. |
| `from dataclasses import dataclass` | Builds `ApplyResult` (which kitchen photo + error or not). |
| `from datetime import datetime, timezone` | Timestamp when a whole order finishes. Not used by serve-to-pass. |
| `from typing import Any` | `payload` is a dict whose values are mixed types. |
| `from kds.models import ...` | Shapes live in `models.py` (`World`, `ItemStatus`, slots…). This file only uses them. |

`_serve_to_pass` only needs a few of these names (`ItemStatus`, and `World` / `payload` on the real function). `Binding`, `Occupancy`, `SlotStatus` belong to other functions in the same file.

---


## ApplyResult — the return value of `apply`

This is not the dish rule (`queued` → `on_slot`).  
This is only: after one button tap, **what should the system remember**, and **did it fail**.

```python
@dataclass
class ApplyResult:
    world: World
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None
```

**`world`**  
All orders and every dish status right now. Think: one photo of the whole kitchen.

**Old kitchen vs copy**  
`apply` does not edit the live photo first. It photocopies it (`copy.deepcopy`).  
It tries the change on the photocopy.

- Change works → keep the photocopy. That is the “new” kitchen.
- Change fails → throw the photocopy away. Keep the photo from before the tap. That is the “old” kitchen.

**Why two things in one object?**  
Python `return` can send back only one value. But we need two answers:

- which kitchen photo to keep (`.world`)
- a fail sentence, or nothing (`.error`)

`ApplyResult` is that one value with two fields. There is no extra magic box.

**`error: str | None = None`**  
`str` = a message like `"这道菜不在待做"`.  
`None` = no error.  
`= None` means: if you omit `error`, it is success.

**`ok`**  
Not a third kitchen. It is only: `error is None`.  
No error → `ok` is True.

**`@dataclass`**  
Without it you would write `__init__` yourself to fill `.world` and `.error`.  
With it, Python writes that for you, so this works:

```python
ApplyResult(world=the_photo, error=the_message)
ApplyResult(world=the_photo)   # error stays None
```

How `apply` uses it (read only, do not memorize the whole function yet):

```python
if err:
    return ApplyResult(world=world, error=err)      # old kitchen + fail sentence
return ApplyResult(world=next_world)                # photocopy, error is None
```

